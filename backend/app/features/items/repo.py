from datetime import datetime, time, timedelta, timezone
from sqlalchemy import delete, exists, func, or_, select
from backend.app.features.items.model import Item, VerificationQuestion
from backend.app.features.reception_points.model import PointStaff, ReceptionPoint
from backend.app.shared.pagination import paginate


class ItemRepo:
    def __init__(self, session):
        self.session = session

    async def list(self, actor, filters):
        query = select(Item).where(Item.lifecycle != "deleted")
        staff = exists(
            select(PointStaff.user_id)
            .join(ReceptionPoint, ReceptionPoint.id == PointStaff.point_id)
            .where(
                PointStaff.user_id == actor,
                PointStaff.point_id == Item.holder_point_id,
                PointStaff.revoked_at.is_(None),
                ReceptionPoint.active.is_(True),
                or_(PointStaff.can_receive, PointStaff.can_return),
            )
        )
        if filters.scope == "mine":
            query = query.where(
                or_(Item.posted_by == actor, Item.holder_user_id == actor)
            )
        elif filters.scope == "managed":
            query = query.where(
                or_(
                    Item.holder_user_id == actor,
                    (Item.custody_kind == "external") & (Item.posted_by == actor),
                    staff,
                )
            )
        else:
            query = query.where(
                Item.publication_state == "published", Item.lifecycle == "active"
            )
        if filters.q and filters.q.strip():
            query = query.where(
                or_(
                    Item.title.icontains(filters.q.strip(), autoescape=True),
                    Item.public_description.icontains(
                        filters.q.strip(), autoescape=True
                    ),
                )
            )
        if filters.area and filters.area.strip():
            query = query.where(
                Item.found_area.icontains(filters.area.strip(), autoescape=True)
            )
        if filters.point_id:
            query = query.where(Item.holder_point_id == filters.point_id)
        zone = timezone(timedelta(hours=7))
        if filters.from_date:
            start = datetime.combine(filters.from_date, time.min, zone)
            query = query.where(
                or_(
                    Item.found_on >= filters.from_date,
                    func.coalesce(Item.found_until, Item.found_from) >= start,
                )
            )
        if filters.until:
            end = datetime.combine(filters.until + timedelta(days=1), time.min, zone)
            query = query.where(
                or_(Item.found_on <= filters.until, Item.found_from < end)
            )
        return await paginate(
            self.session,
            query.order_by(Item.created_at.desc(), Item.id),
            filters.page,
            filters.page_size,
        )

    async def questions(self, item_id):
        return list(
            (
                await self.session.scalars(
                    select(VerificationQuestion)
                    .where(VerificationQuestion.item_id == item_id)
                    .order_by(VerificationQuestion.slot)
                )
            ).all()
        )

    async def replace_questions(self, item_id, questions):
        await self.session.execute(
            delete(VerificationQuestion).where(VerificationQuestion.item_id == item_id)
        )
        self.session.add_all(
            [
                VerificationQuestion(item_id=item_id, slot=i + 1, question_text=value)
                for i, value in enumerate(questions)
            ]
        )
