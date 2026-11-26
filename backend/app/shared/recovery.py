"""Shared recovery invariants, atomic writes and public search projection."""

import hashlib
import json
import re
from datetime import date, datetime, timezone
from uuid import UUID, uuid4
from sqlalchemy import select, text
from backend.app.shared.errors import ApiError
from backend.app.shared.model import IdempotencyKey, IndexOutbox
from backend.app.features.items.model import Item
from backend.app.features.images.model import ItemImage, StoredObject
from backend.app.features.users.model import ApplicationUser
from backend.app.features.reception_points.model import PointStaff, ReceptionPoint
from backend.app.features.custody.model import CustodyEvent


def utcnow():
    return datetime.now(timezone.utc)


def optional(value):
    return value.strip() or None if value is not None else None


def required_text(value, maximum, label):
    value = optional(value)
    if value is None or len(value) > maximum:
        raise ApiError(400, f"{label} must contain 1 to {maximum} characters.")
    return value


def dotnet_json(value, *, sort_keys=False):
    """System.Text.Json Web escaping for persisted request and snapshot hashes."""
    escapes = str.maketrans({char: f"\\u{ord(char):04X}" for char in "<>&'+\x60"})
    escaped_token = re.compile(r"\\(?:u[\da-f]{4}|.)")

    def quoted(value):
        def escape(match):
            token = match[0]
            if token == r"\"":
                return r"\u0022"
            return token[:2] + token[2:].upper() if token.startswith(r"\u") else token

        return escaped_token.sub(
            escape, json.dumps(value, ensure_ascii=True)
        ).translate(escapes)

    def encode(obj):
        if isinstance(obj, str):
            return quoted(obj)
        if isinstance(obj, UUID):
            return quoted(str(obj))
        if isinstance(obj, datetime):
            if obj.tzinfo is None:
                raise ValueError("Datetime must include its UTC offset.")
            value = re.sub(r"\.(\d*?[1-9])0+(?=[+-])", r".\1", obj.isoformat())
            value = re.sub(r"\.0+(?=[+-])", "", value)
            return quoted(value) if sort_keys else json.dumps(value)
        if isinstance(obj, date):
            return quoted(obj.isoformat())
        if hasattr(obj, "model_dump"):
            return encode(obj.model_dump(by_alias=True))
        if isinstance(obj, dict):
            keys = sorted(obj) if sort_keys else obj
            return (
                "{"
                + ",".join(quoted(key) + ":" + encode(obj[key]) for key in keys)
                + "}"
            )
        if isinstance(obj, (tuple, list)):
            return "[" + ",".join(map(encode, obj)) + "]"
        return json.dumps(obj, allow_nan=False, separators=(",", ":"))

    return encode(value)


def request_hash(operation, request):
    return hashlib.sha256(
        dotnet_json({"operation": operation, "request": request}).encode()
    ).hexdigest()


def public(item):
    return item.publication_state == "published" and item.lifecycle == "active"


def require_active(item):
    if item.lifecycle != "active":
        raise ApiError(409, "This item has already been returned.")


def require_version(item, version):
    if item.row_version != version:
        raise ApiError(409, "The item changed; reload before retrying.")


class RecoveryWorkflow:
    def __init__(self, session):
        self.session = session
        self._dirty_items = {}
        self._events = []
        self.was_replay = False

    async def item(self, item_id, locked=False):
        query = select(Item).where(Item.id == item_id)
        if locked:
            query = query.with_for_update().execution_options(populate_existing=True)
        item = await self.session.scalar(query)
        if item is None or item.lifecycle == "deleted":
            raise ApiError(404, "Item not found.")
        return item

    async def point_permission(self, actor, point_id, receive=True):
        if point_id is None:
            return False
        permission = PointStaff.can_receive if receive else PointStaff.can_return
        return bool(
            await self.session.scalar(
                select(PointStaff.user_id)
                .join(ReceptionPoint, ReceptionPoint.id == PointStaff.point_id)
                .where(
                    PointStaff.user_id == actor,
                    PointStaff.point_id == point_id,
                    PointStaff.revoked_at.is_(None),
                    ReceptionPoint.active.is_(True),
                    permission.is_(True),
                )
            )
        )

    async def can_manage(self, item, actor):
        if item.custody_kind == "person":
            return item.holder_user_id == actor
        if item.custody_kind == "external":
            return item.posted_by == actor
        return await self.point_permission(actor, item.holder_point_id, True)

    async def require_manager(self, item, actor):
        if not await self.can_manage(item, actor):
            raise ApiError(403, "Only the current custodian can manage this item.")

    async def require_read(self, item, actor):
        if (
            not public(item)
            and item.posted_by != actor
            and not await self.can_manage(item, actor)
            and not await self.point_permission(actor, item.holder_point_id, False)
        ):
            raise ApiError(404, "Item not found.")

    async def custody(self, item):
        user = (
            await self.session.get(ApplicationUser, item.holder_user_id)
            if item.holder_user_id
            else None
        )
        point = (
            await self.session.get(ReceptionPoint, item.holder_point_id)
            if item.holder_point_id
            else None
        )
        return {
            "kind": item.custody_kind,
            "displayName": user.display_name
            if user and item.custody_kind == "person"
            else None,
            "pointId": item.holder_point_id,
            "name": point.name if point else item.external_name,
            "publicAddress": point.public_address
            if point
            else item.external_public_address,
            "instructions": point.directions if point else item.external_instructions,
        }

    async def custody_snapshot(self, item):
        return {
            **await self.custody(item),
            "holderUserId": item.holder_user_id,
            "holderPointId": item.holder_point_id,
        }

    async def public_images(self, item_id):
        result = await self.session.execute(
            select(ItemImage, StoredObject)
            .join(StoredObject, StoredObject.id == ItemImage.processed_object_id)
            .where(
                ItemImage.item_id == item_id,
                ItemImage.retired_at.is_(None),
                ItemImage.processing_state == "ready",
                ItemImage.review_state == "approved",
                StoredObject.object_kind == "processed",
                StoredObject.object_state == "validated",
            )
            .order_by(ItemImage.position)
        )
        values = []
        for image, stored in result:
            image.object_sha256 = stored.sha256
            values.append(image)
        return values

    async def response(self, item, actor, *, include_pending_preview=False):
        images = await self.public_images(item.id)
        can_manage = await self.can_manage(item, actor)
        pending_image_id = None
        if include_pending_preview and can_manage and not images:
            pending_image_id = await self.session.scalar(
                select(ItemImage.id)
                .join(StoredObject, StoredObject.id == ItemImage.processed_object_id)
                .where(
                    ItemImage.item_id == item.id,
                    ItemImage.retired_at.is_(None),
                    ItemImage.processing_state == "needs_review",
                    ItemImage.review_state == "pending",
                    StoredObject.object_kind == "processed",
                    StoredObject.object_state == "validated",
                )
                .order_by(ItemImage.position)
                .limit(1)
            )
        return {
            "id": item.id,
            "title": item.title,
            "publicDescription": item.public_description,
            "foundArea": item.found_area,
            "foundTimePrecision": item.found_time_precision,
            "foundOn": item.found_on,
            "foundFrom": item.found_from,
            "foundUntil": item.found_until,
            "foundTimezone": item.found_timezone,
            "custody": await self.custody(item),
            "lifecycle": item.lifecycle,
            "publicationState": item.publication_state,
            "rowVersion": item.row_version,
            "documentVersion": item.document_version,
            "createdAt": item.created_at,
            "images": [
                {
                    "id": image.id,
                    "position": image.position,
                    "contentVersion": image.content_version,
                    "url": f"/api/items/{item.id}/images/{image.id}/content",
                }
                for image in images
            ],
            "pendingImageUrl": f"/api/items/{item.id}/images/{pending_image_id}/content"
            if pending_image_id is not None
            else None,
            "canClaim": public(item)
            and item.custody_kind == "person"
            and item.posted_by != actor
            and item.holder_user_id != actor,
            "canDelete": can_manage,
        }

    def changed(self, item, content=False, custody=False):
        item.row_version += 1
        item.document_version += 1
        if content:
            item.content_version += 1
        if custody:
            item.custody_version += 1
        item.updated_at = utcnow()
        self.enqueue(item)

    def enqueue(self, item):
        self._dirty_items[item.id] = item

    def event(
        self,
        item,
        actor,
        kind,
        from_custody=None,
        *,
        intake=None,
        claim=None,
        recipient=None,
        note=None,
        id=None,
    ):
        value = CustodyEvent(
            id=id or uuid4(),
            item_id=item.id,
            actor_user_id=actor,
            event_kind=kind,
            custody_version=item.custody_version,
            from_custody=from_custody,
            to_custody=None,
            intake_request_id=intake,
            claim_id=claim,
            recipient_user_id=recipient,
            verification_note=optional(note),
            occurred_at=utcnow(),
        )
        self._events.append((value, item))
        return value

    async def flush_events(self):
        # Compute snapshots after image/custody writes are visible in the same transaction.
        await self.session.flush()
        for value, item in self._events:
            value.to_custody = (
                None
                if value.event_kind == "returned"
                else json.loads(dotnet_json(await self.custody_snapshot(item)))
            )
            if value.from_custody is not None:
                value.from_custody = json.loads(dotnet_json(value.from_custody))
            self.session.add(value)
        for item in self._dirty_items.values():
            visible = public(item)
            document = None
            sources = []
            if visible:
                response = await self.response(item, item.posted_by)
                document = {
                    key: response[key]
                    for key in (
                        "title",
                        "publicDescription",
                        "foundArea",
                        "foundTimePrecision",
                        "foundOn",
                        "foundFrom",
                        "foundUntil",
                        "foundTimezone",
                        "custody",
                    )
                }
                sources.append(
                    {
                        "kind": "text",
                        "id": item.id,
                        "version": item.content_version,
                        "sha256": hashlib.sha256(
                            (item.title + "\n" + item.public_description).encode()
                        ).hexdigest(),
                        "processingProfile": "text-v1",
                    }
                )
                sources.extend(
                    {
                        "kind": "image",
                        "id": image.id,
                        "version": image.content_version,
                        "sha256": image.object_sha256,
                        "processingProfile": "image-v1",
                    }
                    for image in await self.public_images(item.id)
                )
            payload = {
                "schemaVersion": 1,
                "itemId": item.id,
                "documentVersion": item.document_version,
                "kind": "snapshot" if visible else "tombstone",
                "document": document,
                "sources": sources,
            }
            payload = json.loads(dotnet_json(payload))
            serialized = dotnet_json(payload, sort_keys=True)
            self.session.add(
                IndexOutbox(
                    id=uuid4(),
                    item_id=item.id,
                    document_version=item.document_version,
                    event_kind=payload["kind"],
                    payload=json.loads(serialized),
                    payload_sha256=hashlib.sha256(serialized.encode()).hexdigest(),
                    max_attempts=3,
                )
            )
        self._dirty_items.clear()
        self._events.clear()
        await self.session.flush()

    async def replayed(self, actor, key, operation, request, resource_type):
        replay = await self.session.get(IdempotencyKey, (actor, key))
        if replay is None:
            return None
        if (
            replay.operation != operation
            or replay.resource_type != resource_type
            or replay.request_sha256 != request_hash(operation, request)
        ):
            raise ApiError(
                409, "Idempotency-Key was already used for a different request."
            )
        return replay.resource_id

    async def write(
        self, actor, key, operation, request, resource_type, status, callback
    ):
        try:
            # The authentication dependency may already have opened a read transaction.
            await self.session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {"key": f"{actor}:{key}"},
            )
            replay = await self.replayed(actor, key, operation, request, resource_type)
            if replay is not None:
                self.was_replay = True
                await self.session.commit()
                return replay
            resource_id = await callback()
            await self.flush_events()
            self.session.add(
                IdempotencyKey(
                    actor_user_id=actor,
                    idempotency_key=key,
                    operation=operation,
                    request_sha256=request_hash(operation, request),
                    resource_type=resource_type,
                    resource_id=resource_id,
                    response_status=status,
                )
            )
            await self.session.commit()
            return resource_id
        except BaseException:
            await self.session.rollback()
            self._dirty_items.clear()
            self._events.clear()
            raise
