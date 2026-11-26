from sqlalchemy import and_, or_, select
from backend.app.features.claims.model import Claim, ClaimAnswer
from backend.app.features.items.model import Item
from backend.app.shared.pagination import paginate


class ClaimRepo:
    def __init__(self, session):
        self.session = session

    async def get(self, claim_id, locked=False):
        query = select(Claim).where(Claim.id == claim_id)
        if locked:
            query = query.with_for_update().execution_options(populate_existing=True)
        return await self.session.scalar(query)

    async def answers(self, claim_id):
        return list(
            (
                await self.session.scalars(
                    select(ClaimAnswer)
                    .where(ClaimAnswer.claim_id == claim_id)
                    .order_by(ClaimAnswer.slot)
                )
            ).all()
        )

    async def existing(self, actor, item):
        return bool(
            await self.session.scalar(
                select(Claim.id)
                .where(
                    Claim.item_id == item.id,
                    Claim.claimant_user_id == actor,
                    Claim.source_custody_version == item.custody_version,
                    Claim.status.in_(["pending", "approved"]),
                )
                .limit(1)
            )
        )

    async def list(self, actor, item_id, page, size):
        query = (
            select(Claim)
            .join(Item, Item.id == Claim.item_id)
            .where(
                or_(
                    Claim.claimant_user_id == actor,
                    and_(
                        Claim.reviewer_user_id == actor,
                        Item.holder_user_id == actor,
                        Item.custody_version == Claim.source_custody_version,
                    ),
                )
            )
        )
        if item_id:
            query = query.where(Claim.item_id == item_id)
        return await paginate(
            self.session, query.order_by(Claim.created_at.desc(), Claim.id), page, size
        )
