from uuid import UUID
from fastapi import APIRouter, Depends
from backend.app.features.reception_points.service import ReceptionPointService
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import get_actor

router = APIRouter(
    prefix="/api/reception-points",
    tags=["Reception points"],
    dependencies=[Depends(get_actor)],
)


@router.get("")
async def list_points(session=Depends(get_session)):
    return await ReceptionPointService(session).list()


@router.get("/{point_id}")
async def get_point(point_id: UUID, session=Depends(get_session)):
    return await ReceptionPointService(session).get(point_id)
