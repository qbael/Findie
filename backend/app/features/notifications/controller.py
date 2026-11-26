from fastapi import APIRouter, Depends
from backend.app.features.notifications.schema import ReadCursors
from backend.app.features.notifications.service import NotificationService
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import get_actor

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("/summary")
async def summary(actor=Depends(get_actor), session=Depends(get_session)):
    return await NotificationService(session).summary(actor.id, {})


@router.post("/summary")
async def summary_with_cursors(
    body: ReadCursors, actor=Depends(get_actor), session=Depends(get_session)
):
    return await NotificationService(session).summary(actor.id, body.read_after)
