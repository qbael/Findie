from sqlalchemy import select
from backend.app.features.reception_points.model import PointStaff, ReceptionPoint
from backend.app.features.users.model import ApplicationUser


class UserRepo:
    def __init__(self, session):
        self.session = session

    async def get(self, user_id):
        return await self.session.get(ApplicationUser, user_id)

    async def managed_points(self, user_id):
        rows = await self.session.execute(
            select(ReceptionPoint.id, ReceptionPoint.name)
            .join(PointStaff, PointStaff.point_id == ReceptionPoint.id)
            .where(
                PointStaff.user_id == user_id,
                PointStaff.revoked_at.is_(None),
                ReceptionPoint.active,
            )
            .order_by(ReceptionPoint.name, ReceptionPoint.id)
        )
        return [{"id": row.id, "name": row.name} for row in rows]
