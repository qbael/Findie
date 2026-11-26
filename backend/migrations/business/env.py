import asyncio
from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine
from config.backend.settings import get_settings
from backend.app.shared import model_registry
from backend.app.shared.database import BusinessBase

settings = get_settings()
url = (
    context.config.attributes.get("migration_url")
    or settings.migration_database_url.get_secret_value()
    or settings.database_url.get_secret_value()
)


def execute(connection):
    context.configure(
        connection=connection,
        target_metadata=BusinessBase.metadata,
        include_object=lambda obj, name, type_, reflected, compare_to: (
            name not in {"__EFMigrationsHistory"}
        ),
    )
    with context.begin_transaction():
        context.run_migrations()


async def online():
    engine = create_async_engine(url)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(execute)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    context.configure(
        url=url, target_metadata=BusinessBase.metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(online())
