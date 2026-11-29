"""PostgreSQL-leased maintenance; only durable, privacy-safe inputs are retried."""

import asyncio
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4
from sqlalchemy import select, or_, and_, exists, update
from backend.app.shared.model import IndexOutbox
from backend.app.features.images.model import ItemImage, StoredObject
from backend.app.features.items.model import Item
from backend.app.features.users.model import ApplicationUser
from backend.app.features.saved_searches.model import SavedSearch, SavedSearchMatch
from backend.app.features.search.repo import SearchRepository
from backend.app.features.search.service import SearchService
from backend.app.features.search.schema import SearchFilter
from backend.app.features.images import privacy
from backend.app.shared.recovery import dotnet_json


def now():
    return datetime.now(timezone.utc)


class Maintenance:
    def __init__(self, app):
        self.app = app
        self.factory = app.state.session_factory
        self.ai = app.state.ai
        self.storage = app.state.storage

    async def finish_index(self, job, state, error=None):
        async with self.factory() as session:
            current = await session.scalar(
                select(IndexOutbox).where(IndexOutbox.id == job.id).with_for_update()
            )
            if (
                not current
                or current.status != "running"
                or current.lease_token != job.lease_token
                or current.lease_until <= now()
            ):
                return
            current.status = state
            current.last_error_code = error
            current.lease_token = None
            current.lease_until = None
            current.finished_at = None if state == "retry" else now()
            current.next_attempt_at = now() + timedelta(seconds=5 * 2**current.attempts)
            await session.commit()

    async def index_one(self, *, text_only=False):
        if not self.ai.ready:
            return False
        async with self.factory() as session:
            job = await session.scalar(
                select(IndexOutbox)
                .where(
                    or_(
                        and_(
                            IndexOutbox.status.in_(["pending", "retry"]),
                            IndexOutbox.next_attempt_at <= now(),
                        ),
                        and_(
                            IndexOutbox.status == "running",
                            IndexOutbox.lease_until <= now(),
                        ),
                    )
                )
                .order_by(IndexOutbox.next_attempt_at, IndexOutbox.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if not job:
                return False
            if job.attempts >= job.max_attempts:
                job.status = "failed"
                job.finished_at = now()
                job.last_error_code = "attempts_exhausted"
                job.lease_token = None
                job.lease_until = None
                await session.commit()
                return True
            job.status = "running"
            job.attempts += 1
            job.lease_token = uuid4()
            job.lease_until = now() + timedelta(seconds=90)
            await session.commit()
        try:
            snapshot = job.payload
            if (
                sha256(dotnet_json(snapshot, sort_keys=True).encode()).hexdigest()
                != job.payload_sha256
            ):
                raise ValueError("invalid_outbox_checksum")
            deadline = now() + timedelta(seconds=75)
            async with asyncio.timeout(75):
                if job.event_kind == "tombstone":
                    await self.ai.store.remove(snapshot, job.payload_sha256, deadline)
                else:
                    async with self.factory() as session:
                        item = await session.get(Item, job.item_id)
                        if (
                            not item
                            or item.publication_state != "published"
                            or item.lifecycle != "active"
                            or item.document_version != job.document_version
                        ):
                            await self.finish_index(job, "obsolete")
                            return True
                        images = await SearchRepository(session).public_images(item.id)
                        cached = {
                            str(image.id): (image.original_embedding, obj)
                            for image, obj in images
                        }
                    doc = snapshot["document"]
                    text = f"{doc['title']}\n{doc['publicDescription']}\nKhu vực nhặt được: {doc['foundArea']}"
                    async with self.ai.capacity:
                        vector = await self.ai.ollama.embed(text)
                    vectors = {str(job.item_id): vector}
                    if self.ai.settings.image_search_enabled and not text_only:
                        for source in snapshot["sources"]:
                            if source["kind"] != "image":
                                continue
                            original, obj = cached[str(source["id"])]
                            if original:
                                if (
                                    original.get("modelId"),
                                    original.get("modelRevision"),
                                    original.get("dimensions"),
                                ) != (
                                    self.ai.settings.model_id,
                                    self.ai.settings.revision,
                                    self.ai.settings.dimensions,
                                ):
                                    raise ValueError(
                                        "original_embedding_requires_reupload"
                                    )
                                vectors[str(source["id"])] = original["vector"]
                            else:
                                # shortcut: legacy images lack original vectors; keep approved-output fallback until reupload.
                                body = await self.storage.read(obj)
                                normalized = await privacy.normalize(
                                    body, obj.content_type
                                )
                                async with self.ai.capacity:
                                    vectors[
                                        str(source["id"])
                                    ] = await self.ai.ollama.embed_image(normalized)
                    await self.ai.store.upsert(
                        snapshot,
                        job.payload_sha256,
                        vectors,
                        deadline,
                        text_only=text_only
                        or not self.ai.settings.image_search_enabled,
                    )
            await self.finish_index(job, "succeeded")
        except asyncio.CancelledError:
            raise
        except Exception as error:
            terminal = job.attempts >= job.max_attempts or isinstance(error, ValueError)
            code = (
                "original_embedding_requires_reupload"
                if str(error) == "original_embedding_requires_reupload"
                else "processing_failed"
            )
            await self.finish_index(job, "failed" if terminal else "retry", code)
        return True

    async def cleanup_one(self):
        if not self.storage.configured:
            return False
        async with self.factory() as session:
            referenced = exists(
                select(ItemImage.id).where(
                    ItemImage.processed_object_id == StoredObject.id
                )
            )
            obj = await session.scalar(
                select(StoredObject)
                .where(
                    StoredObject.object_kind == "processed",
                    StoredObject.cleanup_attempts < 5,
                    ~referenced,
                    or_(
                        and_(
                            StoredObject.object_state == "reserved",
                            StoredObject.expires_at <= now(),
                        ),
                        and_(
                            StoredObject.object_state == "delete_pending",
                            StoredObject.cleanup_next_at <= now(),
                        ),
                    ),
                )
                .order_by(StoredObject.cleanup_next_at, StoredObject.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if not obj:
                return False
            obj.object_state = "delete_pending"
            obj.cleanup_attempts += 1
            obj.cleanup_next_at = now() + timedelta(minutes=2)
            await session.commit()
        failed = False
        try:
            await self.storage.delete(obj)
        except asyncio.CancelledError:
            raise
        except Exception:
            failed = True
        async with self.factory() as session:
            current = await session.scalar(
                select(StoredObject).where(StoredObject.id == obj.id).with_for_update()
            )
            if (
                current.object_state != "delete_pending"
                or current.cleanup_attempts != obj.cleanup_attempts
            ):
                return True
            if failed:
                current.last_error_code = "storage_unavailable"
                current.cleanup_next_at = (
                    now() + timedelta(minutes=current.cleanup_attempts * 2)
                    if current.cleanup_attempts < 5
                    else None
                )
            else:
                current.object_state = "deleted"
                current.deleted_at = now()
                current.cleanup_next_at = None
                current.last_error_code = None
            await session.commit()
        return True

    async def saved_one(self):
        if not self.ai.ready:
            return False
        async with self.factory() as session:
            job = await session.scalar(
                select(SavedSearch)
                .where(
                    SavedSearch.needs_refresh.is_(False),
                    SavedSearch.next_check_at <= now(),
                    or_(
                        SavedSearch.lease_until.is_(None),
                        SavedSearch.lease_until <= now(),
                    ),
                    exists(
                        select(ApplicationUser.id).where(
                            ApplicationUser.id == SavedSearch.user_id,
                            ApplicationUser.disabled_at.is_(None),
                        )
                    ),
                )
                .order_by(SavedSearch.next_check_at, SavedSearch.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if not job:
                return False
            job.lease_token = uuid4()
            job.lease_until = now() + timedelta(minutes=2)
            await session.commit()
        settings = self.ai.settings
        mismatch = (job.model_id, job.model_revision, job.dimensions) != (
            settings.model_id,
            settings.revision,
            settings.dimensions,
        )
        try:
            page = None
            if not mismatch:
                async with asyncio.timeout(30):
                    vector = (
                        await self.ai.ollama.embed(job.text, query=True)
                        if job.text
                        else None
                    )
                    page = await self.ai.store.saved_matches(
                        vector,
                        [image["vector"] for image in job.image_embeddings],
                        from_date=job.from_,
                        until=job.until,
                        after_item_id=job.after_item_id,
                    )
            async with self.factory() as session:
                current = await session.scalar(
                    select(SavedSearch)
                    .where(SavedSearch.id == job.id)
                    .with_for_update()
                )
                if (
                    not current
                    or current.lease_token != job.lease_token
                    or current.lease_until <= now()
                ):
                    return True
                if mismatch:
                    current.needs_refresh = True
                else:
                    identifiers = [row["itemId"] for row in page["candidates"]]
                    if identifiers:
                        from uuid import UUID

                        await session.execute(
                            select(Item.id)
                            .where(Item.id.in_([UUID(value) for value in identifiers]))
                            .order_by(Item.id)
                            .with_for_update(read=True)
                        )
                    repo = SearchRepository(session)
                    items = await repo.items(identifiers)
                    filter = SearchFilter(**{"from": job.from_, "until": job.until})
                    for candidate in page["candidates"]:
                        item = items.get(candidate["itemId"])
                        if (
                            not item
                            or item.publication_state != "published"
                            or item.lifecycle != "active"
                            or item.posted_by == job.user_id
                            or item.holder_user_id == job.user_id
                            or not SearchService.matches(item, filter)
                            or not await repo.public_images(item.id)
                            or not await repo.current_sources(item, candidate)
                        ):
                            continue
                        match = await session.get(SavedSearchMatch, (job.id, item.id))
                        if not match:
                            match = SavedSearchMatch(
                                saved_search_id=job.id,
                                item_id=item.id,
                                created_at=now(),
                            )
                            session.add(match)
                        match.document_version = item.document_version
                        match.score = candidate["relevanceScore"]
                    from uuid import UUID

                    current.after_item_id = (
                        UUID(page["nextAfter"]) if page["nextAfter"] else None
                    )
                    current.next_check_at = now()
                    if not current.after_item_id:
                        current.last_checked_at = current.next_check_at
                        current.next_check_at += timedelta(
                            seconds=settings.saved_search_interval_seconds
                        )
                current.lease_token = None
                current.lease_until = None
                await session.commit()
        except asyncio.CancelledError:
            raise
        except Exception:
            async with self.factory() as session:
                await session.execute(
                    update(SavedSearch)
                    .where(
                        SavedSearch.id == job.id,
                        SavedSearch.lease_token == job.lease_token,
                    )
                    .values(
                        next_check_at=now() + timedelta(minutes=1),
                        lease_token=None,
                        lease_until=None,
                    )
                )
                await session.commit()
        return True


async def loop(callback, seconds):
    import logging

    log = logging.getLogger(__name__)
    while True:
        try:
            if await callback():
                continue
        except asyncio.CancelledError:
            raise
        except Exception as error:
            log.warning("Maintenance deferred (%s).", type(error).__name__)
        await asyncio.sleep(seconds)


async def start_maintenance(app):
    app.state.maintenance_tasks = []
    if not app.state.settings.maintenance_enabled:
        return
    maintenance = Maintenance(app)
    app.state.maintenance = maintenance
    app.state.maintenance_tasks = [
        asyncio.create_task(loop(maintenance.index_one, 5)),
        asyncio.create_task(loop(maintenance.cleanup_one, 30)),
        asyncio.create_task(loop(maintenance.saved_one, 30)),
    ]


async def stop_maintenance(app):
    tasks = getattr(app.state, "maintenance_tasks", [])
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
