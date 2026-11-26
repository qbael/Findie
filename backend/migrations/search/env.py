from alembic import context
from sqlalchemy import create_engine

from config.backend.settings import get_settings
from backend.app.features.search.model import Vector
from backend.app.shared.database import SearchBase

settings = get_settings()
url = (
    context.config.attributes.get("migration_url")
    or settings.search_migration_database_url.get_secret_value()
    or settings.search_database_url.get_secret_value()
)


def execute(connection=None):
    options = (
        {"connection": connection}
        if connection is not None
        else {"url": url, "literal_binds": True}
    )
    context.configure(**options, target_metadata=SearchBase.metadata)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    execute()
else:
    engine = create_engine(url)
    engine.dialect.ischema_names = dict(engine.dialect.ischema_names, vector=Vector)
    try:
        with engine.connect() as connection:
            execute(connection)
    finally:
        engine.dispose()
