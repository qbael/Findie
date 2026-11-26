from uuid import UUID
from fastapi import APIRouter, Depends, Query, Request
from backend.app.features.conversations.schema import SendMessage
from backend.app.features.conversations.service import (
    ConversationService,
    conversation_response,
)
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import get_actor

router = APIRouter(prefix="/api/conversations", tags=["Conversations"])


@router.get("")
async def list_conversations(
    request: Request,
    page: int = Query(1, ge=1, le=10000),
    pageSize: int = Query(20, ge=1, le=100),
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    return await ConversationService(session, request.app.state.realtime).list(
        actor.id, page, pageSize
    )


@router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: UUID,
    request: Request,
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    return conversation_response(
        await ConversationService(session, request.app.state.realtime).get(
            actor.id, conversation_id
        )
    )


@router.get("/{conversation_id}/messages")
async def messages(
    conversation_id: UUID,
    request: Request,
    after: int = Query(0, ge=0, le=9223372036854775807),
    limit: int = Query(50, ge=1, le=100),
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    return await ConversationService(session, request.app.state.realtime).messages(
        actor.id, conversation_id, after, limit
    )


@router.post("/{conversation_id}/messages")
async def send(
    conversation_id: UUID,
    body: SendMessage,
    request: Request,
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    return await ConversationService(session, request.app.state.realtime).send(
        actor.id, conversation_id, body
    )
