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


class ReceptionPoint(BusinessBase):
    __table__ = Table(
        "reception_points",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("name", TEXT(), nullable=False),
        Column("public_address", TEXT(), nullable=False),
        Column("directions", TEXT(), nullable=True),
        Column("active", BOOLEAN(), nullable=False, server_default=text("true")),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        PrimaryKeyConstraint("id", name="PK_reception_points"),
        CheckConstraint(
            "btrim(public_address) <> ''::text", name="points_address_check"
        ),
        CheckConstraint("btrim(name) <> ''::text", name="points_name_check"),
    )


Index(
    "IX_reception_points_name_id",
    ReceptionPoint.__table__.c["name"],
    ReceptionPoint.__table__.c["id"],
    unique=False,
    postgresql_where=text("active"),
)


class PointStaff(BusinessBase):
    __table__ = Table(
        "point_staff",
        BusinessBase.metadata,
        Column("point_id", UUID(), nullable=False),
        Column("user_id", UUID(), nullable=False),
        Column("can_receive", BOOLEAN(), nullable=False, default=False),
        Column("can_return", BOOLEAN(), nullable=False, default=False),
        Column(
            "assigned_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column("revoked_at", TIMESTAMP(timezone=True), nullable=True),
        PrimaryKeyConstraint("point_id", "user_id", name="PK_point_staff"),
        CheckConstraint("can_receive OR can_return", name="staff_permissions_check"),
        ForeignKeyConstraint(
            ["user_id"],
            ["app_users.id"],
            name="FK_point_staff_app_users_user_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["point_id"],
            ["reception_points.id"],
            name="FK_point_staff_reception_points_point_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_point_staff_user_id",
    PointStaff.__table__.c["user_id"],
    unique=False,
    postgresql_where=text("(revoked_at IS NULL)"),
)
