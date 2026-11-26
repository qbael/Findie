from uuid import UUID
from fastapi import APIRouter, Depends, Query, Request, Response
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import get_actor, require_csrf, request_key
from backend.app.features.custody.schema import ReturnItemRequest
from backend.app.features.custody.service import CustodyService

router = APIRouter(tags=["Custody"])


@router.post("/api/items/{item_id}/return", status_code=201)
async def return_item(
    item_id: UUID,
    body: ReturnItemRequest,
    response: Response,
    request: Request,
    actor=Depends(require_csrf),
    key: UUID = Depends(request_key),
    session=Depends(get_session),
):
    service = CustodyService(session)
    value = await service.return_item(actor.id, key, item_id, body)
    response.headers["Location"] = f"/api/items/{item_id}/custody-events"
    await request.app.state.realtime.publish(
        await service.notification_users(item_id, actor.id),
        {"type": "item_returned", "itemId": item_id, "claimId": body.claim_id},
    )
    return value


@router.get("/api/items/{item_id}/custody-events")
async def events(
    item_id: UUID,
    page: int = Query(1, ge=1, le=10000),
    pageSize: int = Query(20, ge=1, le=100),
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    return await CustodyService(session).events(actor.id, item_id, page, pageSize)
