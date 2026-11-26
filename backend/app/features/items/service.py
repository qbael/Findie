from datetime import date, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import select, update
from backend.app.features.items.model import Item
from backend.app.features.items.repo import ItemRepo
from backend.app.features.images.model import ItemImage
from backend.app.features.reception_points.model import ReceptionPoint
from backend.app.features.intakes.model import IntakeRequest
from backend.app.shared.errors import ApiError
from backend.app.shared.pagination import page_response
from backend.app.shared.recovery import (
    RecoveryWorkflow,
    require_active,
    require_version,
    required_text,
    optional,
    utcnow,
)


def validate_content(content):
    values = {
        "title": required_text(content.title, 200, "Title"),
        "public_description": required_text(
            content.public_description, 5000, "Public description"
        ),
        "found_area": required_text(content.found_area, 200, "Found area"),
    }
    try:
        zone = ZoneInfo(content.found_timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise ApiError(400, "Found timezone must be a valid IANA timezone.") from None
    if content.found_timezone != "UTC" and "/" not in content.found_timezone:
        raise ApiError(400, "Use an IANA timezone.")
    now = utcnow()
    precision = content.found_time_precision
    valid = (
        precision == "unknown"
        and content.found_on is None
        and content.found_from is None
        and content.found_until is None
        or precision == "date"
        and content.found_on is not None
        and content.found_on <= now.astimezone(zone).date()
        and content.found_from is None
        and content.found_until is None
        or precision == "exact"
        and content.found_on is None
        and content.found_from is not None
        and content.found_from <= now
        and content.found_until is None
        or precision == "range"
        and content.found_on is None
        and content.found_from is not None
        and content.found_until is not None
        and content.found_from <= content.found_until <= now
    )
    if not valid:
        raise ApiError(400, "Found time is invalid or in the future.")
    questions = content.verification_questions or []
    if len(questions) > 3:
        raise ApiError(400, "At most three verification questions are allowed.")
    values.update(
        found_time_precision=precision,
        found_on=content.found_on,
        found_from=content.found_from.astimezone(timezone.utc)
        if content.found_from
        else None,
        found_until=content.found_until.astimezone(timezone.utc)
        if content.found_until
        else None,
        found_timezone=content.found_timezone,
    )
    return values, [required_text(q, 500, "Question") for q in questions]


class ItemService:
    def __init__(self, session):
        self.session = session
        self.repo = ItemRepo(session)
        self.workflow = RecoveryWorkflow(session)

    async def get(self, actor, item_id):
        item = await self.workflow.item(item_id)
        await self.workflow.require_read(item, actor)
        return await self.workflow.response(item, actor, include_pending_preview=True)

    async def list(self, actor, filters):
        if (
            filters.from_date == date.min
            or filters.until == date.max
            or filters.from_date
            and filters.until
            and filters.from_date > filters.until
        ):
            raise ApiError(400, "Invalid date filter.")
        items, total = await self.repo.list(actor, filters)
        return page_response(
            [
                await self.workflow.response(
                    item, actor, include_pending_preview=filters.scope != "public"
                )
                for item in items
            ],
            filters.page,
            filters.page_size,
            total,
        )

    async def questions(self, actor, item_id):
        item = await self.workflow.item(item_id)
        await self.workflow.require_read(item, actor)
        if item.custody_kind != "person":
            raise ApiError(409, "Claims apply only to items held by a person.")
        return {
            "contentVersion": item.content_version,
            "questions": [
                {"slot": q.slot, "questionText": q.question_text}
                for q in await self.repo.questions(item_id)
            ],
        }

    async def create(self, actor, key, request):
        async def write():
            values, questions = validate_content(request.content)
            item = Item(
                id=uuid4(),
                posted_by=actor,
                holder_user_id=actor,
                custody_kind="person",
                lifecycle="active",
                publication_state="draft",
                row_version=1,
                document_version=1,
                custody_version=1,
                content_version=1,
                **values,
            )
            custody = request.custody
            if custody.kind == "person":
                if (
                    any(
                        v is not None
                        for v in (
                            custody.point_id,
                            custody.name,
                            custody.address,
                            custody.instructions,
                        )
                    )
                    or custody.confirmed_physical_receipt
                ):
                    raise ApiError(
                        400, "Person custody cannot contain point or external fields."
                    )
            elif custody.kind == "external":
                if custody.point_id is not None or custody.confirmed_physical_receipt:
                    raise ApiError(400, "Invalid external custody fields.")
                item.custody_kind = "external"
                item.holder_user_id = None
                item.external_name = required_text(custody.name, 200, "External name")
                item.external_public_address = required_text(
                    custody.address, 500, "Public address"
                )
                item.external_instructions = optional(custody.instructions)
            else:
                if custody.point_id is None or any(
                    v is not None
                    for v in (custody.name, custody.address, custody.instructions)
                ):
                    raise ApiError(400, "Point custody requires only a point ID.")
                point = await self.session.get(ReceptionPoint, custody.point_id)
                if point is None or not point.active:
                    raise ApiError(400, "Reception point is unavailable.")
                if custody.confirmed_physical_receipt:
                    if not await self.workflow.point_permission(actor, point.id, True):
                        raise ApiError(403, "Receiving permission is required.")
                    item.custody_kind = "point"
                    item.holder_user_id = None
                    item.holder_point_id = point.id
            self.session.add(item)
            await self.session.flush()
            await self.repo.replace_questions(item.id, questions)
            if custody.kind == "point" and not custody.confirmed_physical_receipt:
                self.session.add(
                    IntakeRequest(
                        id=uuid4(),
                        item_id=item.id,
                        requested_by=actor,
                        target_point_id=custody.point_id,
                        source_custody_version=1,
                        status="pending",
                    )
                )
            self.workflow.event(item, actor, "registered")
            self.workflow.enqueue(item)
            return item.id

        item_id = await self.workflow.write(
            actor, key, "item.create", request, "item", 201, write
        )
        return await self.get(actor, item_id)

    async def update(self, actor, key, item_id, request):
        async def write():
            item = await self.workflow.item(item_id, True)
            await self.workflow.require_manager(item, actor)
            require_active(item)
            require_version(item, request.row_version)
            values, questions = validate_content(request.content)
            for name, value in values.items():
                setattr(item, name, value)
            await self.repo.replace_questions(item.id, questions)
            self.workflow.changed(item, content=True)
            return item.id

        await self.workflow.write(
            actor, key, f"item.update:{item_id}", request, "item", 200, write
        )
        return await self.get(actor, item_id)

    async def delete(self, actor, key, item_id, request):
        async def write():
            item = await self.workflow.item(item_id, True)
            await self.workflow.require_manager(item, actor)
            require_version(item, request.row_version)
            item.lifecycle = "deleted"
            await self.session.execute(
                update(ItemImage)
                .where(ItemImage.item_id == item_id)
                .values(original_embedding=None)
            )
            self.workflow.changed(item)
            return item.id

        await self.workflow.write(
            actor, key, f"item.delete:{item_id}", request, "item", 204, write
        )

    async def publish(self, actor, key, item_id, request):
        async def write():
            item = await self.workflow.item(item_id, True)
            await self.workflow.require_manager(item, actor)
            require_active(item)
            require_version(item, request.row_version)
            if request.state == "published" and not await self.workflow.public_images(
                item_id
            ):
                raise ApiError(
                    409,
                    "Upload and approve at least one image before publishing this item.",
                )
            if item.publication_state != request.state:
                item.publication_state = request.state
                self.workflow.changed(item)
            return item.id

        await self.workflow.write(
            actor, key, f"item.publish:{item_id}", request, "item", 200, write
        )
        return await self.get(actor, item_id)
