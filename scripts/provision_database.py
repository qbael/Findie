"""Provision the runtime roles and the second PostgreSQL database."""

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

from config.backend.settings import get_settings


def connection_params(dsn):
    if not dsn:
        raise ValueError("An explicit database URL is required.")
    url = make_url(dsn)
    if url.get_backend_name() != "postgresql":
        raise ValueError("A PostgreSQL URL is required.")
    return url.translate_connect_args(username="user", database="dbname") | dict(
        url.query
    )


def provision(settings):
    business = connection_params(settings.migration_database_url.get_secret_value())
    search = connection_params(
        settings.search_migration_database_url.get_secret_value()
    )
    business_role = settings.database_runtime_user
    search_role = settings.search_postgres_user or business_role
    password = settings.database_runtime_password
    search_password = settings.search_postgres_password or password
    roles = {business_role: password, search_role: search_password}
    administrators = {business["user"], search["user"]}
    if any(not value or role in administrators for role, value in roles.items()):
        raise ValueError("Configure a distinct runtime role and password.")
    if business_role == search_role and password != search_password:
        raise ValueError("Configure one password per runtime role.")
    if (
        any(business.get(key) != search.get(key) for key in ("host", "port", "user"))
        or business == search
    ):
        raise ValueError("Configure two databases on the same PostgreSQL server.")
    with psycopg.connect(**business, autocommit=True) as conn:
        for runtime, credential in roles.items():
            role = conn.execute(
                "SELECT rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls "
                "OR EXISTS (SELECT FROM pg_auth_members WHERE member = r.oid) "
                "FROM pg_roles r WHERE rolname = %s",
                (runtime,),
            ).fetchone()
            if role is None:
                conn.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                        sql.Identifier(runtime),
                        sql.Literal(credential.get_secret_value()),
                    )
                )
            elif role[0]:
                raise ValueError("The runtime role has unexpected elevated privileges.")
        if not conn.execute(
            "SELECT FROM pg_database WHERE datname = %s", (search["dbname"],)
        ).fetchone():
            conn.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(search["dbname"]))
            )
    for params, runtime in ((business, business_role), (search, search_role)):
        with psycopg.connect(**params) as conn:
            conn.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(params["dbname"]), sql.Identifier(runtime)
                )
            )
            conn.execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(
                    sql.Identifier(runtime)
                )
            )


if __name__ == "__main__":
    try:
        provision(get_settings().with_local_migration_urls())
    except (psycopg.Error, ValueError) as error:
        raise SystemExit(
            str(error)
            if isinstance(error, ValueError)
            else "Database provisioning failed."
        ) from None
    print("PostgreSQL databases and runtime roles are ready.")
