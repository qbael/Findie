from uuid import UUID
from fastapi import APIRouter, Depends, Request, Query
from fastapi.responses import Response
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import get_actor, request_key as key
from backend.app.shared.errors import ApiError
from backend.app.features.images.schema import ReviewImageRequest, RetireImageRequest
from backend.app.features.images.service import ImageService
from backend.app.features.search.upload import read_body

router = APIRouter(prefix="/api/items/{item_id}/images", tags=["Images"])


def service(request, session):
    return ImageService(session, request.app.state.ai, request.app.state.storage)


@router.get("")
async def listing(
    item_id: UUID,
    request: Request,
    session=Depends(get_session),
    actor=Depends(get_actor),
):
    return await service(request, session).list(actor.id, item_id)


@router.post("")
async def upload(
    item_id: UUID,
    request: Request,
    position: int = Query(1, ge=1, le=5),
    actor=Depends(get_actor),
):
    identifier = key(request)
    body = await read_body(request)
    mime = request.headers.get("content-type", "")

    async def operation():
        try:
            async with request.app.state.session_factory() as session:
                return await service(request, session).upload(
                    actor.id, identifier, item_id, position, mime, body
                )
        finally:
            body.clear()

    try:
        return request.app.state.jobs.start(actor.id, operation)
    except Exception:
        body.clear()
        raise


@router.post("/{image_id}/review")
async def review(
    item_id: UUID,
    image_id: UUID,
    body: ReviewImageRequest,
    request: Request,
    session=Depends(get_session),
    actor=Depends(get_actor),
):
    return await service(request, session).review(
        actor.id, key(request), item_id, image_id, body
    )


@router.post("/{image_id}/retire")
async def retire(
    item_id: UUID,
    image_id: UUID,
    body: RetireImageRequest,
    request: Request,
    session=Depends(get_session),
    actor=Depends(get_actor),
):
    return await service(request, session).review(
        actor.id, key(request), item_id, image_id, body, retire=True
    )


@router.get("/{image_id}/content")
async def content(
    item_id: UUID,
    image_id: UUID,
    request: Request,
    session=Depends(get_session),
    actor=Depends(get_actor),
):
    body, mime = await service(request, session).content(actor.id, item_id, image_id)
    return Response(
        body,
        media_type=mime,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
