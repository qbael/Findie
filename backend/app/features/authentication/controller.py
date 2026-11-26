from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response
from authlib.integrations.base_client.errors import OAuthError

from backend.app.features.authentication.service import (
    AuthenticationService,
    local_return_url,
)
from backend.app.features.users.service import UserService
from backend.app.shared.database import get_session
from backend.app.shared.dependencies import COOKIE_NAME, get_actor
from backend.app.shared.errors import ApiError

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.get("/google")
async def google_login(request: Request, returnUrl: str = "/"):
    settings = request.app.state.settings
    if (
        not settings.google_client_id
        or not settings.google_client_secret.get_secret_value()
    ):
        raise ApiError(503, "Google authentication is not configured.")
    request.session["return_url"] = local_return_url(returnUrl)
    return await request.app.state.oauth.google.authorize_redirect(
        request, settings.google_redirect_uri
    )


@router.get("/google/signin")
async def google_signin(request: Request, session=Depends(get_session)):
    try:
        token = await request.app.state.oauth.google.authorize_access_token(request)
    except (OAuthError, ValueError):
        request.session.clear()
        raise ApiError(401, "Google authentication failed.") from None
    user, raw_token = await AuthenticationService(
        session, request.app.state.settings
    ).sign_in(token.get("userinfo"))
    target = local_return_url(request.session.pop("return_url", "/"))
    request.session.clear()
    if target == "/":
        profile = await UserService(session, request.app.state.settings).profile(user)
        target = (
            "/admin" if profile["isAdmin"] else "/hub" if profile["isStaff"] else "/"
        )
    response = RedirectResponse(target, status_code=303)
    response.set_cookie(
        COOKIE_NAME,
        raw_token,
        httponly=True,
        secure=request.app.state.settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.delete_cookie("Findie.GoogleSession", path="/")
    return response


@router.get("/google/callback")
async def google_callback(request: Request, session=Depends(get_session)):
    return await google_signin(request, session)


@router.get("/csrf")
async def csrf(request: Request, actor=Depends(get_actor)):
    return {"token": request.state.auth_session.csrf_token}


@router.post("/logout", status_code=204)
async def logout(
    request: Request, actor=Depends(get_actor), session=Depends(get_session)
):
    auth = request.state.auth_session
    await session.delete(auth)
    await session.commit()
    await request.app.state.realtime.close_session(auth.token_hash)
    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, path="/")
    request.session.clear()
    return response
