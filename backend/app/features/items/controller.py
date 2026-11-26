from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, Query, Response
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import get_actor, require_csrf, request_key
from backend.app.features.items.schema import (
    CreateItemRequest,
    UpdateItemRequest,
    DeleteItemRequest,
    PublicationRequest,
    ItemFilter,
)
from backend.app.features.items.service import ItemService

router = APIRouter(prefix="/api/items", tags=["Items"])


@router.get("")
async def list_items(
    filters: Annotated[ItemFilter, Query()],
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    return await ItemService(session).list(actor.id, filters)


@router.get("/{item_id}")
async def get_item(
    item_id: UUID, actor=Depends(get_actor), session=Depends(get_session)
):
    return await ItemService(session).get(actor.id, item_id)


@router.post("", status_code=201)
async def create_item(
    body: CreateItemRequest,
    response: Response,
    actor=Depends(require_csrf),
    key: UUID = Depends(request_key),
    session=Depends(get_session),
):
    value = await ItemService(session).create(actor.id, key, body)
    response.headers["Location"] = f"/api/items/{value['id']}"
    return value


@router.put("/{item_id}")
async def update_item(
    item_id: UUID,
    body: UpdateItemRequest,
    actor=Depends(require_csrf),
    key: UUID = Depends(request_key),
    session=Depends(get_session),
):
    return await ItemService(session).update(actor.id, key, item_id, body)


@router.delete("/{item_id}", status_code=204)
async def delete_item(
    item_id: UUID,
    body: DeleteItemRequest,
    actor=Depends(require_csrf),
    key: UUID = Depends(request_key),
    session=Depends(get_session),
):
    await ItemService(session).delete(actor.id, key, item_id, body)
    return Response(status_code=204)


@router.put("/{item_id}/publication")
async def publish_item(
    item_id: UUID,
    body: PublicationRequest,
    actor=Depends(require_csrf),
    key: UUID = Depends(request_key),
    session=Depends(get_session),
):
    return await ItemService(session).publish(actor.id, key, item_id, body)


@router.get("/{item_id}/verification-questions")
async def questions(
    item_id: UUID, actor=Depends(get_actor), session=Depends(get_session)
):
    return await ItemService(session).questions(actor.id, item_id)
