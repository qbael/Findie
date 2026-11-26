from sqlalchemy import select, func, or_
from backend.app.features.conversations.model import Conversation, Message
from backend.app.features.claims.model import Claim
from backend.app.features.items.model import Item


class ConversationRepo:
    def __init__(self, session):
        self.session = session

    def authorized(self, actor):
        return (
            select(Conversation, Claim, Item)
            .join(Claim, Claim.id == Conversation.claim_id)
            .join(Item, Item.id == Claim.item_id)
            .where(
                Claim.status == "approved",
                or_(Claim.claimant_user_id == actor, Claim.reviewer_user_id == actor),
            )
        )

    async def get(self, actor, conversation_id, locked=False):
        query = self.authorized(actor).where(Conversation.claim_id == conversation_id)
        if locked:
            query = query.with_for_update(of=Item).execution_options(
                populate_existing=True
            )
        return (await self.session.execute(query)).first()

    async def list(self, actor, page, size):
        query = self.authorized(actor)
        total = await self.session.scalar(
            select(func.count()).select_from(query.subquery())
        )
        rows = (
            await self.session.execute(
                query.order_by(Conversation.created_at.desc(), Conversation.claim_id)
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()
        return rows, total

    async def messages(self, conversation_id, after, limit):
        return list(
            (
                await self.session.scalars(
                    select(Message)
                    .where(
                        Message.conversation_id == conversation_id,
                        Message.message_sequence > after,
                    )
                    .order_by(Message.message_sequence)
                    .limit(limit + 1)
                )
            ).all()
        )

    async def existing(self, conversation_id, actor, key):
        return await self.session.scalar(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.sender_user_id == actor,
                Message.client_message_id == key,
            )
        )
