from sqlalchemy import select
from backend.app.features.images.model import ItemImage, StoredObject


class ImageRepository:
    def __init__(self, session):
        self.session = session

    async def list(self, item_id):
        return list(
            (
                await self.session.scalars(
                    select(ItemImage)
                    .where(ItemImage.item_id == item_id)
                    .order_by(ItemImage.position, ItemImage.created_at)
                )
            ).all()
        )

    async def get(self, item_id, image_id, locked=False):
        query = select(ItemImage).where(
            ItemImage.id == image_id, ItemImage.item_id == item_id
        )
        if locked:
            query = query.with_for_update()
        return await self.session.scalar(query)

    async def object(self, identifier, locked=False):
        if identifier is None:
            return None
        query = select(StoredObject).where(StoredObject.id == identifier)
        if locked:
            query = query.with_for_update()
        return await self.session.scalar(query)
