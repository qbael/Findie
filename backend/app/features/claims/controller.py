from uuid import UUID
from fastapi import APIRouter, Depends, Query, Request, Response
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import get_actor, require_csrf, request_key
from backend.app.features.claims.schema import CreateClaimRequest, DecisionRequest
from backend.app.features.claims.service import ClaimService

router = APIRouter(tags=["Claims"])


@router.get("/api/claims")
async def list_claims(
    itemId: UUID | None = None,
    page: int = Query(1, ge=1, le=10000),
    pageSize: int = Query(20, ge=1, le=100),
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    return await ClaimService(session).list(actor.id, itemId, page, pageSize)


@router.get("/api/claims/{claim_id}")
async def get_claim(
    claim_id: UUID, actor=Depends(get_actor), session=Depends(get_session)
):
    return await ClaimService(session).get(actor.id, claim_id)


@router.post("/api/items/{item_id}/claims", status_code=201)
async def create_claim(
    item_id: UUID,
    body: CreateClaimRequest,
    response: Response,
    request: Request,
    actor=Depends(require_csrf),
    key: UUID = Depends(request_key),
    session=Depends(get_session),
):
    value = await ClaimService(session).create(actor.id, key, item_id, body)
    response.headers["Location"] = f"/api/claims/{value['id']}"
    await request.app.state.realtime.publish(
        [value["reviewerUserId"]],
        {
            "type": "claim_created",
            "claimId": value["id"],
            "itemId": item_id,
            "claimantUserId": actor.id,
        },
    )
    return value


@router.post("/api/claims/{claim_id}/decision")
async def decide_claim(
    claim_id: UUID,
    body: DecisionRequest,
    request: Request,
    actor=Depends(require_csrf),
    key: UUID = Depends(request_key),
    session=Depends(get_session),
):
    value = await ClaimService(session).decide(actor.id, key, claim_id, body)
    await request.app.state.realtime.publish(
        [value["claimantUserId"], value["reviewerUserId"]],
        {
            "type": "claim_decided",
            "claimId": claim_id,
            "itemId": value["itemId"],
            "decision": value["status"],
            "conversationId": value["conversationId"],
        },
    )
    return value
