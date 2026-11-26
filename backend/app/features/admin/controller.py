from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Query, Request, Response
from backend.app.features.admin.schema import SetPublication
from backend.app.features.admin.service import AdminService
from backend.app.features.reception_points.schema import CreatePoint, AssignStaff
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import require_admin

router = APIRouter(
    prefix="/api/admin", tags=["Admin"], dependencies=[Depends(require_admin)]
)


def service(request, session):
    return AdminService(session, request.app.state.settings, request.app.state.realtime)


@router.get("/overview")
async def overview(request: Request, session=Depends(get_session)):
    return await service(request, session).overview()


@router.get("/users")
async def users(
    request: Request,
    query: str | None = Query(None, max_length=200),
    page: int = Query(1, ge=1, le=10000),
    pageSize: int = Query(20, ge=1, le=100),
    session=Depends(get_session),
):
    return await service(request, session).users(query, page, pageSize)


@router.post("/users/{user_id}/toggle-status")
async def toggle_user(
    user_id: UUID,
    request: Request,
    actor=Depends(require_admin),
    session=Depends(get_session),
):
    return await service(request, session).toggle_user(actor.id, user_id)


@router.get("/items")
async def items(
    request: Request,
    query: str | None = Query(None, max_length=200),
    lifecycle: Literal["active", "returned", "deleted"] | None = None,
    publicationState: Literal["draft", "published", "hidden"] | None = None,
    page: int = Query(1, ge=1, le=10000),
    pageSize: int = Query(20, ge=1, le=100),
    session=Depends(get_session),
):
    return await service(request, session).items(
        query, lifecycle, publicationState, page, pageSize
    )


@router.post("/items/{item_id}/set-publication")
async def publication(
    item_id: UUID, body: SetPublication, request: Request, session=Depends(get_session)
):
    return await service(request, session).publication(item_id, body.publication_state)


@router.post("/items/{item_id}/images/{image_id}/retire")
async def retire_image(
    item_id: UUID,
    image_id: UUID,
    request: Request,
    actor=Depends(require_admin),
    session=Depends(get_session),
):
    return await service(request, session).retire_image(actor.id, item_id, image_id)


@router.get("/points")
async def points(request: Request, session=Depends(get_session)):
    return await service(request, session).list_points()


@router.post("/points", status_code=201)
async def create_point(
    body: CreatePoint, request: Request, session=Depends(get_session)
):
    return await service(request, session).create_point(body)


@router.post("/points/{point_id}/toggle")
@router.patch("/points/{point_id}/toggle")
async def toggle_point(point_id: UUID, request: Request, session=Depends(get_session)):
    return await service(request, session).toggle_point(point_id)


@router.get("/points/{point_id}/staff")
async def staff(point_id: UUID, request: Request, session=Depends(get_session)):
    return await service(request, session).staff(point_id)


@router.post("/points/{point_id}/staff")
async def assign_staff(
    point_id: UUID, body: AssignStaff, request: Request, session=Depends(get_session)
):
    return await service(request, session).assign_staff(point_id, body)


@router.delete("/points/{point_id}/staff/{user_id}", status_code=204)
async def revoke_staff(
    point_id: UUID, user_id: UUID, request: Request, session=Depends(get_session)
):
    await service(request, session).revoke_staff(point_id, user_id)
    return Response(status_code=204)
