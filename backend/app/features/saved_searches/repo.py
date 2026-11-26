from sqlalchemy import select, delete, exists
from backend.app.features.saved_searches.model import SavedSearch, SavedSearchMatch
from backend.app.features.items.model import Item
from backend.app.features.images.model import ItemImage, StoredObject


class SavedSearchRepository:
    def __init__(self, session):
        self.session = session

    async def list(self, actor):
        return list(
            (
                await self.session.scalars(
                    select(SavedSearch)
                    .where(SavedSearch.user_id == actor)
                    .order_by(SavedSearch.created_at.desc(), SavedSearch.id)
                )
            ).all()
        )

    async def get(self, actor, identifier, locked=False):
        query = select(SavedSearch).where(
            SavedSearch.id == identifier, SavedSearch.user_id == actor
        )
        if locked:
            query = query.with_for_update()
        return await self.session.scalar(query)

    async def matches(self, search):
        approved = exists(
            select(ItemImage.id)
            .join(StoredObject, StoredObject.id == ItemImage.processed_object_id)
            .where(
                ItemImage.item_id == Item.id,
                ItemImage.retired_at.is_(None),
                ItemImage.processing_state == "ready",
                ItemImage.review_state == "approved",
                StoredObject.object_state == "validated",
                StoredObject.object_kind == "processed",
            )
        )
        return (
            await self.session.execute(
                select(SavedSearchMatch, Item)
                .join(Item, Item.id == SavedSearchMatch.item_id)
                .where(
                    SavedSearchMatch.saved_search_id == search.id,
                    SavedSearchMatch.document_version == Item.document_version,
                    Item.lifecycle == "active",
                    Item.publication_state == "published",
                    approved,
                )
            )
        ).all()

    async def delete(self, search):
        await self.session.execute(
            delete(SavedSearchMatch).where(
                SavedSearchMatch.saved_search_id == search.id
            )
        )
        await self.session.delete(search)
