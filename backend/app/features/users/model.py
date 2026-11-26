"""SQLAlchemy mapping of the existing Findie PostgreSQL schema."""

from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import (
    Table,
    Column,
    Identity,
    PrimaryKeyConstraint,
    ForeignKeyConstraint,
    UniqueConstraint,
    CheckConstraint,
    Index,
    text,
)
from sqlalchemy.dialects.postgresql import *
from backend.app.shared.database import BusinessBase


def utcnow():
    return datetime.now(timezone.utc)


class ApplicationUser(BusinessBase):
    __table__ = Table(
        "app_users",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("display_name", VARCHAR(length=120), nullable=False),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column("disabled_at", TIMESTAMP(timezone=True), nullable=True),
        Column("user_name", VARCHAR(length=256), nullable=True),
        Column("normalized_user_name", VARCHAR(length=256), nullable=True),
        Column("email", VARCHAR(length=256), nullable=True),
        Column("normalized_email", VARCHAR(length=256), nullable=True),
        Column("email_confirmed", BOOLEAN(), nullable=False, default=False),
        Column("password_hash", TEXT(), nullable=True),
        Column("security_stamp", TEXT(), nullable=True),
        Column("concurrency_stamp", TEXT(), nullable=True),
        Column("phone_number", TEXT(), nullable=True),
        Column("phone_number_confirmed", BOOLEAN(), nullable=False, default=False),
        Column("two_factor_enabled", BOOLEAN(), nullable=False, default=False),
        Column("lockout_end", TIMESTAMP(timezone=True), nullable=True),
        Column("lockout_enabled", BOOLEAN(), nullable=False, default=False),
        Column("access_failed_count", INTEGER(), nullable=False, default=0),
        PrimaryKeyConstraint("id", name="PK_app_users"),
        CheckConstraint(
            "char_length(btrim(display_name::text)) >= 1 AND char_length(btrim(display_name::text)) <= 120",
            name="users_display_name_check",
        ),
    )


Index(
    "EmailIndex",
    ApplicationUser.__table__.c["normalized_email"],
    unique=True,
    postgresql_where=text("(normalized_email IS NOT NULL)"),
)

Index("UserNameIndex", ApplicationUser.__table__.c["normalized_user_name"], unique=True)


class Role(BusinessBase):
    __table__ = Table(
        "roles",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("name", VARCHAR(length=256), nullable=True),
        Column("normalized_name", VARCHAR(length=256), nullable=True),
        Column("concurrency_stamp", TEXT(), nullable=True),
        PrimaryKeyConstraint("id", name="PK_roles"),
    )


Index("RoleNameIndex", Role.__table__.c["normalized_name"], unique=True)


class UserRole(BusinessBase):
    __table__ = Table(
        "user_roles",
        BusinessBase.metadata,
        Column("user_id", UUID(), nullable=False),
        Column("role_id", UUID(), nullable=False),
        PrimaryKeyConstraint("user_id", "role_id", name="PK_user_roles"),
        ForeignKeyConstraint(
            ["user_id"],
            ["app_users.id"],
            name="FK_user_roles_app_users_user_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="FK_user_roles_roles_role_id",
            ondelete="RESTRICT",
        ),
    )


Index("IX_user_roles_role_id", UserRole.__table__.c["role_id"], unique=False)


class UserLogin(BusinessBase):
    __table__ = Table(
        "user_logins",
        BusinessBase.metadata,
        Column("login_provider", TEXT(), nullable=False),
        Column("provider_key", TEXT(), nullable=False),
        Column("provider_display_name", TEXT(), nullable=True),
        Column("user_id", UUID(), nullable=False),
        PrimaryKeyConstraint("login_provider", "provider_key", name="PK_user_logins"),
        ForeignKeyConstraint(
            ["user_id"],
            ["app_users.id"],
            name="FK_user_logins_app_users_user_id",
            ondelete="RESTRICT",
        ),
    )


Index("IX_user_logins_user_id", UserLogin.__table__.c["user_id"], unique=False)


class UserClaim(BusinessBase):
    __table__ = Table(
        "user_claims",
        BusinessBase.metadata,
        Column(
            "id",
            INTEGER(),
            Identity(
                always=False,
                start=1,
                increment=1,
                minvalue=1,
                maxvalue=2147483647,
                cache=1,
                cycle=False,
            ),
            nullable=False,
        ),
        Column("user_id", UUID(), nullable=False),
        Column("claim_type", TEXT(), nullable=True),
        Column("claim_value", TEXT(), nullable=True),
        PrimaryKeyConstraint("id", name="PK_user_claims"),
        ForeignKeyConstraint(
            ["user_id"],
            ["app_users.id"],
            name="FK_user_claims_app_users_user_id",
            ondelete="RESTRICT",
        ),
    )


Index("IX_user_claims_user_id", UserClaim.__table__.c["user_id"], unique=False)


class UserToken(BusinessBase):
    __table__ = Table(
        "user_tokens",
        BusinessBase.metadata,
        Column("user_id", UUID(), nullable=False),
        Column("login_provider", TEXT(), nullable=False),
        Column("name", TEXT(), nullable=False),
        Column("value", TEXT(), nullable=True),
        PrimaryKeyConstraint(
            "user_id", "login_provider", "name", name="PK_user_tokens"
        ),
        ForeignKeyConstraint(
            ["user_id"],
            ["app_users.id"],
            name="FK_user_tokens_app_users_user_id",
            ondelete="RESTRICT",
        ),
    )


class RoleClaim(BusinessBase):
    __table__ = Table(
        "role_claims",
        BusinessBase.metadata,
        Column(
            "id",
            INTEGER(),
            Identity(
                always=False,
                start=1,
                increment=1,
                minvalue=1,
                maxvalue=2147483647,
                cache=1,
                cycle=False,
            ),
            nullable=False,
        ),
        Column("role_id", UUID(), nullable=False),
        Column("claim_type", TEXT(), nullable=True),
        Column("claim_value", TEXT(), nullable=True),
        PrimaryKeyConstraint("id", name="PK_role_claims"),
        ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="FK_role_claims_roles_role_id",
            ondelete="RESTRICT",
        ),
    )


Index("IX_role_claims_role_id", RoleClaim.__table__.c["role_id"], unique=False)
