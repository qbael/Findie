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


class Item(BusinessBase):
    __table__ = Table(
        "items",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("posted_by", UUID(), nullable=False),
        Column("title", VARCHAR(length=200), nullable=False),
        Column("public_description", VARCHAR(length=5000), nullable=False),
        Column("found_area", TEXT(), nullable=False),
        Column(
            "found_time_precision",
            TEXT(),
            nullable=False,
            server_default=text("'unknown'::text"),
        ),
        Column("found_on", DATE(), nullable=True),
        Column("found_from", TIMESTAMP(timezone=True), nullable=True),
        Column("found_until", TIMESTAMP(timezone=True), nullable=True),
        Column(
            "found_timezone",
            TEXT(),
            nullable=False,
            server_default=text("'Asia/Ho_Chi_Minh'::text"),
        ),
        Column("custody_kind", TEXT(), nullable=False),
        Column("holder_user_id", UUID(), nullable=True),
        Column("holder_point_id", UUID(), nullable=True),
        Column("external_name", TEXT(), nullable=True),
        Column("external_public_address", TEXT(), nullable=True),
        Column("external_instructions", TEXT(), nullable=True),
        Column(
            "lifecycle", TEXT(), nullable=False, server_default=text("'active'::text")
        ),
        Column(
            "publication_state",
            TEXT(),
            nullable=False,
            server_default=text("'draft'::text"),
        ),
        Column("content_version", BIGINT(), nullable=False, server_default=text("1")),
        Column("custody_version", BIGINT(), nullable=False, server_default=text("1")),
        Column("row_version", BIGINT(), nullable=False, server_default=text("1")),
        Column("document_version", BIGINT(), nullable=False, server_default=text("1")),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column(
            "updated_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        PrimaryKeyConstraint("id", name="PK_items"),
        CheckConstraint("btrim(found_area) <> ''::text", name="items_area_check"),
        CheckConstraint(
            "custody_kind = 'person'::text AND holder_user_id IS NOT NULL AND holder_point_id IS NULL AND external_name IS NULL AND external_public_address IS NULL AND external_instructions IS NULL OR custody_kind = 'point'::text AND holder_user_id IS NULL AND holder_point_id IS NOT NULL AND external_name IS NULL AND external_public_address IS NULL AND external_instructions IS NULL OR custody_kind = 'external'::text AND holder_user_id IS NULL AND holder_point_id IS NULL AND external_name IS NOT NULL AND btrim(external_name) <> ''::text AND external_public_address IS NOT NULL AND btrim(external_public_address) <> ''::text",
            name="items_custody_check",
        ),
        CheckConstraint(
            "char_length(btrim(public_description::text)) >= 1 AND char_length(btrim(public_description::text)) <= 5000",
            name="items_description_check",
        ),
        CheckConstraint(
            "found_time_precision = 'unknown'::text AND found_on IS NULL AND found_from IS NULL AND found_until IS NULL OR found_time_precision = 'date'::text AND found_on IS NOT NULL AND found_from IS NULL AND found_until IS NULL OR found_time_precision = 'exact'::text AND found_on IS NULL AND found_from IS NOT NULL AND found_until IS NULL OR found_time_precision = 'range'::text AND found_on IS NULL AND found_from IS NOT NULL AND found_until IS NOT NULL AND found_from <= found_until",
            name="items_found_time_check",
        ),
        CheckConstraint(
            "lifecycle = ANY (ARRAY['active'::text, 'returned'::text, 'deleted'::text])",
            name="items_lifecycle_check",
        ),
        CheckConstraint(
            "publication_state = ANY (ARRAY['draft'::text, 'published'::text, 'hidden'::text])",
            name="items_publication_check",
        ),
        CheckConstraint(
            "btrim(found_timezone) <> ''::text", name="items_timezone_check"
        ),
        CheckConstraint(
            "char_length(btrim(title::text)) >= 1 AND char_length(btrim(title::text)) <= 200",
            name="items_title_check",
        ),
        CheckConstraint(
            "content_version > 0 AND custody_version > 0 AND row_version > 0 AND document_version > 0",
            name="items_versions_check",
        ),
        ForeignKeyConstraint(
            ["holder_user_id"],
            ["app_users.id"],
            name="FK_items_app_users_holder_user_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["posted_by"],
            ["app_users.id"],
            name="FK_items_app_users_posted_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["holder_point_id"],
            ["reception_points.id"],
            name="FK_items_reception_points_holder_point_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_items_created_at_id",
    Item.__table__.c["created_at"].desc(),
    Item.__table__.c["id"],
    unique=False,
    postgresql_where=text(
        "((publication_state = 'published'::text) AND (lifecycle = 'active'::text))"
    ),
)

Index(
    "IX_items_found_from_found_until",
    Item.__table__.c["found_from"],
    Item.__table__.c["found_until"],
    unique=False,
    postgresql_where=text("(found_from IS NOT NULL)"),
)

Index(
    "IX_items_found_on",
    Item.__table__.c["found_on"],
    unique=False,
    postgresql_where=text("(found_on IS NOT NULL)"),
)

Index("IX_items_holder_point_id", Item.__table__.c["holder_point_id"], unique=False)

Index("IX_items_holder_user_id", Item.__table__.c["holder_user_id"], unique=False)

Index(
    "IX_items_posted_by_created_at",
    Item.__table__.c["posted_by"],
    Item.__table__.c["created_at"].desc(),
    unique=False,
)


class VerificationQuestion(BusinessBase):
    __table__ = Table(
        "verification_questions",
        BusinessBase.metadata,
        Column("item_id", UUID(), nullable=False),
        Column("slot", SMALLINT(), nullable=False),
        Column("question_text", VARCHAR(length=500), nullable=False),
        PrimaryKeyConstraint("item_id", "slot", name="PK_verification_questions"),
        CheckConstraint("slot >= 1 AND slot <= 3", name="questions_slot_check"),
        CheckConstraint(
            "char_length(btrim(question_text::text)) >= 1 AND char_length(btrim(question_text::text)) <= 500",
            name="questions_text_check",
        ),
        ForeignKeyConstraint(
            ["item_id"],
            ["items.id"],
            name="FK_verification_questions_items_item_id",
            ondelete="RESTRICT",
        ),
    )
