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


class SavedSearch(BusinessBase):
    __table__ = Table(
        "saved_searches",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("user_id", UUID(), nullable=False),
        Column("text", VARCHAR(length=2000), nullable=True),
        Column("area", VARCHAR(length=200), nullable=True),
        Column("from", DATE(), nullable=True, key="from_"),
        Column("until", DATE(), nullable=True),
        Column("lost_at", TIMESTAMP(timezone=True), nullable=True),
        Column(
            "image_embeddings", JSONB(astext_type=Text()), nullable=False, default=list
        ),
        Column("model_id", TEXT(), nullable=False),
        Column("model_revision", TEXT(), nullable=False),
        Column("dimensions", INTEGER(), nullable=False),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column(
            "next_check_at", TIMESTAMP(timezone=True), nullable=False, default=utcnow
        ),
        Column("after_item_id", UUID(), nullable=True),
        Column("last_checked_at", TIMESTAMP(timezone=True), nullable=True),
        Column("needs_refresh", BOOLEAN(), nullable=False, default=False),
        Column("lease_token", UUID(), nullable=True),
        Column("lease_until", TIMESTAMP(timezone=True), nullable=True),
        PrimaryKeyConstraint("id", name="PK_saved_searches"),
        CheckConstraint(
            '"from" IS NULL OR until IS NULL OR "from" <= until',
            name="saved_search_dates_check",
        ),
        CheckConstraint(
            "jsonb_typeof(image_embeddings) = 'array'::text AND jsonb_array_length(image_embeddings) <= 3",
            name="saved_search_images_check",
        ),
        CheckConstraint(
            "text IS NOT NULL AND char_length(btrim(text::text)) >= 1 AND char_length(btrim(text::text)) <= 2000 OR jsonb_array_length(image_embeddings) > 0",
            name="saved_search_input_check",
        ),
        CheckConstraint(
            "(lease_token IS NULL) = (lease_until IS NULL)",
            name="saved_search_lease_check",
        ),
        ForeignKeyConstraint(
            ["user_id"],
            ["app_users.id"],
            name="FK_saved_searches_app_users_user_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_saved_searches_next_check_at_id",
    SavedSearch.__table__.c["next_check_at"],
    SavedSearch.__table__.c["id"],
    unique=False,
    postgresql_where=text("(NOT needs_refresh)"),
)

Index(
    "IX_saved_searches_user_id_created_at",
    SavedSearch.__table__.c["user_id"],
    SavedSearch.__table__.c["created_at"],
    unique=False,
)


class SavedSearchMatch(BusinessBase):
    __table__ = Table(
        "saved_search_matches",
        BusinessBase.metadata,
        Column("saved_search_id", UUID(), nullable=False),
        Column("item_id", UUID(), nullable=False),
        Column("document_version", BIGINT(), nullable=False),
        Column("score", DOUBLE_PRECISION(precision=53), nullable=False),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column("read_at", TIMESTAMP(timezone=True), nullable=True),
        PrimaryKeyConstraint(
            "saved_search_id", "item_id", name="PK_saved_search_matches"
        ),
        CheckConstraint(
            "score >= 0.85::double precision AND score <= 1::double precision AND document_version > 0",
            name="saved_search_match_score_check",
        ),
        ForeignKeyConstraint(
            ["item_id"],
            ["items.id"],
            name="FK_saved_search_matches_items_item_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["saved_search_id"],
            ["saved_searches.id"],
            name="FK_saved_search_matches_saved_searches_saved_search_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_saved_search_matches_item_id",
    SavedSearchMatch.__table__.c["item_id"],
    unique=False,
)
