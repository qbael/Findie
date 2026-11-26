import hashlib
import secrets
from datetime import datetime, timezone

from fastapi import Depends, Request

from backend.app.features.authentication.model import AuthSession
from backend.app.features.users.model import ApplicationUser
from backend.app.shared.database import get_session
from backend.app.shared.errors import ApiError

COOKIE_NAME = "Findie.Session"


def token_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


async def find_session(session, raw_token):
    if not raw_token or len(raw_token) > 256:
        return None
    record = await session.get(AuthSession, token_hash(raw_token))
    if record is None or record.expires_at <= datetime.now(timezone.utc):
        return None
    user = await session.get(ApplicationUser, record.user_id)
    if (
        user is None
        or user.disabled_at is not None
        or user.security_stamp != record.security_stamp
    ):
        return None
    return record, user


async def get_actor(request: Request, session=Depends(get_session)):
    value = await find_session(session, request.cookies.get(COOKIE_NAME))
    if value is None:
        raise ApiError(401, "Authentication is required.")
    request.state.auth_session, user = value
    return user


async def require_admin(request: Request, actor=Depends(get_actor)):
    if not request.app.state.settings.is_admin(actor.email):
        raise ApiError(403, "Administrator access is required.")
    return actor


async def require_csrf(request: Request, actor=Depends(get_actor)):
    if not secrets.compare_digest(
        request.headers.get("X-CSRF-TOKEN", ""), request.state.auth_session.csrf_token
    ):
        raise ApiError(400, "Invalid CSRF token.")
    return actor


def request_key(request: Request):
    from uuid import UUID

    try:
        key = UUID(request.headers.get("Idempotency-Key", ""))
        if not key.int:
            raise ValueError
        return key
    except (ValueError, AttributeError):
        raise ApiError(400, "A nonempty UUID Idempotency-Key is required.") from None
