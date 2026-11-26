from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4
from sqlalchemy import select, func
from backend.app.features.saved_searches.model import SavedSearch
from backend.app.features.saved_searches.repo import SavedSearchRepository
from backend.app.features.users.model import ApplicationUser
from backend.app.shared.recovery import RecoveryWorkflow
from backend.app.shared.errors import ApiError


class SavedSearchService:
    def __init__(self, session, ai):
        self.session = session
        self.ai = ai
        self.repo = SavedSearchRepository(session)
        self.workflow = RecoveryWorkflow(session)

    async def response(self, value):
        rows = await self.repo.matches(value)
        rows.sort(
            key=lambda row: (
                bool(value.area)
                and value.area.casefold() not in row[1].found_area.casefold(),
                -row[0].score,
                -row[0].created_at.timestamp(),
            )
        )
        return {
            "id": value.id,
            "text": value.text,
            "imageCount": len(value.image_embeddings),
            "area": value.area,
            "from": value.from_,
            "until": value.until,
            "lostAt": value.lost_at,
            "createdAt": value.created_at,
            "lastCheckedAt": value.last_checked_at,
            "needsRefresh": value.needs_refresh,
            "matches": [
                {
                    "itemId": item.id,
                    "title": item.title,
                    "foundArea": item.found_area,
                    "score": match.score,
                    "createdAt": match.created_at,
                    "readAt": match.read_at,
                }
                for match, item in rows
            ],
        }

    async def list(self, actor):
        return [await self.response(value) for value in await self.repo.list(actor)]

    async def create(self, actor, key, filter, text, images):
        lost_at = filter.lost_at.astimezone(timezone.utc) if filter.lost_at else None
        request = {
            "text": text,
            "area": filter.area,
            "from": filter.from_,
            "until": filter.until,
            "lostAt": lost_at,
            "images": [
                {"sha256": sha256(body).hexdigest(), "mime": mime}
                for body, mime in images
            ],
        }
        replay = await self.workflow.replayed(
            actor, key, "search.save", request, "saved_search"
        )
        if replay:
            value = await self.repo.get(actor, replay)
            if not value:
                raise ApiError(404, "Saved search no longer exists.")
            return await self.response(value)
        if not self.ai.ready:
            raise ApiError(503, "AI search is not configured.")
        await self.session.commit()
        embeddings = []
        for body, mime in images:
            try:
                value = await self.ai.original_embedding(body, mime, ocr=False)
            except ValueError:
                raise ApiError(400, "Invalid saved-search image.") from None
            except Exception:
                raise ApiError(
                    503, "AI image embedding failed; nothing was saved."
                ) from None
            if value is None:
                raise ApiError(503, "Image search is not configured.")
            embeddings.append(value)
        settings = self.ai.settings
        identifier = uuid4()

        async def save():
            user = await self.session.scalar(
                select(ApplicationUser)
                .where(ApplicationUser.id == actor)
                .with_for_update()
            )
            if not user or user.disabled_at:
                raise ApiError(403, "Account is unavailable.")
            count = await self.session.scalar(
                select(func.count())
                .select_from(SavedSearch)
                .where(SavedSearch.user_id == actor)
            )
            if count >= 20:
                raise ApiError(409, "Keep at most twenty saved searches per account.")
            value = SavedSearch(
                id=identifier,
                user_id=actor,
                text=text,
                area=filter.area,
                from_=filter.from_,
                until=filter.until,
                lost_at=lost_at,
                image_embeddings=embeddings,
                model_id=settings.model_id,
                model_revision=settings.revision,
                dimensions=settings.dimensions,
                created_at=datetime.now(timezone.utc),
                next_check_at=datetime.now(timezone.utc),
                needs_refresh=False,
            )
            self.session.add(value)
            return identifier

        result = await self.workflow.write(
            actor, key, "search.save", request, "saved_search", 201, save
        )
        return await self.response(await self.repo.get(actor, result))

    async def delete(self, actor, identifier):
        value = await self.repo.get(actor, identifier, locked=True)
        if not value:
            raise ApiError(404, "Saved search not found.")
        await self.repo.delete(value)
        await self.session.commit()

    async def read(self, actor, identifier, item_id):
        value = await self.repo.get(actor, identifier, locked=True)
        if not value:
            raise ApiError(404, "Saved search not found.")
        match = next(
            (
                match
                for match, item in await self.repo.matches(value)
                if item.id == item_id
            ),
            None,
        )
        if not match:
            raise ApiError(404, "Match not found.")
        match.read_at = datetime.now(timezone.utc)
        await self.session.commit()
