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


class IndexOutbox(BusinessBase):
    __table__ = Table(
        "index_outbox",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("item_id", UUID(), nullable=False),
        Column("document_version", BIGINT(), nullable=False),
        Column("event_kind", TEXT(), nullable=False),
        Column("payload", JSONB(astext_type=Text()), nullable=False),
        Column("payload_sha256", TEXT(), nullable=False),
        Column(
            "status", TEXT(), nullable=False, server_default=text("'pending'::text")
        ),
        Column(
            "attempts", INTEGER(), nullable=False, server_default=text("0"), default=0
        ),
        Column("max_attempts", INTEGER(), nullable=False, default=3),
        Column(
            "next_attempt_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column("lease_token", UUID(), nullable=True),
        Column("lease_until", TIMESTAMP(timezone=True), nullable=True),
        Column("last_error_code", TEXT(), nullable=True),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column("finished_at", TIMESTAMP(timezone=True), nullable=True),
        PrimaryKeyConstraint("id", name="PK_index_outbox"),
        CheckConstraint(
            "attempts >= 0 AND max_attempts > 0 AND attempts <= max_attempts",
            name="outbox_attempts_check",
        ),
        CheckConstraint(
            "(status = ANY (ARRAY['succeeded'::text, 'failed'::text, 'obsolete'::text])) = (finished_at IS NOT NULL)",
            name="outbox_finished_check",
        ),
        CheckConstraint(
            "payload_sha256 ~ '^[0-9a-f]{64}$'::text", name="outbox_hash_check"
        ),
        CheckConstraint(
            "event_kind = ANY (ARRAY['snapshot'::text, 'tombstone'::text])",
            name="outbox_kind_check",
        ),
        CheckConstraint(
            "status = 'running'::text AND lease_token IS NOT NULL AND lease_until IS NOT NULL OR status <> 'running'::text AND lease_token IS NULL AND lease_until IS NULL",
            name="outbox_lease_check",
        ),
        CheckConstraint(
            "jsonb_typeof(payload) = 'object'::text", name="outbox_payload_check"
        ),
        CheckConstraint(
            "status = ANY (ARRAY['pending'::text, 'running'::text, 'retry'::text, 'succeeded'::text, 'failed'::text, 'obsolete'::text])",
            name="outbox_status_check",
        ),
        CheckConstraint("document_version > 0", name="outbox_version_check"),
    )


Index(
    "IX_index_outbox_item_id_document_version",
    IndexOutbox.__table__.c["item_id"],
    IndexOutbox.__table__.c["document_version"],
    unique=True,
)

Index(
    "IX_index_outbox_lease_until",
    IndexOutbox.__table__.c["lease_until"],
    unique=False,
    postgresql_where=text("(status = 'running'::text)"),
)

Index(
    "IX_index_outbox_next_attempt_at_id",
    IndexOutbox.__table__.c["next_attempt_at"],
    IndexOutbox.__table__.c["id"],
    unique=False,
    postgresql_where=text("(status = ANY (ARRAY['pending'::text, 'retry'::text]))"),
)


class IdempotencyKey(BusinessBase):
    __table__ = Table(
        "idempotency_keys",
        BusinessBase.metadata,
        Column("actor_user_id", UUID(), nullable=False),
        Column("idempotency_key", UUID(), nullable=False),
        Column("operation", TEXT(), nullable=False),
        Column("request_sha256", TEXT(), nullable=False),
        Column("resource_type", TEXT(), nullable=False),
        Column("resource_id", UUID(), nullable=False),
        Column("response_status", SMALLINT(), nullable=False),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        PrimaryKeyConstraint(
            "actor_user_id", "idempotency_key", name="PK_idempotency_keys"
        ),
        CheckConstraint(
            "request_sha256 ~ '^[0-9a-f]{64}$'::text", name="idempotency_hash_check"
        ),
        CheckConstraint(
            "btrim(operation) <> ''::text", name="idempotency_operation_check"
        ),
        CheckConstraint(
            "resource_type = ANY (ARRAY['item'::text, 'image'::text, 'claim'::text, 'intake'::text, 'custody_event'::text, 'saved_search'::text])",
            name="idempotency_resource_check",
        ),
        CheckConstraint(
            "response_status >= 200 AND response_status <= 299",
            name="idempotency_response_check",
        ),
        ForeignKeyConstraint(
            ["actor_user_id"],
            ["app_users.id"],
            name="FK_idempotency_keys_app_users_actor_user_id",
            ondelete="RESTRICT",
        ),
    )


class AiJob(BusinessBase):
    __table__ = Table(
        "ai_jobs",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("item_id", UUID(), nullable=False),
        Column("image_id", UUID(), nullable=True),
        Column("job_kind", TEXT(), nullable=False),
        Column("source_version", BIGINT(), nullable=False),
        Column("source_sha256", TEXT(), nullable=False),
        Column("model_id", TEXT(), nullable=False),
        Column("model_revision", TEXT(), nullable=False),
        Column("processing_profile", TEXT(), nullable=False),
        Column(
            "status", TEXT(), nullable=False, server_default=text("'pending'::text")
        ),
        Column(
            "attempts", INTEGER(), nullable=False, server_default=text("0"), default=0
        ),
        Column("max_attempts", INTEGER(), nullable=False, default=3),
        Column(
            "next_attempt_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column("lease_token", UUID(), nullable=True),
        Column("lease_until", TIMESTAMP(timezone=True), nullable=True),
        Column("last_error_code", TEXT(), nullable=True),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        Column("finished_at", TIMESTAMP(timezone=True), nullable=True),
        PrimaryKeyConstraint("id", name="PK_ai_jobs"),
        CheckConstraint(
            "attempts >= 0 AND max_attempts > 0 AND attempts <= max_attempts",
            name="jobs_attempts_check",
        ),
        CheckConstraint(
            "(status = ANY (ARRAY['succeeded'::text, 'failed'::text, 'obsolete'::text])) = (finished_at IS NOT NULL)",
            name="jobs_finished_check",
        ),
        CheckConstraint(
            "job_kind = 'embed_text'::text AND image_id IS NULL OR job_kind = 'embed_image'::text AND image_id IS NOT NULL",
            name="jobs_kind_check",
        ),
        CheckConstraint(
            "status = 'running'::text AND lease_token IS NOT NULL AND lease_until IS NOT NULL OR status <> 'running'::text AND lease_token IS NULL AND lease_until IS NULL",
            name="jobs_lease_check",
        ),
        CheckConstraint(
            "btrim(model_id) <> ''::text AND btrim(model_revision) <> ''::text AND btrim(processing_profile) <> ''::text",
            name="jobs_model_check",
        ),
        CheckConstraint(
            "source_version > 0 AND source_sha256 ~ '^[0-9a-f]{64}$'::text",
            name="jobs_source_check",
        ),
        CheckConstraint(
            "status = ANY (ARRAY['pending'::text, 'running'::text, 'retry'::text, 'succeeded'::text, 'failed'::text, 'obsolete'::text])",
            name="jobs_status_check",
        ),
        ForeignKeyConstraint(
            ["image_id", "item_id"],
            ["item_images.id", "item_images.item_id"],
            name="FK_ai_jobs_item_images_image_id_item_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["item_id"],
            ["items.id"],
            name="FK_ai_jobs_items_item_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_ai_jobs_image_id_item_id",
    AiJob.__table__.c["image_id"],
    AiJob.__table__.c["item_id"],
    unique=False,
)

Index(
    "IX_ai_jobs_image_id_source_version_job_kind_model_id_model_rev~",
    AiJob.__table__.c["image_id"],
    AiJob.__table__.c["source_version"],
    AiJob.__table__.c["job_kind"],
    AiJob.__table__.c["model_id"],
    AiJob.__table__.c["model_revision"],
    AiJob.__table__.c["processing_profile"],
    unique=True,
    postgresql_where=text("(image_id IS NOT NULL)"),
)

Index(
    "IX_ai_jobs_item_id_source_version_job_kind_model_id_model_revi~",
    AiJob.__table__.c["item_id"],
    AiJob.__table__.c["source_version"],
    AiJob.__table__.c["job_kind"],
    AiJob.__table__.c["model_id"],
    AiJob.__table__.c["model_revision"],
    AiJob.__table__.c["processing_profile"],
    unique=True,
    postgresql_where=text("(image_id IS NULL)"),
)

Index(
    "IX_ai_jobs_lease_until",
    AiJob.__table__.c["lease_until"],
    unique=False,
    postgresql_where=text("(status = 'running'::text)"),
)

Index(
    "IX_ai_jobs_next_attempt_at_id",
    AiJob.__table__.c["next_attempt_at"],
    AiJob.__table__.c["id"],
    unique=False,
    postgresql_where=text("(status = ANY (ARRAY['pending'::text, 'retry'::text]))"),
)
