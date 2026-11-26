from sqlalchemy import select
from backend.app.features.users.model import ApplicationUser, UserLogin


class AuthenticationRepo:
    def __init__(self, session):
        self.session = session

    async def find_google_user(self, subject):
        return await self.session.scalar(
            select(ApplicationUser)
            .join(UserLogin, UserLogin.user_id == ApplicationUser.id)
            .where(
                UserLogin.login_provider == "Google", UserLogin.provider_key == subject
            )
        )
