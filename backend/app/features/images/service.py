from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4
from backend.app.features.images.model import ItemImage, StoredObject
from backend.app.features.images.repo import ImageRepository
from backend.app.features.images.privacy import MIME_FORMATS
from backend.app.shared.recovery import RecoveryWorkflow
from backend.app.shared.errors import ApiError


def retire_output(image, obj, actor, now):
    image.retired_at = now
    image.content_version += 1
    image.processed_object_id = None
    image.original_embedding = None
    image.processing_state = image.review_state = "rejected"
    image.reviewed_by = actor
    image.reviewed_at = now
    if obj is not None:
        obj.object_state = "delete_pending"
        obj.cleanup_next_at = now


class ImageService:
    def __init__(self, session, ai, storage):
        self.session = session
        self.ai = ai
        self.storage = storage
        self.repo = ImageRepository(session)
        self.workflow = RecoveryWorkflow(session)

    async def response(self, image):
        obj = await self.repo.object(image.processed_object_id)
        return {
            "id": image.id,
            "itemId": image.item_id,
            "position": image.position,
            "contentVersion": image.content_version,
            "processingState": image.processing_state,
            "reviewState": image.review_state,
            "failureCode": image.failure_code,
            "previewUrl": f"/api/items/{image.item_id}/images/{image.id}/content"
            if image.retired_at is None and obj and obj.object_state == "validated"
            else None,
        }

    async def list(self, actor, item_id):
        item = await self.workflow.item(item_id)
        await self.workflow.require_manager(item, actor)
        return [await self.response(image) for image in await self.repo.list(item_id)]

    @staticmethod
    def passport_masks(item, embedding, regions):
        text = (
            item.title + " " + ((embedding or {}).get("ocr") or {}).get("text", "")
        ).casefold()
        if "hộ chiếu" in text or "passport" in text:
            if not {"face", "passport_number"} <= {
                region.get("label") for region in regions
            }:
                raise ApiError(
                    503,
                    "AI chưa che đủ khuôn mặt và số hộ chiếu; vui lòng tải lại ảnh.",
                )

    async def upload(self, actor, key, item_id, position, mime, body):
        item = await self.workflow.item(item_id)
        await self.workflow.require_manager(item, actor)
        if mime not in MIME_FORMATS:
            raise ApiError(415, "Use a JPEG, PNG or WebP binary body.")
        request = {
            "position": position,
            "mime": mime,
            "sha256": sha256(body).hexdigest(),
            "length": len(body),
        }
        operation = f"image.upload:{item_id}"
        old = await self.workflow.replayed(actor, key, operation, request, "image")
        if old:
            image = await self.repo.get(item_id, old)
            if not image:
                raise ApiError(404, "Image not found.")
            return await self.response(image)
        images = await self.repo.list(item_id)
        self.available(item, images, position)
        if not self.storage.configured:
            raise ApiError(503, "Processed image storage is not configured.")
        version = item.row_version
        await self.session.commit()
        try:
            embedding = await self.ai.original_embedding(body, mime)
            output, metadata = await self.ai.redact(body, mime)
            self.passport_masks(item, embedding, metadata["sensitiveRegions"])
        except ApiError:
            raise
        except ValueError:
            raise ApiError(
                400, "Image data or AI output is invalid; no image was stored."
            ) from None
        except Exception:
            raise ApiError(
                503, "AI image processing failed; no image was stored."
            ) from None
        now = datetime.now(timezone.utc)
        obj = StoredObject(
            id=uuid4(),
            owner_user_id=actor,
            bucket=self.storage.bucket,
            object_key=f"processed/{item_id}/{uuid4().hex}",
            object_kind="processed",
            object_state="reserved",
            sha256=metadata["sha256"],
            content_type=metadata["contentType"],
            byte_size=len(output),
            width=metadata["width"],
            height=metadata["height"],
            expires_at=now + timedelta(hours=1),
            cleanup_next_at=now + timedelta(hours=1),
            cleanup_attempts=0,
            created_at=now,
        )
        self.session.add(obj)
        await self.session.commit()
        await self.storage.put(obj, output)
        image_id = uuid4()

        async def attach():
            current = await self.workflow.item(item_id, locked=True)
            await self.workflow.require_manager(current, actor)
            if current.row_version != version:
                raise ApiError(409, "The item changed during processing; upload again.")
            self.available(current, await self.repo.list(item_id), position)
            reserved = await self.repo.object(obj.id, locked=True)
            if (
                reserved.object_state != "reserved"
                or reserved.expires_at <= datetime.now(timezone.utc)
            ):
                raise ApiError(409, "The processed output reservation expired.")
            reserved.object_state = "validated"
            reserved.validated_at = datetime.now(timezone.utc)
            reserved.expires_at = None
            reserved.cleanup_next_at = None
            self.session.add(
                ItemImage(
                    id=image_id,
                    item_id=item_id,
                    position=position,
                    processed_object_id=obj.id,
                    content_version=1,
                    processing_state="needs_review",
                    review_state="pending",
                    sensitive_regions=metadata["sensitiveRegions"],
                    original_embedding=embedding,
                    redaction_model_id=self.ai.settings.redaction_model,
                    redaction_model_revision=self.ai.settings.redaction_revision,
                    redaction_profile=self.ai.settings.redaction_profile,
                    created_at=now,
                )
            )
            await self.session.flush()
            self.workflow.changed(current)
            return image_id

        identifier = await self.workflow.write(
            actor, key, operation, request, "image", 201, attach
        )
        return await self.response(await self.repo.get(item_id, identifier))

    @staticmethod
    def available(item, images, position):
        if item.lifecycle != "active":
            raise ApiError(409, "This item has already been returned.")
        if not 1 <= position <= 3:
            raise ApiError(400, "Image position must be between 1 and 3.")
        current = [image for image in images if image.retired_at is None]
        if any(image.position == position for image in current):
            raise ApiError(409, "This image position is occupied.")
        if len(current) >= 3:
            raise ApiError(409, "An item may have at most three images.")

    async def review(self, actor, key, item_id, image_id, request, *, retire=False):
        async def change():
            item = await self.workflow.item(item_id, locked=True)
            await self.workflow.require_manager(item, actor)
            if not retire and item.lifecycle != "active":
                raise ApiError(409, "This item has already been returned.")
            image = await self.repo.get(item_id, image_id, locked=True)
            if not image:
                raise ApiError(404, "Image not found.")
            obj = await self.repo.object(image.processed_object_id, locked=retire)
            if (
                image.content_version != request.content_version
                or image.retired_at is not None
            ):
                raise ApiError(409, "The image changed; reload before retrying.")
            if not retire and (
                image.processing_state not in {"needs_review", "ready"}
                or not obj
                or obj.object_state != "validated"
            ):
                raise ApiError(409, "The output is no longer reviewable.")
            decision = "rejected" if retire else request.decision
            if decision == "approved":
                self.passport_masks(
                    item, image.original_embedding, image.sensitive_regions or []
                )
            image.review_state = decision
            image.processing_state = "ready" if decision == "approved" else "rejected"
            image.reviewed_by = actor
            image.reviewed_at = datetime.now(timezone.utc)
            if decision == "rejected":
                image.original_embedding = None
            if retire:
                retire_output(image, obj, actor, datetime.now(timezone.utc))
            await self.session.flush()
            remaining = await self.workflow.public_images(item.id)
            if item.publication_state == "published" and not remaining:
                item.publication_state = "hidden"
            self.workflow.changed(item)
            return image.id

        operation = f"image.{'retire' if retire else 'review'}:{item_id}:{image_id}"
        identifier = await self.workflow.write(
            actor,
            key,
            operation,
            request.model_dump(by_alias=True),
            "image",
            200,
            change,
        )
        return await self.response(await self.repo.get(item_id, identifier))

    async def content(self, actor, item_id, image_id):
        item = await self.workflow.item(item_id)
        image = await self.repo.get(item_id, image_id)
        if not image:
            raise ApiError(404, "Processed image not found.")
        obj = await self.repo.object(image.processed_object_id)

        async def allowed(current, source):
            return (
                source.retired_at is None
                and obj
                and obj.object_state == "validated"
                and obj.object_kind == "processed"
                and (
                    current.publication_state == "published"
                    and current.lifecycle == "active"
                    and source.processing_state == "ready"
                    and source.review_state == "approved"
                    or await self.workflow.can_manage(current, actor)
                )
            )

        if not await allowed(item, image):
            raise ApiError(404, "Processed image not found.")
        version = image.content_version
        object_id = obj.id
        body = await self.storage.read(obj)
        await self.session.refresh(item)
        await self.session.refresh(image)
        await self.session.refresh(obj)
        if (
            image.content_version != version
            or image.processed_object_id != object_id
            or not await allowed(item, image)
        ):
            raise ApiError(404, "Processed image is no longer available.")
        return body, obj.content_type
