from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError
from backend.app.shared.dependencies import get_actor
from backend.app.shared.errors import ApiError
from backend.app.features.search.schema import SearchRequest, parse_filter
from backend.app.features.search.service import SearchService
from backend.app.features.search.upload import read_body, multipart, MAX_BATCH
from backend.app.features.images.privacy import MIME_FORMATS

router = APIRouter(prefix="/api/search", tags=["Search"])


def start(request, actor, filter, text, images, body=None):
    async def operation():
        try:
            async with request.app.state.session_factory() as session:
                return await SearchService(
                    session, request.app.state.ai, request.app.state.storage
                ).search(actor.id, filter, text, images)
        finally:
            images.clear()
            if body is not None:
                body.clear()

    try:
        return request.app.state.jobs.start(actor.id, operation)
    except Exception:
        images.clear()
        if body is not None:
            body.clear()
        raise


@router.post("")
async def text(body: SearchRequest, request: Request, actor=Depends(get_actor)):
    return start(request, actor, body, body.text, [])


@router.post("/image")
async def image(request: Request, actor=Depends(get_actor)):
    filter = parse_filter(request)
    mime = request.headers.get("content-type", "")
    if mime not in MIME_FORMATS:
        raise ApiError(415, "Use a JPEG, PNG or WebP binary body.")
    body = await read_body(request)
    return start(request, actor, filter, None, [(body, mime)], body)


@router.post("/images")
async def images(request: Request, actor=Depends(get_actor)):
    filter = parse_filter(request)
    body = await read_body(request, MAX_BATCH)
    try:
        text, values = multipart(
            body, request.headers.get("content-type"), require_images=True
        )
    except Exception:
        body.clear()
        raise
    return start(request, actor, filter, text, values, body)
