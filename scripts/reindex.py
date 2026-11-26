"""Remove legacy OCR-derived text and rebuild current public text projections."""

import asyncio
from types import SimpleNamespace

from sqlalchemy import select, text

from backend.app.features.items.model import Item
from backend.app.infrastructure.inference.engine import init_ai, close_ai
from backend.app.infrastructure.maintenance.run import Maintenance, now
from backend.app.shared.database import init_database, close_database
from backend.app.shared.model import IndexOutbox
from backend.app.shared.recovery import RecoveryWorkflow
from config.backend.settings import get_settings


async def rebuild(app):
    if not await app.state.ai.probe():
        raise RuntimeError(
            "The pinned inference gateway and search database must be ready."
        )
    async with (
        app.state.session_factory() as business,
        app.state.search_session_factory() as search,
    ):
        items = (
            await business.scalars(
                select(Item).where(
                    Item.publication_state == "published", Item.lifecycle == "active"
                )
            )
        ).all()
        workflow = RecoveryWorkflow(business)
        jobs = []
        for item in items:
            job = await business.scalar(
                select(IndexOutbox).where(
                    IndexOutbox.item_id == item.id,
                    IndexOutbox.document_version == item.document_version,
                )
            )
            if job is None:
                workflow.enqueue(item)
            else:
                job.status, job.attempts, job.next_attempt_at = "pending", 0, now()
                job.finished_at = job.lease_token = job.lease_until = (
                    job.last_error_code
                ) = None
            jobs.append((item.id, item.document_version))
        await workflow.flush_events()
        await search.execute(
            text("DELETE FROM ai_documents WHERE processing_profile = 'text-v1'")
        )
        await search.execute(
            text(
                "UPDATE ai_documents SET search_terms = ''::tsvector, location_tokens = '{}'"
            )
        )
        await search.execute(
            text("UPDATE ai_search_state SET version = gen_random_uuid()")
        )
        await search.commit()
        await business.commit()
    maintenance = Maintenance(app)
    while await maintenance.index_one(text_only=True):
        pass
    async with app.state.session_factory() as session:
        for item_id, version in jobs:
            status = await session.scalar(
                select(IndexOutbox.status).where(
                    IndexOutbox.item_id == item_id,
                    IndexOutbox.document_version == version,
                )
            )
            if status != "succeeded":
                raise RuntimeError(
                    "Public text reindex did not finish. Resolve the pending or failed jobs before opening traffic."
                )
    print(f"Rebuilt public text for {len(jobs)} published items.")


async def main():
    app = SimpleNamespace(state=SimpleNamespace(settings=get_settings()))
    init_database(app, app.state.settings)
    await init_ai(app)
    try:
        await rebuild(app)
    finally:
        await close_ai(app)
        await close_database(app)


if __name__ == "__main__":
    asyncio.run(main())
