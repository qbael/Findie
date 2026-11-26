from datetime import datetime, timezone
from backend.app.features.admin.repo import AdminRepo
from backend.app.features.items.model import Item
from backend.app.features.images.repo import ImageRepository
from backend.app.features.images.service import retire_output
from backend.app.features.reception_points.model import ReceptionPoint, PointStaff
from backend.app.features.reception_points.repo import ReceptionPointRepo
from backend.app.features.reception_points.service import point_response, staff_response
from backend.app.shared.errors import ApiError
from backend.app.shared.recovery import RecoveryWorkflow


def paged(values, page, size, total):
    pages = max(1, min(10000, (total + size - 1) // size))
    return {
        "items": values,
        "page": page,
        "pageSize": size,
        "hasMore": page < pages,
        "totalPages": pages,
    }


class AdminService:
    def __init__(self, session, settings, realtime):
        self.session, self.settings, self.realtime = session, settings, realtime
        self.repo = AdminRepo(session)
        self.points = ReceptionPointRepo(session)

    async def overview(self):
        return await self.repo.overview()

    def user_response(self, user, count):
        return {
            "id": user.id,
            "email": user.email,
            "displayName": user.display_name,
            "createdAt": user.created_at,
            "disabledAt": user.disabled_at,
            "isAdmin": self.settings.is_admin(user.email),
            "itemsCount": count,
        }

    async def users(self, query, page, size):
        users, counts, total = await self.repo.users(query, page, size)
        return paged(
            [self.user_response(u, counts.get(u.id, 0)) for u in users],
            page,
            size,
            total,
        )

    async def toggle_user(self, actor, user_id):
        if actor == user_id:
            raise ApiError(400, "Cannot disable your own administrator account.")
        user = await self.repo.user(user_id, locked=True)
        if user is None:
            raise ApiError(404, "User not found.")
        user.disabled_at = (
            datetime.now(timezone.utc) if user.disabled_at is None else None
        )
        disabled = user.disabled_at is not None
        await self.session.commit()
        if disabled:
            await self.realtime.close_user(user_id)
        return self.user_response(
            user, await self.repo.count(Item, Item.posted_by == user.id)
        )

    async def items(self, query, lifecycle, publication, page, size):
        rows, images, total = await self.repo.items(
            query, lifecycle, publication, page, size
        )
        values = []
        for item, author, point in rows:
            values.append(
                {
                    "id": item.id,
                    "title": item.title,
                    "publicDescription": item.public_description,
                    "foundArea": item.found_area,
                    "foundTimePrecision": item.found_time_precision,
                    "foundOn": item.found_on,
                    "foundFrom": item.found_from,
                    "foundUntil": item.found_until,
                    "lifecycle": item.lifecycle,
                    "publicationState": item.publication_state,
                    "rowVersion": item.row_version,
                    "createdAt": item.created_at,
                    "updatedAt": item.updated_at,
                    "authorId": author.id,
                    "authorDisplayName": author.display_name,
                    "authorEmail": author.email,
                    "custodyKind": item.custody_kind,
                    "holderPointId": item.holder_point_id,
                    "holderPointName": point.name if point else None,
                    "images": [
                        {
                            "id": im.id,
                            "position": im.position,
                            "contentVersion": im.content_version,
                            "processingState": im.processing_state,
                            "reviewState": im.review_state,
                            "failureCode": im.failure_code,
                            "retiredAt": im.retired_at,
                            "previewUrl": f"/api/items/{item.id}/images/{im.id}/content",
                            "redactionModelId": im.redaction_model_id,
                            "redactionProfile": im.redaction_profile,
                        }
                        for im in images
                        if im.item_id == item.id
                    ],
                }
            )
        return paged(values, page, size, total)

    async def publication(self, item_id, state):
        wf = RecoveryWorkflow(self.session)
        item = await wf.item(item_id, locked=True)
        if state == "published" and (
            item.lifecycle != "active" or not await wf.public_images(item.id)
        ):
            raise ApiError(
                400, "Publication requires an active item with an approved image."
            )
        item.publication_state = state
        wf.changed(item)
        await wf.flush_events()
        await self.session.commit()
        return {
            "id": item.id,
            "publicationState": item.publication_state,
            "rowVersion": item.row_version,
            "updatedAt": item.updated_at,
        }

    async def retire_image(self, actor, item_id, image_id):
        wf = RecoveryWorkflow(self.session)
        item = await wf.item(item_id, locked=True)
        image = await self.repo.image(item_id, image_id)
        if image is None:
            raise ApiError(404, "Image not found.")
        if image.retired_at is None:
            obj = await ImageRepository(self.session).object(
                image.processed_object_id, locked=True
            )
            retire_output(image, obj, actor, datetime.now(timezone.utc))
            await self.session.flush()
            if item.publication_state == "published" and not await wf.public_images(
                item_id
            ):
                item.publication_state = "hidden"
            wf.changed(item)
            await wf.flush_events()
            await self.session.commit()
        return {
            "id": image.id,
            "itemId": item.id,
            "retiredAt": image.retired_at,
            "reviewState": image.review_state,
        }

    async def point_response(self, point):
        staff, items = await self.points.counts(point.id)
        return {
            **point_response(point),
            "active": point.active,
            "createdAt": point.created_at,
            "staffCount": staff,
            "itemsCount": items,
        }

    async def list_points(self):
        return [await self.point_response(p) for p in await self.points.list()]

    async def create_point(self, body):
        point = ReceptionPoint(
            name=body.name,
            public_address=body.public_address,
            directions=body.directions.strip() or None if body.directions else None,
            active=True,
        )
        self.session.add(point)
        await self.session.commit()
        return await self.point_response(point)

    async def toggle_point(self, point_id):
        point = await self.points.get(point_id, locked=True)
        if point is None:
            raise ApiError(404, "Reception point not found.")
        point.active = not point.active
        await self.session.commit()
        return await self.point_response(point)

    async def staff(self, point_id):
        if await self.points.get(point_id) is None:
            raise ApiError(404, "Reception point not found.")
        return [staff_response(s, u) for s, u in await self.points.staff(point_id)]

    async def assign_staff(self, point_id, body):
        if not body.can_receive and not body.can_return:
            raise ApiError(400, "Staff must have receive or return permission.")
        if await self.points.get(point_id, locked=True) is None:
            raise ApiError(404, "Reception point not found.")
        user = await self.repo.user_by_email(body.user_email)
        if user is None:
            raise ApiError(404, "User not found.")
        staff = await self.session.get(PointStaff, (point_id, user.id))
        if staff is None:
            staff = PointStaff(point_id=point_id, user_id=user.id)
            self.session.add(staff)
        staff.can_receive, staff.can_return = body.can_receive, body.can_return
        staff.assigned_at, staff.revoked_at = datetime.now(timezone.utc), None
        await self.session.commit()
        return staff_response(staff, user)

    async def revoke_staff(self, point_id, user_id):
        if await self.points.get(point_id, locked=True) is None:
            raise ApiError(404, "Reception point not found.")
        staff = await self.session.get(PointStaff, (point_id, user_id))
        if staff is None:
            raise ApiError(404, "Staff assignment not found.")
        staff.revoked_at = datetime.now(timezone.utc)
        await self.session.commit()
