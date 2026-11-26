from backend.app.features.conversations.repo import ConversationRepo
from backend.app.features.conversations.model import Message
from backend.app.shared.errors import ApiError
from backend.app.shared.recovery import public


def can_send(claim, item):
    return (
        claim.status == "approved"
        and item.lifecycle == "active"
        and item.custody_kind == "person"
        and item.holder_user_id == claim.reviewer_user_id
        and item.custody_version == claim.source_custody_version
    )


def conversation_response(row):
    conversation, claim, item = row
    return {
        "id": conversation.claim_id,
        "itemId": claim.item_id,
        "itemTitle": item.title if public(item) else None,
        "claimantUserId": claim.claimant_user_id,
        "reviewerUserId": claim.reviewer_user_id,
        "canSend": can_send(claim, item),
        "createdAt": conversation.created_at,
    }


def message_response(message):
    return {
        "id": message.id,
        "conversationId": message.conversation_id,
        "senderUserId": message.sender_user_id,
        "clientMessageId": message.client_message_id,
        "sequence": message.message_sequence,
        "body": message.body,
        "createdAt": message.created_at,
    }


class ConversationService:
    def __init__(self, session, realtime):
        self.session, self.realtime = session, realtime
        self.repo = ConversationRepo(session)

    async def get(self, actor, conversation_id, locked=False):
        row = await self.repo.get(actor, conversation_id, locked)
        if row is None:
            raise ApiError(404, "Conversation not found.")
        return row

    async def list(self, actor, page, size):
        rows, total = await self.repo.list(actor, page, size)
        pages = max(1, min(10000, (total + size - 1) // size))
        return {
            "items": [conversation_response(row) for row in rows],
            "page": page,
            "pageSize": size,
            "hasMore": page < pages,
            "totalPages": pages,
        }

    async def messages(self, actor, conversation_id, after, limit):
        await self.get(actor, conversation_id)
        rows = await self.repo.messages(conversation_id, after, limit)
        values = rows[:limit]
        return {
            "items": [message_response(m) for m in values],
            "nextAfter": values[-1].message_sequence if values else after,
            "hasMore": len(rows) > limit,
        }

    async def send(self, actor, conversation_id, body):
        conversation, claim, item = await self.get(actor, conversation_id, locked=True)
        existing = await self.repo.existing(
            conversation_id, actor, body.client_message_id
        )
        if existing is not None:
            if existing.body != body.body:
                raise ApiError(
                    409, "ClientMessageId was already used for different content."
                )
            return message_response(existing)
        if not can_send(claim, item):
            raise ApiError(
                409, "This conversation is read-only after custody changes or handover."
            )
        message = Message(
            conversation_id=conversation_id,
            sender_user_id=actor,
            client_message_id=body.client_message_id,
            body=body.body,
        )
        self.session.add(message)
        await self.session.flush()
        response = message_response(message)
        participants = [claim.claimant_user_id, claim.reviewer_user_id]
        item_id = claim.item_id
        await self.session.commit()
        await self.realtime.publish(
            participants,
            {
                "type": "message",
                "conversationId": conversation_id,
                "itemId": item_id,
                "senderUserId": actor,
                "message": response,
            },
        )
        return response
