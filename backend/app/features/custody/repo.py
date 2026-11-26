from sqlalchemy import select
from backend.app.features.custody.model import CustodyEvent
from backend.app.shared.pagination import paginate


class CustodyRepo:
    def __init__(self, session):
        self.session = session

    async def list(self, item_id, page, size):
        return await paginate(
            self.session,
            select(CustodyEvent)
            .where(CustodyEvent.item_id == item_id)
            .order_by(CustodyEvent.custody_version),
            page,
            size,
        )
