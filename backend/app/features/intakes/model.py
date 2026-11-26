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


class IntakeRequest(BusinessBase):
    __table__ = Table(
        "intake_requests",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("item_id", UUID(), nullable=False),
        Column("requested_by", UUID(), nullable=False),
        Column("target_point_id", UUID(), nullable=False),
        Column("source_custody_version", BIGINT(), nullable=False),
        Column(
            "status", TEXT(), nullable=False, server_default=text("'pending'::text")
        ),
        Column("decided_by", UUID(), nullable=True),
        Column("decided_at", TIMESTAMP(timezone=True), nullable=True),
        Column("decision_note", VARCHAR(length=2000), nullable=True),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        PrimaryKeyConstraint("id", name="PK_intake_requests"),
        UniqueConstraint("id", "item_id", name="AK_intake_requests_id_item_id"),
        CheckConstraint(
            "status = 'pending'::text AND decided_by IS NULL AND decided_at IS NULL OR status <> 'pending'::text AND decided_by IS NOT NULL AND decided_at IS NOT NULL",
            name="intake_decision_check",
        ),
        CheckConstraint(
            "status = ANY (ARRAY['pending'::text, 'received'::text, 'rejected'::text])",
            name="intake_status_check",
        ),
        CheckConstraint("source_custody_version > 0", name="intake_version_check"),
        ForeignKeyConstraint(
            ["decided_by"],
            ["app_users.id"],
            name="FK_intake_requests_app_users_decided_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["requested_by"],
            ["app_users.id"],
            name="FK_intake_requests_app_users_requested_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["item_id"],
            ["items.id"],
            name="FK_intake_requests_items_item_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["target_point_id"],
            ["reception_points.id"],
            name="FK_intake_requests_reception_points_target_point_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_intake_requests_decided_by",
    IntakeRequest.__table__.c["decided_by"],
    unique=False,
)

Index(
    "IX_intake_requests_item_id_status",
    IntakeRequest.__table__.c["item_id"],
    IntakeRequest.__table__.c["status"],
    unique=False,
)

Index(
    "IX_intake_requests_requested_by_created_at",
    IntakeRequest.__table__.c["requested_by"],
    IntakeRequest.__table__.c["created_at"].desc(),
    unique=False,
)

Index(
    "IX_intake_requests_target_point_id_status_created_at",
    IntakeRequest.__table__.c["target_point_id"],
    IntakeRequest.__table__.c["status"],
    IntakeRequest.__table__.c["created_at"],
    unique=False,
)
