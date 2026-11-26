import json
from sqlalchemy import text


class NotificationRepo:
    def __init__(self, session):
        self.session = session

    async def summary(self, actor, read_after):
        # One SQL snapshot keeps the counts and latest sequence consistent during WS catchup.
        result = await self.session.execute(
            text("""
            WITH chats AS (
                SELECT c.claim_id, cl.item_id FROM conversations c JOIN claims cl ON cl.id=c.claim_id
                WHERE cl.status='approved' AND (cl.claimant_user_id=:actor OR cl.reviewer_user_id=:actor)
            ), summaries AS (
                SELECT c.claim_id AS id,c.item_id,
                  COALESCE(latest.message_sequence,0) AS latest_sequence,
                  latest.sender_user_id,latest.body,latest.created_at,
                  (SELECT count(*) FROM messages m WHERE m.conversation_id=c.claim_id
                   AND m.sender_user_id<>:actor AND m.message_sequence>COALESCE((CAST(:cursors AS jsonb)->>c.claim_id::text)::bigint,0)) AS unread_count
                FROM chats c LEFT JOIN LATERAL (SELECT * FROM messages m WHERE m.conversation_id=c.claim_id ORDER BY m.message_sequence DESC LIMIT 1) latest ON true
            )
            SELECT
              (SELECT count(*) FROM claims cl JOIN items i ON i.id=cl.item_id WHERE cl.reviewer_user_id=:actor AND cl.status='pending' AND i.holder_user_id=:actor AND i.custody_version=cl.source_custody_version AND i.lifecycle='active') AS pending,
              (SELECT count(*) FROM claims cl WHERE cl.claimant_user_id=:actor AND cl.status IN ('approved','rejected')) AS decided,
              COALESCE((SELECT jsonb_agg(to_jsonb(s)) FROM summaries s),'[]'::jsonb) AS conversations
        """),
            {
                "actor": actor,
                "cursors": json.dumps({str(k): v for k, v in read_after.items()}),
            },
        )
        return result.mappings().one()
