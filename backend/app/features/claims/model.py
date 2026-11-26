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


class Claim(BusinessBase):
    __table__ = Table(
        "claims",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("item_id", UUID(), nullable=False),
        Column("claimant_user_id", UUID(), nullable=False),
        Column("reviewer_user_id", UUID(), nullable=False),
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
        PrimaryKeyConstraint("id", name="PK_claims"),
        UniqueConstraint("id", "item_id", name="AK_claims_id_item_id"),
        UniqueConstraint("id", "status", name="AK_claims_id_status"),
        CheckConstraint(
            "status = 'pending'::text AND decided_by IS NULL AND decided_at IS NULL OR status <> 'pending'::text AND decided_by IS NOT NULL AND decided_by = reviewer_user_id AND decided_at IS NOT NULL",
            name="claims_decision_check",
        ),
        CheckConstraint(
            "claimant_user_id <> reviewer_user_id", name="claims_participants_check"
        ),
        CheckConstraint(
            "status = ANY (ARRAY['pending'::text, 'approved'::text, 'rejected'::text])",
            name="claims_status_check",
        ),
        CheckConstraint("source_custody_version > 0", name="claims_version_check"),
        ForeignKeyConstraint(
            ["claimant_user_id"],
            ["app_users.id"],
            name="FK_claims_app_users_claimant_user_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["decided_by"],
            ["app_users.id"],
            name="FK_claims_app_users_decided_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["reviewer_user_id"],
            ["app_users.id"],
            name="FK_claims_app_users_reviewer_user_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["item_id"],
            ["items.id"],
            name="FK_claims_items_item_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_claims_claimant_user_id_created_at",
    Claim.__table__.c["claimant_user_id"],
    Claim.__table__.c["created_at"].desc(),
    unique=False,
)

Index("IX_claims_decided_by", Claim.__table__.c["decided_by"], unique=False)

Index(
    "IX_claims_item_id_status_created_at",
    Claim.__table__.c["item_id"],
    Claim.__table__.c["status"],
    Claim.__table__.c["created_at"],
    unique=False,
)

Index(
    "IX_claims_reviewer_user_id_status_created_at",
    Claim.__table__.c["reviewer_user_id"],
    Claim.__table__.c["status"],
    Claim.__table__.c["created_at"],
    unique=False,
)


class ClaimAnswer(BusinessBase):
    __table__ = Table(
        "claim_answers",
        BusinessBase.metadata,
        Column("claim_id", UUID(), nullable=False),
        Column("slot", SMALLINT(), nullable=False),
        Column("question_text_snapshot", VARCHAR(length=500), nullable=False),
        Column("answer_text", VARCHAR(length=2000), nullable=True),
        PrimaryKeyConstraint("claim_id", "slot", name="PK_claim_answers"),
        CheckConstraint(
            "char_length(btrim(question_text_snapshot::text)) >= 1 AND char_length(btrim(question_text_snapshot::text)) <= 500",
            name="answers_question_check",
        ),
        CheckConstraint("slot >= 1 AND slot <= 3", name="answers_slot_check"),
        CheckConstraint(
            "char_length(btrim(answer_text::text)) >= 1 AND char_length(btrim(answer_text::text)) <= 2000",
            name="answers_text_check",
        ),
        ForeignKeyConstraint(
            ["claim_id"],
            ["claims.id"],
            name="FK_claim_answers_claims_claim_id",
            ondelete="RESTRICT",
        ),
    )
