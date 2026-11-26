from uuid import uuid4
from backend.app.features.claims.model import Claim, ClaimAnswer
from backend.app.features.claims.repo import ClaimRepo
from backend.app.features.items.repo import ItemRepo
from backend.app.features.items.model import Item
from backend.app.features.conversations.model import Conversation
from backend.app.shared.errors import ApiError
from backend.app.shared.pagination import page_response
from backend.app.shared.recovery import (
    RecoveryWorkflow,
    public,
    require_active,
    optional,
    utcnow,
)


class ClaimService:
    def __init__(self, session):
        self.session = session
        self.repo = ClaimRepo(session)
        self.workflow = RecoveryWorkflow(session)

    async def response(self, claim):
        item = await self.session.get(Item, claim.item_id)
        conversation = await self.session.get(Conversation, claim.id)
        return {
            "id": claim.id,
            "itemId": claim.item_id,
            "claimantUserId": claim.claimant_user_id,
            "reviewerUserId": claim.reviewer_user_id,
            "status": claim.status,
            "stale": item.custody_version != claim.source_custody_version
            or item.lifecycle != "active",
            "createdAt": claim.created_at,
            "decidedAt": claim.decided_at,
            "decisionNote": claim.decision_note,
            "conversationId": conversation.claim_id if conversation else None,
            "answers": [
                {
                    "slot": a.slot,
                    "questionText": a.question_text_snapshot,
                    "answerText": a.answer_text,
                }
                for a in await self.repo.answers(claim.id)
            ],
        }

    async def get(self, actor, claim_id):
        claim = await self.repo.get(claim_id)
        if claim is None:
            raise ApiError(404, "Claim not found.")
        item = await self.session.get(Item, claim.item_id)
        if claim.claimant_user_id != actor and not (
            claim.reviewer_user_id == actor
            and item.holder_user_id == actor
            and item.custody_version == claim.source_custody_version
        ):
            raise ApiError(404, "Claim not found.")
        return await self.response(claim)

    async def list(self, actor, item_id, page, size):
        values, total = await self.repo.list(actor, item_id, page, size)
        return page_response(
            [await self.response(v) for v in values], page, size, total
        )

    async def create(self, actor, key, item_id, request):
        async def write():
            item = await self.workflow.item(item_id, True)
            if not public(item):
                raise ApiError(404, "Item is not available.")
            if item.custody_kind != "person":
                raise ApiError(409, "Claims apply only to items held by a person.")
            if actor in (item.posted_by, item.holder_user_id):
                raise ApiError(400, "The author or holder cannot claim their own item.")
            if item.content_version != request.content_version:
                raise ApiError(
                    409,
                    "The questions changed; reload them before submitting your answers.",
                )
            if await self.repo.existing(actor, item):
                raise ApiError(409, "An active claim already exists.")
            questions = await ItemRepo(self.session).questions(item_id)
            answers = request.answers or []
            slots = {a.slot for a in answers}
            if (
                len(answers) > 3
                or len(slots) != len(answers)
                or not slots <= {q.slot for q in questions}
            ):
                raise ApiError(
                    400, "Answers must use distinct slots from the current questions."
                )
            claim = Claim(
                id=uuid4(),
                item_id=item_id,
                claimant_user_id=actor,
                reviewer_user_id=item.holder_user_id,
                source_custody_version=item.custody_version,
                status="pending",
            )
            self.session.add(claim)
            await self.session.flush()
            by_slot = {a.slot: optional(a.answer_text) for a in answers}
            self.session.add_all(
                [
                    ClaimAnswer(
                        claim_id=claim.id,
                        slot=q.slot,
                        question_text_snapshot=q.question_text,
                        answer_text=by_slot.get(q.slot),
                    )
                    for q in questions
                ]
            )
            return claim.id

        claim_id = await self.workflow.write(
            actor, key, f"claim.create:{item_id}", request, "claim", 201, write
        )
        return await self.get(actor, claim_id)

    async def decide(self, actor, key, claim_id, request):
        async def write():
            initial = await self.repo.get(claim_id)
            if initial is None:
                raise ApiError(404, "Claim not found.")
            item = await self.workflow.item(initial.item_id, True)
            claim = await self.repo.get(claim_id, True)
            if claim.reviewer_user_id != actor or item.holder_user_id != actor:
                raise ApiError(403, "Only the current claim reviewer may decide.")
            require_active(item)
            if (
                claim.source_custody_version != item.custody_version
                or claim.status != "pending"
            ):
                raise ApiError(409, "This claim is stale or has already been decided.")
            claim.status = request.decision
            claim.decided_by = actor
            claim.decided_at = utcnow()
            claim.decision_note = optional(request.note)
            await self.session.flush()
            if request.decision == "approved":
                self.session.add(
                    Conversation(claim_id=claim_id, approval_status="approved")
                )
            return claim_id

        await self.workflow.write(
            actor, key, f"claim.decide:{claim_id}", request, "claim", 200, write
        )
        return await self.get(actor, claim_id)
