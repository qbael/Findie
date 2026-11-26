from datetime import datetime, timedelta, timezone
from uuid import uuid4
import secrets

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.app.features.authentication.model import AuthSession
from backend.app.features.authentication.repo import AuthenticationRepo
from backend.app.features.users.model import ApplicationUser, UserLogin
from backend.app.shared.dependencies import token_hash
from backend.app.shared.errors import ApiError


def local_return_url(value):
    value = value or "/"
    if (
        not value.startswith("/")
        or value.startswith(("//", "/\\"))
        or "\\" in value
        or any(ord(c) < 32 for c in value)
    ):
        raise ApiError(400, "Return URL must be a local path.")
    return value


class AuthenticationService:
    def __init__(self, session, settings):
        self.session, self.settings = session, settings
        self.repo = AuthenticationRepo(session)

    async def sign_in(self, info):
        if (
            not info
            or not info.get("sub")
            or info.get("email_verified") is not True
            or not info.get("email")
        ):
            raise ApiError(401, "Google authentication failed.")
        subject = str(info["sub"])
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": "google:" + subject},
        )
        user = await self.repo.find_google_user(subject)
        if user is None:
            username = "google_" + uuid4().hex
            user = ApplicationUser(
                id=uuid4(),
                user_name=username,
                normalized_user_name=username.upper(),
                email=str(info["email"]),
                normalized_email=str(info["email"]).upper(),
                email_confirmed=True,
                display_name=(
                    str(info.get("name") or "Findie user").strip() or "Findie user"
                )[:120],
                security_stamp=str(uuid4()),
                concurrency_stamp=str(uuid4()),
            )
            self.session.add(user)
            try:
                await self.session.flush()
            except IntegrityError:
                await self.session.rollback()
                raise ApiError(401, "Google authentication failed.") from None
            self.session.add(
                UserLogin(
                    login_provider="Google",
                    provider_key=subject,
                    provider_display_name="Google",
                    user_id=user.id,
                )
            )
        if user.disabled_at is not None:
            raise ApiError(401, "Google authentication failed.")
        token = secrets.token_urlsafe(48)
        now = datetime.now(timezone.utc)
        self.session.add(
            AuthSession(
                token_hash=token_hash(token),
                user_id=user.id,
                csrf_token=secrets.token_urlsafe(32),
                security_stamp=user.security_stamp,
                created_at=now,
                expires_at=now + timedelta(hours=self.settings.session_hours),
            )
        )
        try:
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise ApiError(401, "Google authentication failed.") from None
        return user, token
