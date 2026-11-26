from uuid import uuid4
from backend.app.features.users.repo import UserRepo


class UserService:
    def __init__(self, session, settings):
        self.session, self.settings = session, settings
        self.repo = UserRepo(session)

    async def profile(self, user):
        points = await self.repo.managed_points(user.id)
        return {
            "id": user.id,
            "email": user.email,
            "displayName": user.display_name,
            "createdAt": user.created_at,
            "isAdmin": self.settings.is_admin(user.email),
            "isStaff": bool(points),
            "managedPoints": points,
        }

    async def update(self, user, request):
        user.display_name = request.display_name
        user.concurrency_stamp = str(uuid4())
        await self.session.commit()
        return await self.profile(user)
