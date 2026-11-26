from sqlalchemy import exists, or_, select
from backend.app.features.intakes.model import IntakeRequest
from backend.app.features.reception_points.model import PointStaff, ReceptionPoint
from backend.app.shared.pagination import paginate


class IntakeRepo:
    def __init__(self, session):
        self.session = session

    async def get(self, intake_id, locked=False):
        query = select(IntakeRequest).where(IntakeRequest.id == intake_id)
        if locked:
            query = query.with_for_update().execution_options(populate_existing=True)
        return await self.session.scalar(query)

    async def existing(self, item, point_id):
        return bool(
            await self.session.scalar(
                select(IntakeRequest.id)
                .where(
                    IntakeRequest.item_id == item.id,
                    IntakeRequest.target_point_id == point_id,
                    IntakeRequest.source_custody_version == item.custody_version,
                    IntakeRequest.status == "pending",
                )
                .limit(1)
            )
        )

    async def list(self, actor, point_id, page, size):
        permission = exists(
            select(PointStaff.user_id)
            .join(ReceptionPoint, ReceptionPoint.id == PointStaff.point_id)
            .where(
                PointStaff.user_id == actor,
                PointStaff.point_id == IntakeRequest.target_point_id,
                PointStaff.revoked_at.is_(None),
                PointStaff.can_receive.is_(True),
                ReceptionPoint.active.is_(True),
            )
        )
        query = select(IntakeRequest).where(
            or_(IntakeRequest.requested_by == actor, permission)
        )
        if point_id:
            query = query.where(IntakeRequest.target_point_id == point_id)
        return await paginate(
            self.session,
            query.order_by(IntakeRequest.created_at.desc(), IntakeRequest.id),
            page,
            size,
        )
