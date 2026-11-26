from uuid import UUID
from fastapi import APIRouter, Depends, Query, Request, Response
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import get_actor, require_csrf, request_key
from backend.app.features.intakes.schema import (
    CreateIntakeRequest,
    IntakeDecisionRequest,
)
from backend.app.features.intakes.service import IntakeService

router = APIRouter(tags=["Intakes"])


@router.get("/api/intake-requests")
async def list_intakes(
    pointId: UUID | None = None,
    page: int = Query(1, ge=1, le=10000),
    pageSize: int = Query(20, ge=1, le=100),
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    return await IntakeService(session).list(actor.id, pointId, page, pageSize)


@router.get("/api/intake-requests/{intake_id}")
async def get_intake(
    intake_id: UUID, actor=Depends(get_actor), session=Depends(get_session)
):
    return await IntakeService(session).get(actor.id, intake_id)


@router.post("/api/items/{item_id}/intake-requests", status_code=201)
async def create_intake(
    item_id: UUID,
    body: CreateIntakeRequest,
    response: Response,
    actor=Depends(require_csrf),
    key: UUID = Depends(request_key),
    session=Depends(get_session),
):
    value = await IntakeService(session).create(actor.id, key, item_id, body)
    response.headers["Location"] = f"/api/intake-requests/{value['id']}"
    return value


@router.post("/api/intake-requests/{intake_id}/decision")
async def decide_intake(
    intake_id: UUID,
    body: IntakeDecisionRequest,
    request: Request,
    actor=Depends(require_csrf),
    key: UUID = Depends(request_key),
    session=Depends(get_session),
):
    service = IntakeService(session)
    value = await service.decide(actor.id, key, intake_id, body)
    await request.app.state.realtime.publish(
        await service.notification_users(value["itemId"], actor.id),
        {"type": "custody_changed", "itemId": value["itemId"]},
    )
    return value
