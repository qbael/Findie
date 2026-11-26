from uuid import uuid4
from backend.app.features.intakes.model import IntakeRequest
from backend.app.features.intakes.repo import IntakeRepo
from backend.app.features.reception_points.model import ReceptionPoint
from backend.app.shared.errors import ApiError
from backend.app.shared.pagination import page_response
from backend.app.shared.recovery import (
    RecoveryWorkflow,
    require_active,
    require_version,
    optional,
    utcnow,
)


class IntakeService:
    def __init__(self, session):
        self.session = session
        self.repo = IntakeRepo(session)
        self.workflow = RecoveryWorkflow(session)

    async def response(self, intake):
        # Historical intake records remain visible after an item is soft-deleted.
        from backend.app.features.items.model import Item

        item = await self.session.get(Item, intake.item_id)
        return {
            "id": intake.id,
            "itemId": intake.item_id,
            "requestedBy": intake.requested_by,
            "targetPointId": intake.target_point_id,
            "status": intake.status,
            "stale": intake.status == "pending"
            and (
                item.custody_version != intake.source_custody_version
                or item.lifecycle != "active"
            ),
            "createdAt": intake.created_at,
            "decidedAt": intake.decided_at,
            "decisionNote": intake.decision_note,
            "itemRowVersion": item.row_version,
        }

    async def get(self, actor, intake_id):
        intake = await self.repo.get(intake_id)
        if (
            intake is None
            or intake.requested_by != actor
            and not await self.workflow.point_permission(
                actor, intake.target_point_id, True
            )
        ):
            raise ApiError(404, "Intake not found.")
        return await self.response(intake)

    async def list(self, actor, point_id, page, size):
        values, total = await self.repo.list(actor, point_id, page, size)
        return page_response(
            [await self.response(v) for v in values], page, size, total
        )

    async def create(self, actor, key, item_id, request):
        async def write():
            item = await self.workflow.item(item_id, True)
            await self.workflow.require_manager(item, actor)
            require_active(item)
            require_version(item, request.row_version)
            if item.holder_point_id == request.target_point_id:
                raise ApiError(409, "This point already holds the item.")
            point = await self.session.get(ReceptionPoint, request.target_point_id)
            if point is None or not point.active:
                raise ApiError(400, "Reception point is unavailable.")
            if await self.repo.existing(item, point.id):
                raise ApiError(409, "A pending intake already exists.")
            intake = IntakeRequest(
                id=uuid4(),
                item_id=item_id,
                requested_by=actor,
                target_point_id=point.id,
                source_custody_version=item.custody_version,
                status="pending",
            )
            self.session.add(intake)
            return intake.id

        intake_id = await self.workflow.write(
            actor, key, f"intake.create:{item_id}", request, "intake", 201, write
        )
        return await self.get(actor, intake_id)

    async def decide(self, actor, key, intake_id, request):
        async def write():
            initial = await self.repo.get(intake_id)
            if initial is None:
                raise ApiError(404, "Intake not found.")
            item = await self.workflow.item(initial.item_id, True)
            intake = await self.repo.get(intake_id, True)
            if not await self.workflow.point_permission(
                actor, intake.target_point_id, True
            ):
                raise ApiError(
                    403, "Receiving permission at the target point is required."
                )
            require_active(item)
            require_version(item, request.row_version)
            if (
                intake.status != "pending"
                or intake.source_custody_version != item.custody_version
            ):
                raise ApiError(409, "This intake is stale or has already been decided.")
            if (
                request.decision == "received"
                and not request.confirmed_physical_receipt
            ):
                raise ApiError(400, "Confirm physical receipt before changing custody.")
            intake.status = request.decision
            intake.decided_by = actor
            intake.decided_at = utcnow()
            intake.decision_note = optional(request.note)
            if request.decision == "received":
                before = await self.workflow.custody_snapshot(item)
                item.custody_kind = "point"
                item.holder_user_id = None
                item.holder_point_id = intake.target_point_id
                item.external_name = None
                item.external_public_address = None
                item.external_instructions = None
                self.workflow.changed(item, custody=True)
                self.workflow.event(item, actor, "received", before, intake=intake_id)
            return intake_id

        await self.workflow.write(
            actor, key, f"intake.decide:{intake_id}", request, "intake", 200, write
        )
        return await self.get(actor, intake_id)

    async def notification_users(self, item_id, actor):
        from sqlalchemy import select
        from backend.app.features.items.model import Item
        from backend.app.features.claims.model import Claim

        item = await self.session.get(Item, item_id)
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
            {actor, item.posted_by}
            | {c.claimant_user_id for c in claims}
            | {c.reviewer_user_id for c in claims}
        )
