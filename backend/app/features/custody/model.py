"""SQLAlchemy mapping of the existing Findie PostgreSQL schema."""

from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import (
    Text,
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


class CustodyEvent(BusinessBase):
    __table__ = Table(
        "custody_events",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("item_id", UUID(), nullable=False),
        Column("event_kind", TEXT(), nullable=False),
        Column("custody_version", BIGINT(), nullable=False),
        Column("actor_user_id", UUID(), nullable=False),
        Column("intake_request_id", UUID(), nullable=True),
        Column("claim_id", UUID(), nullable=True),
        Column("recipient_user_id", UUID(), nullable=True),
        Column(
            "from_custody", JSONB(astext_type=Text(), none_as_null=True), nullable=True
        ),
        Column(
            "to_custody", JSONB(astext_type=Text(), none_as_null=True), nullable=True
        ),
        Column("verification_note", VARCHAR(length=2000), nullable=True),
        Column("occurred_at", TIMESTAMP(timezone=True), nullable=False),
        Column(
            "recorded_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        PrimaryKeyConstraint("id", name="PK_custody_events"),
        CheckConstraint(
            "event_kind = 'registered'::text AND from_custody IS NULL AND to_custody IS NOT NULL AND intake_request_id IS NULL AND claim_id IS NULL AND recipient_user_id IS NULL OR event_kind = 'received'::text AND from_custody IS NOT NULL AND to_custody IS NOT NULL AND intake_request_id IS NOT NULL AND claim_id IS NULL AND recipient_user_id IS NULL OR event_kind = 'returned'::text AND from_custody IS NOT NULL AND to_custody IS NULL AND intake_request_id IS NULL",
            name="custody_event_check",
        ),
        CheckConstraint(
            "jsonb_typeof(from_custody) = 'object'::text", name="custody_from_check"
        ),
        CheckConstraint(
            "jsonb_typeof(to_custody) = 'object'::text", name="custody_to_check"
        ),
        CheckConstraint("custody_version > 0", name="custody_version_check"),
        ForeignKeyConstraint(
            ["actor_user_id"],
            ["app_users.id"],
            name="FK_custody_events_app_users_actor_user_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["recipient_user_id"],
            ["app_users.id"],
            name="FK_custody_events_app_users_recipient_user_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["claim_id", "item_id"],
            ["claims.id", "claims.item_id"],
            name="FK_custody_events_claims_claim_id_item_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["intake_request_id", "item_id"],
            ["intake_requests.id", "intake_requests.item_id"],
            name="FK_custody_events_intake_requests_intake_request_id_item_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["item_id"],
            ["items.id"],
            name="FK_custody_events_items_item_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_custody_events_actor_user_id",
    CustodyEvent.__table__.c["actor_user_id"],
    unique=False,
)

Index(
    "IX_custody_events_claim_id_item_id",
    CustodyEvent.__table__.c["claim_id"],
    CustodyEvent.__table__.c["item_id"],
    unique=False,
)

Index(
    "IX_custody_events_intake_request_id",
    CustodyEvent.__table__.c["intake_request_id"],
    unique=True,
)

Index(
    "IX_custody_events_intake_request_id_item_id",
    CustodyEvent.__table__.c["intake_request_id"],
    CustodyEvent.__table__.c["item_id"],
    unique=False,
)

Index(
    "IX_custody_events_item_id_custody_version",
    CustodyEvent.__table__.c["item_id"],
    CustodyEvent.__table__.c["custody_version"],
    unique=True,
)

Index(
    "IX_custody_events_item_id_occurred_at_id",
    CustodyEvent.__table__.c["item_id"],
    CustodyEvent.__table__.c["occurred_at"],
    CustodyEvent.__table__.c["id"],
    unique=False,
)

Index(
    "IX_custody_events_recipient_user_id",
    CustodyEvent.__table__.c["recipient_user_id"],
    unique=False,
)

Index(
    "custody_one_registration",
    CustodyEvent.__table__.c["item_id"],
    unique=True,
    postgresql_where=text("(event_kind = 'registered'::text)"),
)

Index(
    "custody_one_return",
    CustodyEvent.__table__.c["item_id"],
    unique=True,
    postgresql_where=text("(event_kind = 'returned'::text)"),
)
