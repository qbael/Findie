from hashlib import sha256
from uuid import UUID
from sqlalchemy import select
from backend.app.features.items.model import Item
from backend.app.features.images.model import ItemImage, StoredObject
from backend.app.features.search.materials import sources


class SearchRepository:
    def __init__(self, session):
        self.session = session

    async def items(self, identifiers):
        if not identifiers:
            return {}
        rows = (
            await self.session.scalars(
                select(Item)
                .where(Item.id.in_([UUID(str(value)) for value in identifiers]))
                .execution_options(populate_existing=True)
            )
        ).all()
        return {str(item.id): item for item in rows}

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
        return result.all()

    async def current_sources(self, item, candidate):
        images = {
            str(image.id): (image, obj)
            for image, obj in await self.public_images(item.id)
        }
        for source in sources(candidate):
            if source["documentVersion"] != item.document_version:
                return False
            if source["sourceKind"] == "text":
                if (
                    source["sourceId"] != str(item.id)
                    or source["sourceVersion"] != item.content_version
                    or source["sourceSha256"]
                    != sha256(
                        (item.title + "\n" + item.public_description).encode()
                    ).hexdigest()
                ):
                    return False
            elif source["sourceKind"] == "image":
                row = images.get(source["sourceId"])
                if (
                    not row
                    or row[0].content_version != source["sourceVersion"]
                    or row[1].sha256 != source["sourceSha256"]
                ):
                    return False
            else:
                return False
        return True
