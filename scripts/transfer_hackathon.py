"""Transfer two frozen PostgreSQL databases using private, verified archives."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import psycopg
from psycopg import sql
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from backend.app.shared import model_registry
from backend.app.shared.database import BusinessBase, SearchBase
from backend.app.features.search.model import Vector
from config.backend.settings import get_settings
from scripts.migrate import configuration, migrate
from scripts.provision_database import connection_params

BASELINES = {"business": "business_0001", "search": "0001_search_baseline"}
EF_REVISIONS = [
    "20261024035503_InitialIdentityAndDomain",
    "20261030080748_AddItemDeletion",
    "20261104143626_AddOriginalImageEmbedding",
    "20261107212731_AddSavedSearches",
]


def inspect(conn, name):
    conn.execute("SET LOCAL TIME ZONE 'UTC'")
    tables = [
        v[0]
        for v in conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
        )
    ]
    expected = (
        (set(BusinessBase.metadata.tables) - {"auth_sessions"})
        | {"__EFMigrationsHistory"}
        if name == "business"
        else {
            "ai_items",
            "ai_documents",
            "ai_search_state",
        }
    )
    if set(tables) != expected:
        raise ValueError(f"Unsupported {name} source tables.")
    if conn.info.server_version // 10000 != 17:
        raise ValueError("The supported transfer uses PostgreSQL 17.")
    if name == "business":
        revisions = [
            row[0]
            for row in conn.execute(
                'SELECT "MigrationId" FROM "__EFMigrationsHistory" ORDER BY 1'
            )
        ]
        if revisions != EF_REVISIONS:
            raise ValueError(
                "Hackathon EF migrations are not at the supported baseline."
            )
    else:
        extension = conn.execute(
            "SELECT extversion FROM pg_extension WHERE extname='vector'"
        ).fetchone()
        if extension != ("0.8.2",):
            raise ValueError("Expected pgvector 0.8.2 for the search database.")
        valid = conn.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='ai_documents'::regclass AND contype='p'"
        ).fetchone()
        if (
            not valid
            or valid[0]
            != "PRIMARY KEY (model_id, model_revision, dimensions, processing_profile, item_id, source_id)"
        ):
            raise ValueError("Search projection does not match the supported baseline.")
    payload = {}
    for table in tables:
        count, checksum = conn.execute(
            sql.SQL(
                "SELECT count(*), coalesce(sum(hashtextextended(to_jsonb(t)::text, 0)::numeric), 0) FROM public.{} t"
            ).format(sql.Identifier(table))
        ).fetchone()
        payload[table] = [count, str(checksum)]
    sequences = {}
    for (seq,) in conn.execute(
        "SELECT sequencename FROM pg_sequences WHERE schemaname='public' ORDER BY 1"
    ):
        sequences[seq] = list(
            conn.execute(
                sql.SQL("SELECT last_value, is_called FROM public.{}").format(
                    sql.Identifier(seq)
                )
            ).fetchone()
        )
    return {"tables": payload, "sequences": sequences}


def check_schema(dsn, name):
    engine = create_engine(dsn)
    if name == "search":
        engine.dialect.ischema_names = dict(engine.dialect.ischema_names, vector=Vector)
    try:
        with engine.connect() as conn:
            context = MigrationContext.configure(
                conn,
                opts={
                    "include_object": lambda obj, name, kind, reflected, compare_to: (
                        name not in {"__EFMigrationsHistory", "auth_sessions"}
                    ),
                },
            )
            if compare_metadata(
                context, (BusinessBase if name == "business" else SearchBase).metadata
            ):
                raise ValueError(
                    "The source schema differs from the supported baseline."
                )
    finally:
        engine.dispose()


def run_pg(program, params, args):
    exe = shutil.which(program)
    if exe is None:
        raise ValueError(f"PostgreSQL client tool {program} is required.")
    env = os.environ.copy()
    for key, var in {
        "host": "PGHOST",
        "port": "PGPORT",
        "user": "PGUSER",
        "password": "PGPASSWORD",
        "dbname": "PGDATABASE",
        "sslmode": "PGSSLMODE",
        "sslrootcert": "PGSSLROOTCERT",
        "sslcert": "PGSSLCERT",
        "sslkey": "PGSSLKEY",
    }.items():
        if key in params:
            env[var] = str(params[key])
    result = subprocess.run([exe, "--no-password", *args], env=env, capture_output=True)
    if result.returncode:
        raise ValueError(
            f"{program} failed. Check database access and local PostgreSQL client compatibility."
        )


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def dump(settings, directory):
    urls = {
        "business": settings.source_database_url.get_secret_value(),
        "search": settings.source_search_database_url.get_secret_value(),
    }
    if not all(urls.values()):
        raise ValueError("Configure both source database URLs.")
    for name, dsn in urls.items():
        check_schema(dsn, name)
    directory.mkdir(mode=0o700, parents=True)
    manifest = {}
    for name, dsn in urls.items():
        params = connection_params(dsn)
        with psycopg.connect(**params) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            snapshot = conn.execute("SELECT pg_export_snapshot()").fetchone()[0]
            data = inspect(conn, name)
            if name == "business":
                inventory = [
                    dict(zip(("bucket", "key", "sha256", "size"), row))
                    for row in conn.execute(
                        "SELECT bucket, object_key, sha256, byte_size FROM stored_objects WHERE object_state='validated' ORDER BY bucket, object_key"
                    )
                ]
                (directory / "r2-inventory.json").write_text(json.dumps(inventory))
            archive = directory / f"{name}.dump"
            run_pg(
                "pg_dump",
                params,
                [
                    "--format=custom",
                    "--no-owner",
                    "--no-acl",
                    f"--snapshot={snapshot}",
                    f"--file={archive}",
                ],
            )
            manifest[name] = {"digest": digest(archive), **data}
    manifest["r2_digest"] = digest(directory / "r2-inventory.json")
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print("Verified archive metadata saved for both source databases.")


def restore(settings, directory):
    manifest = json.loads((directory / "manifest.json").read_text())
    urls = {
        "business": settings.migration_database_url.get_secret_value(),
        "search": settings.search_migration_database_url.get_secret_value(),
    }
    params = {name: connection_params(dsn) for name, dsn in urls.items()}
    for name in urls:
        with psycopg.connect(**params[name]) as conn:
            if conn.execute(
                "SELECT 1 FROM pg_tables WHERE schemaname='public' LIMIT 1"
            ).fetchone():
                raise ValueError(f"The {name} destination must be empty.")
        if digest(directory / f"{name}.dump") != manifest[name]["digest"]:
            raise ValueError(f"The {name} archive checksum differs from the manifest.")
    if digest(directory / "r2-inventory.json") != manifest["r2_digest"]:
        raise ValueError("The R2 inventory checksum differs from the manifest.")
    for name in urls:
        run_pg(
            "pg_restore",
            params[name],
            [
                "--single-transaction",
                "--no-owner",
                "--no-acl",
                f"--dbname={params[name]['dbname']}",
                str(directory / f"{name}.dump"),
            ],
        )
        with psycopg.connect(**params[name]) as conn:
            expected = {key: manifest[name][key] for key in ("tables", "sequences")}
            if inspect(conn, name) != expected:
                raise ValueError(f"The restored {name} data differs from the backup.")
    for name, dsn in urls.items():
        check_schema(dsn, name)
    for name, revision in BASELINES.items():
        command.stamp(configuration(name, urls[name]), revision)
    migrate(settings)
    print(
        "Both databases restored, verified, and upgraded. Rebuild the public text index before opening traffic."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["backup", "restore"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--source-frozen", action="store_true")
    args = parser.parse_args()
    try:
        settings = get_settings()
        if args.command == "backup":
            if not args.source_frozen:
                raise ValueError(
                    "Stop all source writers first, then pass --source-frozen."
                )
            dump(settings, args.directory.resolve())
        else:
            restore(settings, args.directory.resolve())
    except (psycopg.Error, SQLAlchemyError, OSError, KeyError) as error:
        raise SystemExit(
            f"Transfer failed ({type(error).__name__}). No source records were changed."
        ) from None
    except ValueError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    os.umask(0o077)
    main()
