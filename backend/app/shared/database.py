"""Database metadata and request-scoped async sessions."""

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class BusinessBase(DeclarativeBase):
    pass


class SearchBase(DeclarativeBase):
    pass


def init_database(app, settings):
    app.state.business_engine = create_async_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        hide_parameters=True,
    )
    app.state.search_engine = create_async_engine(
        settings.search_database_url.get_secret_value(),
        pool_pre_ping=True,
        hide_parameters=True,
    )
    app.state.session_factory = async_sessionmaker(
        app.state.business_engine, expire_on_commit=False
    )
    app.state.search_session_factory = async_sessionmaker(
        app.state.search_engine, expire_on_commit=False
    )


async def close_database(app):
    await app.state.business_engine.dispose()
    await app.state.search_engine.dispose()


async def get_session(request: Request):
    async with request.app.state.session_factory() as session:
        try:
            yield session
        except BaseException:
            await session.rollback()
            raise
