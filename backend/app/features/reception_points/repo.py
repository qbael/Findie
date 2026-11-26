from sqlalchemy import select, func
from backend.app.features.reception_points.model import ReceptionPoint, PointStaff
from backend.app.features.items.model import Item
from backend.app.features.users.model import ApplicationUser


class ReceptionPointRepo:
    def __init__(self, session):
        self.session = session

    async def get(self, point_id, active=False, locked=False):
        query = select(ReceptionPoint).where(ReceptionPoint.id == point_id)
        if active:
            query = query.where(ReceptionPoint.active)
        if locked:
            query = query.with_for_update()
        return await self.session.scalar(query)

    async def list(self, active=False):
        query = select(ReceptionPoint).order_by(ReceptionPoint.name, ReceptionPoint.id)
        return list(
            (
                await self.session.scalars(
                    query.where(ReceptionPoint.active) if active else query
                )
            ).all()
        )

    async def counts(self, point_id):
        staff = await self.session.scalar(
            select(func.count())
            .select_from(PointStaff)
            .where(PointStaff.point_id == point_id, PointStaff.revoked_at.is_(None))
        )
        items = await self.session.scalar(
            select(func.count())
            .select_from(Item)
            .where(Item.holder_point_id == point_id, Item.lifecycle == "active")
        )
        return staff, items

    async def staff(self, point_id):
        return (
            await self.session.execute(
                select(PointStaff, ApplicationUser)
                .join(ApplicationUser, ApplicationUser.id == PointStaff.user_id)
                .where(PointStaff.point_id == point_id)
                .order_by(PointStaff.assigned_at.desc())
            )
        ).all()
