"""Findie's only application backend: HTTP, WebSocket and safe background work."""

import logging.config
import secrets
import time
from contextlib import asynccontextmanager

from authlib.integrations.starlette_client import OAuth
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.sessions import SessionMiddleware

from config.backend.settings import get_settings
from config.backend.logging import LOGGING
from backend.app.shared import model_registry
from backend.app.shared.database import init_database, close_database
from backend.app.shared.dependencies import COOKIE_NAME, find_session
from backend.app.shared.errors import install_error_handlers, problem
from backend.app.features.conversations.realtime import Realtime
from backend.app.infrastructure.inference.engine import init_ai, close_ai
from backend.app.infrastructure.maintenance.run import (
    start_maintenance,
    stop_maintenance,
)
from backend.app.router import router


def create_app(settings=None):
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app):
        logging.config.dictConfig(LOGGING)
        init_database(app, settings)
        await init_ai(app)
        if settings.maintenance_enabled:
            await start_maintenance(app)
        try:
            yield
        finally:
            await app.state.realtime.close()
            await stop_maintenance(app)
            await close_ai(app)
            await close_database(app)

    app = FastAPI(title="Findie API", version="0.2.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.realtime = Realtime()
    oauth = OAuth()
    oauth.register(
        "google",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret.get_secret_value(),
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )
    app.state.oauth = oauth
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret.get_secret_value(),
        session_cookie="Findie.OAuth",
        https_only=settings.cookie_secure,
        same_site="lax",
        max_age=600,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-TOKEN", "Idempotency-Key"],
    )
    install_error_handlers(app)
    limits = {}

    @app.middleware("http")
    async def protection(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/"):
            now = time.monotonic()
            bucket = (
                "images"
                if "/images" in path or path.startswith("/api/search/images")
                else "business"
            )
            identity = request.client.host if request.client else "unknown"
            key = (identity, bucket)
            count, until = limits.get(key, (0, now + 60))
            if now >= until:
                count, until = 0, now + 60
            if count >= (20 if bucket == "images" else 120):
                return problem(429, "Request rate limit exceeded.")
            if len(limits) > 10000:
                for stale, value in tuple(limits.items()):
                    if value[1] <= now:
                        limits.pop(stale, None)
                if len(limits) > 10000:
                    return problem(503, "Request capacity is exhausted.")
            limits[key] = (count + 1, until)
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                if (
                    request.headers.get("origin")
                    and request.headers["origin"] not in settings.cors_origins
                ):
                    return problem(403, "Origin is not permitted.")
                try:
                    async with request.app.state.session_factory() as session:
                        auth = await find_session(
                            session, request.cookies.get(COOKIE_NAME)
                        )
                except SQLAlchemyError:
                    return problem(503, "Database is unavailable.")
                if auth is None:
                    return problem(401, "Authentication is required.")
                if not secrets.compare_digest(
                    request.headers.get("X-CSRF-TOKEN", ""), auth[0].csrf_token
                ):
                    return problem(400, "Invalid CSRF token.")
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        if settings.environment == "production":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response

    app.include_router(router)

    @app.get("/health")
    @app.get("/health/live")
    async def live():
        return {"status": "ok"}

    async def database_ready():
        try:
            async with app.state.session_factory() as session:
                await session.execute(text("SELECT 1 FROM items LIMIT 0"))
                await session.execute(text("SELECT 1 FROM auth_sessions LIMIT 0"))
            async with app.state.search_session_factory() as session:
                await session.execute(text("SELECT 1 FROM ai_items LIMIT 0"))
            return True
        except SQLAlchemyError:
            return False

    @app.get("/health/ready")
    async def ready():
        from fastapi.responses import JSONResponse

        available = await database_ready()
        return JSONResponse(
            {
                "status": "ready" if available else "not_ready",
                "database": "ready" if available else "unavailable",
            },
            status_code=200 if available else 503,
        )

    @app.get("/api/system/status")
    async def system_status():
        database = await database_ready()
        ai = await app.state.ai.probe()
        return {
            "name": "Findie API",
            "stage": "fastapi",
            "database": "ready" if database else "unavailable",
            "ai": "ready" if ai else "unavailable",
            "features": {
                "business": True,
                "authentication": bool(
                    settings.google_client_id
                    and settings.google_client_secret.get_secret_value()
                ),
                "storage": app.state.storage.configured,
            },
        }

    return app


app = create_app()
