from uuid import UUID
from backend.app.features.notifications.repo import NotificationRepo
from backend.app.shared.errors import ApiError


class NotificationService:
    def __init__(self, session):
        self.repo = NotificationRepo(session)

    async def summary(self, actor, cursors):
        if any(
            isinstance(v, bool)
            or not isinstance(v, int)
            or not 0 <= v <= 9223372036854775807
            for v in cursors.values()
        ):
            raise ApiError(400, "Read cursors must be nonnegative bigint values.")
        row = await self.repo.summary(actor, cursors)
        return {
            "pendingRequestsCount": row["pending"],
            "decidedRequestsCount": row["decided"],
            "conversations": [
                {
                    "id": c["id"],
                    "itemId": c["item_id"],
                    "latestSequence": c["latest_sequence"],
                    "latestSenderUserId": c["sender_user_id"] or str(UUID(int=0)),
                    "latestBody": c["body"] or "",
                    "latestCreatedAt": c["created_at"] or "0001-01-01T00:00:00+00:00",
                    "unreadCount": c["unread_count"],
                }
                for c in row["conversations"]
            ],
        }
