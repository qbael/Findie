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


class ItemImage(BusinessBase):
    __table__ = Table(
        "item_images",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("item_id", UUID(), nullable=False),
        Column("position", SMALLINT(), nullable=False),
        Column("processed_object_id", UUID(), nullable=True),
        Column("content_version", BIGINT(), nullable=False, server_default=text("1")),
        Column(
            "processing_state",
            TEXT(),
            nullable=False,
            server_default=text("'pending'::text"),
        ),
        Column(
            "review_state",
            TEXT(),
            nullable=False,
            server_default=text("'pending'::text"),
        ),
        Column(
            "sensitive_regions",
            JSONB(astext_type=Text(), none_as_null=True),
            nullable=True,
        ),
        Column("redaction_model_id", TEXT(), nullable=True),
        Column("redaction_model_revision", TEXT(), nullable=True),
        Column("redaction_profile", TEXT(), nullable=True),
        Column("reviewed_by", UUID(), nullable=True),
        Column("reviewed_at", TIMESTAMP(timezone=True), nullable=True),
        Column("failure_code", TEXT(), nullable=True),
        Column("retired_at", TIMESTAMP(timezone=True), nullable=True),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column(
            "original_embedding",
            JSONB(astext_type=Text(), none_as_null=True),
            nullable=True,
        ),
        PrimaryKeyConstraint("id", name="PK_item_images"),
        UniqueConstraint("id", "item_id", name="AK_item_images_id_item_id"),
        CheckConstraint(
            "(processing_state <> ALL (ARRAY['needs_review'::text, 'ready'::text])) OR processed_object_id IS NOT NULL AND redaction_model_id IS NOT NULL AND redaction_model_revision IS NOT NULL AND redaction_profile IS NOT NULL",
            name="images_output_check",
        ),
        CheckConstraint(
            '"position" > 0 AND content_version > 0', name="images_position_check"
        ),
        CheckConstraint(
            "processing_state = ANY (ARRAY['pending'::text, 'processing'::text, 'needs_review'::text, 'ready'::text, 'failed'::text, 'rejected'::text])",
            name="images_processing_check",
        ),
        CheckConstraint(
            "processing_state <> 'ready'::text OR review_state = 'approved'::text",
            name="images_ready_check",
        ),
        CheckConstraint(
            "jsonb_typeof(sensitive_regions) = 'array'::text",
            name="images_regions_check",
        ),
        CheckConstraint(
            "processing_state <> 'rejected'::text OR review_state = 'rejected'::text",
            name="images_rejected_check",
        ),
        CheckConstraint(
            "review_state = ANY (ARRAY['pending'::text, 'approved'::text, 'rejected'::text])",
            name="images_review_check",
        ),
        CheckConstraint(
            "review_state = 'pending'::text AND reviewed_by IS NULL AND reviewed_at IS NULL OR (review_state = ANY (ARRAY['approved'::text, 'rejected'::text])) AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL",
            name="images_reviewer_check",
        ),
        ForeignKeyConstraint(
            ["reviewed_by"],
            ["app_users.id"],
            name="FK_item_images_app_users_reviewed_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["item_id"],
            ["items.id"],
            name="FK_item_images_items_item_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["processed_object_id"],
            ["stored_objects.id"],
            name="FK_item_images_stored_objects_processed_object_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_item_images_item_id_position",
    ItemImage.__table__.c["item_id"],
    ItemImage.__table__.c["position"],
    unique=True,
    postgresql_where=text("(retired_at IS NULL)"),
)

Index(
    "IX_item_images_processed_object_id",
    ItemImage.__table__.c["processed_object_id"],
    unique=True,
)

Index("IX_item_images_reviewed_by", ItemImage.__table__.c["reviewed_by"], unique=False)


class StoredObject(BusinessBase):
    __table__ = Table(
        "stored_objects",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("owner_user_id", UUID(), nullable=False),
        Column("bucket", TEXT(), nullable=False),
        Column("object_key", TEXT(), nullable=False),
        Column(
            "object_kind",
            TEXT(),
            nullable=False,
            server_default=text("'processed'::text"),
        ),
        Column(
            "object_state",
            TEXT(),
            nullable=False,
            server_default=text("'reserved'::text"),
        ),
        Column("sha256", TEXT(), nullable=True),
        Column("content_type", TEXT(), nullable=True),
        Column("byte_size", BIGINT(), nullable=True),
        Column("width", INTEGER(), nullable=True),
        Column("height", INTEGER(), nullable=True),
        Column("expires_at", TIMESTAMP(timezone=True), nullable=True),
        Column("cleanup_next_at", TIMESTAMP(timezone=True), nullable=True),
        Column(
            "cleanup_attempts",
            INTEGER(),
            nullable=False,
            server_default=text("0"),
            default=0,
        ),
        Column("last_error_code", TEXT(), nullable=True),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column("validated_at", TIMESTAMP(timezone=True), nullable=True),
        Column("deleted_at", TIMESTAMP(timezone=True), nullable=True),
        PrimaryKeyConstraint("id", name="PK_stored_objects"),
        CheckConstraint("cleanup_attempts >= 0", name="objects_attempts_check"),
        CheckConstraint(
            "(object_state = 'deleted'::text) = (deleted_at IS NOT NULL)",
            name="objects_deleted_check",
        ),
        CheckConstraint(
            "byte_size > 0 AND width > 0 AND height > 0",
            name="objects_dimensions_check",
        ),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'::text", name="objects_hash_check"),
        CheckConstraint(
            "btrim(bucket) <> ''::text AND btrim(object_key) <> ''::text",
            name="objects_key_check",
        ),
        CheckConstraint("object_kind = 'processed'::text", name="objects_kind_check"),
        CheckConstraint(
            "object_state <> 'reserved'::text OR expires_at IS NOT NULL",
            name="objects_reserved_check",
        ),
        CheckConstraint(
            "object_state = ANY (ARRAY['reserved'::text, 'validated'::text, 'delete_pending'::text, 'deleted'::text])",
            name="objects_state_check",
        ),
        CheckConstraint(
            "content_type = ANY (ARRAY['image/jpeg'::text, 'image/png'::text, 'image/webp'::text])",
            name="objects_type_check",
        ),
        CheckConstraint(
            "object_state <> 'validated'::text OR sha256 IS NOT NULL AND content_type IS NOT NULL AND byte_size IS NOT NULL AND width IS NOT NULL AND height IS NOT NULL AND validated_at IS NOT NULL",
            name="objects_validated_check",
        ),
        ForeignKeyConstraint(
            ["owner_user_id"],
            ["app_users.id"],
            name="FK_stored_objects_app_users_owner_user_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_stored_objects_bucket_object_key",
    StoredObject.__table__.c["bucket"],
    StoredObject.__table__.c["object_key"],
    unique=True,
)

Index(
    "IX_stored_objects_cleanup_next_at_expires_at",
    StoredObject.__table__.c["cleanup_next_at"],
    StoredObject.__table__.c["expires_at"],
    unique=False,
    postgresql_where=text("(object_state <> 'deleted'::text)"),
)

Index(
    "IX_stored_objects_owner_user_id",
    StoredObject.__table__.c["owner_user_id"],
    unique=False,
)
