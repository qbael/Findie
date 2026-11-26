from fastapi import APIRouter, Depends, Request
from backend.app.features.users.schema import UpdateUser
from backend.app.features.users.service import UserService
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import get_actor

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.get("/me")
async def me(request: Request, actor=Depends(get_actor), session=Depends(get_session)):
    return await UserService(session, request.app.state.settings).profile(actor)


@router.put("/me")
async def update(
    body: UpdateUser,
    request: Request,
    actor=Depends(get_actor),
    session=Depends(get_session),
):
    return await UserService(session, request.app.state.settings).update(actor, body)
