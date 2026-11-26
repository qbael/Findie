from uuid import UUID
from fastapi import APIRouter, Depends, Request, Response
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import get_actor
from backend.app.shared.dependencies import request_key as key
from backend.app.features.search.schema import parse_filter as filters
from backend.app.features.search.upload import read_body, multipart, MAX_BATCH
from backend.app.features.saved_searches.service import SavedSearchService

router = APIRouter(prefix="/api/saved-searches", tags=["Saved searches"])


@router.get("")
async def listing(
    request: Request, actor=Depends(get_actor), session=Depends(get_session)
):
    return await SavedSearchService(session, request.app.state.ai).list(actor.id)


@router.post("")
async def create(request: Request, actor=Depends(get_actor)):
    identifier = key(request)
    filter = filters(request)
    body = await read_body(request, MAX_BATCH)
    try:
        text, images = multipart(body, request.headers.get("content-type"))
    except Exception:
        body.clear()
        raise

    async def operation():
        try:
            async with request.app.state.session_factory() as session:
                return await SavedSearchService(session, request.app.state.ai).create(
                    actor.id, identifier, filter, text, images
                )
        finally:
            images.clear()
            body.clear()

    try:
        return request.app.state.jobs.start(actor.id, operation)
    except Exception:
        images.clear()
        body.clear()
        raise


@router.delete("/{identifier}", status_code=204)
async def delete(
    identifier: UUID,
    request: Request,
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    await SavedSearchService(session, request.app.state.ai).delete(actor.id, identifier)
    return Response(status_code=204)


@router.put("/{identifier}/matches/{item_id}/read", status_code=204)
async def read(
    identifier: UUID,
    item_id: UUID,
    request: Request,
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    await SavedSearchService(session, request.app.state.ai).read(
        actor.id, identifier, item_id
    )
    return Response(status_code=204)
