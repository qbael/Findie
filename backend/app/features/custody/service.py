from uuid import uuid4
from backend.app.features.claims.repo import ClaimRepo
from backend.app.features.custody.model import CustodyEvent
from backend.app.features.custody.repo import CustodyRepo
from backend.app.features.users.model import ApplicationUser
from backend.app.shared.errors import ApiError
from backend.app.shared.pagination import page_response
from backend.app.shared.recovery import (
    RecoveryWorkflow,
    require_active,
    require_version,
    required_text,
)


def response(event):
    return {
        "id": event.id,
        "itemId": event.item_id,
        "eventKind": event.event_kind,
        "custodyVersion": event.custody_version,
        "occurredAt": event.occurred_at,
    }


class CustodyService:
    def __init__(self, session):
        self.session = session
        self.repo = CustodyRepo(session)
        self.workflow = RecoveryWorkflow(session)

    async def return_item(self, actor, key, item_id, request):
        async def write():
            item = await self.workflow.item(item_id, True)
            if item.custody_kind == "point":
                if not await self.workflow.point_permission(
                    actor, item.holder_point_id, False
                ):
                    raise ApiError(
                        403, "Returning permission at this point is required."
                    )
                if request.claim_id is not None:
                    raise ApiError(400, "Point handovers do not use claims.")
                required_text(
                    request.verification_note, 2000, "Direct verification note"
                )
            else:
                await self.workflow.require_manager(item, actor)
            require_active(item)
            require_version(item, request.row_version)
            if not request.confirmed_physical_handover:
                raise ApiError(400, "Confirm the verified physical handover.")
            recipient = request.recipient_user_id
            if item.custody_kind == "person":
                claim = (
                    await ClaimRepo(self.session).get(request.claim_id)
                    if request.claim_id
                    else None
                )
                if (
                    claim is None
                    or claim.item_id != item_id
                    or claim.status != "approved"
                    or claim.reviewer_user_id != actor
                    or claim.source_custody_version != item.custody_version
                ):
                    raise ApiError(
                        409, "A current approved claim for this item is required."
                    )
                if recipient is not None and recipient != claim.claimant_user_id:
                    raise ApiError(400, "Recipient must match the claim.")
                recipient = claim.claimant_user_id
            elif request.claim_id is not None:
                raise ApiError(400, "This custody kind does not use claims.")
            if recipient is not None:
                user = await self.session.get(ApplicationUser, recipient)
                if user is None or user.disabled_at is not None:
                    raise ApiError(400, "Recipient is unavailable.")
            before = await self.workflow.custody_snapshot(item)
            item.lifecycle = "returned"
            self.workflow.changed(item, custody=True)
            event = self.workflow.event(
                item,
                actor,
                "returned",
                before,
                claim=request.claim_id,
                recipient=recipient,
                note=request.verification_note,
                id=uuid4(),
            )
            return event.id

        event_id = await self.workflow.write(
            actor, key, f"item.return:{item_id}", request, "custody_event", 201, write
        )
        item = await self.workflow.item(item_id)
        if item.custody_kind == "point":
            if not await self.workflow.point_permission(
                actor, item.holder_point_id, False
            ):
                raise ApiError(403, "Returning permission was revoked.")
        else:
            await self.workflow.require_manager(item, actor)
        return response(await self.session.get(CustodyEvent, event_id))

    async def events(self, actor, item_id, page, size):
        item = await self.workflow.item(item_id)
        if (
            item.posted_by != actor
            and not await self.workflow.can_manage(item, actor)
            and not await self.workflow.point_permission(
                actor, item.holder_point_id, False
            )
        ):
            raise ApiError(
                403, "Custody history is private to the custodian and author."
            )
        values, total = await self.repo.list(item_id, page, size)
        return page_response([response(v) for v in values], page, size, total)

    async def notification_users(self, item_id, actor):
        from sqlalchemy import select
        from backend.app.features.claims.model import Claim

        claims = list(
            (
                await self.session.scalars(
                    select(Claim).where(
                        Claim.item_id == item_id, Claim.status == "approved"
                    )
                )
            ).all()
        )
        return list(
            {actor}
            | {c.claimant_user_id for c in claims}
            | {c.reviewer_user_id for c in claims}
        )
