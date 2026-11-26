from datetime import datetime, timezone
from backend.app.features.reception_points.repo import ReceptionPointRepo
from backend.app.shared.errors import ApiError


def point_response(point):
    return {
        "id": point.id,
        "name": point.name,
        "publicAddress": point.public_address,
        "directions": point.directions,
    }


def staff_response(staff, user):
    return {
        "pointId": staff.point_id,
        "userId": user.id,
        "email": user.email,
        "displayName": user.display_name,
        "canReceive": staff.can_receive,
        "canReturn": staff.can_return,
        "assignedAt": staff.assigned_at,
        "revokedAt": staff.revoked_at,
    }


class ReceptionPointService:
    def __init__(self, session):
        self.session, self.repo = session, ReceptionPointRepo(session)

    async def list(self):
        return [point_response(p) for p in await self.repo.list(active=True)]

    async def get(self, point_id):
        point = await self.repo.get(point_id, active=True)
        if point is None:
            raise ApiError(404, "Reception point not found.")
        return point_response(point)
