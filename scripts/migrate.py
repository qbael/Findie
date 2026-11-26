"""Apply both Alembic histories with migration credentials."""

from pathlib import Path

import psycopg
from psycopg import sql
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import SQLAlchemyError

from config.backend.settings import get_settings
from scripts.provision_database import connection_params

ROOT = Path(__file__).resolve().parents[1]


def configuration(name, dsn):
    config = Config(str(ROOT / "config" / "backend" / f"alembic-{name}.ini"))
    config.attributes["migration_url"] = dsn
    return config


def grant_runtime(dsn, role):
    with psycopg.connect(**connection_params(dsn)) as conn:
        ident = sql.Identifier(role)
        conn.execute(
            sql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}"
            ).format(ident)
        )
        conn.execute(
            sql.SQL(
                "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}"
            ).format(ident)
        )
        for name in ("alembic_version", "__EFMigrationsHistory"):
            if conn.execute(
                "SELECT to_regclass(%s)", ('public."' + name + '"',)
            ).fetchone()[0]:
                conn.execute(
                    sql.SQL("REVOKE INSERT, UPDATE, DELETE ON {} FROM {}").format(
                        sql.Identifier(name), ident
                    )
                )


def migrate(settings):
    databases = {
        "business": (
            settings.migration_database_url.get_secret_value(),
            settings.database_runtime_user,
        ),
        "search": (
            settings.search_migration_database_url.get_secret_value(),
            settings.search_postgres_user or settings.database_runtime_user,
        ),
    }
    if not all(dsn for dsn, _ in databases.values()):
        raise ValueError("Set both migration database URLs.")
    for name, (dsn, role) in databases.items():
        with psycopg.connect(**connection_params(dsn), autocommit=True) as conn:
            conn.execute("SELECT pg_advisory_lock(643182015)")
            command.upgrade(configuration(name, dsn), "head")
            grant_runtime(dsn, role)


if __name__ == "__main__":
    try:
        migrate(get_settings().with_local_migration_urls())
    except (psycopg.Error, SQLAlchemyError, ValueError) as error:
        raise SystemExit(
            str(error)
            if isinstance(error, ValueError)
            else "Database migration failed."
        ) from None
    print("Business and search migrations are current.")
