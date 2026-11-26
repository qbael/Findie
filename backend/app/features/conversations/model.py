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


class Conversation(BusinessBase):
    __table__ = Table(
        "conversations",
        BusinessBase.metadata,
        Column("claim_id", UUID(), nullable=False),
        Column(
            "approval_status",
            TEXT(),
            nullable=False,
            server_default=text("'approved'::text"),
        ),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        PrimaryKeyConstraint("claim_id", name="PK_conversations"),
        CheckConstraint(
            "approval_status = 'approved'::text", name="conversations_approval_check"
        ),
        ForeignKeyConstraint(
            ["claim_id", "approval_status"],
            ["claims.id", "claims.status"],
            name="FK_conversations_claims_claim_id_approval_status",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_conversations_claim_id_approval_status",
    Conversation.__table__.c["claim_id"],
    Conversation.__table__.c["approval_status"],
    unique=True,
)


class Message(BusinessBase):
    __table__ = Table(
        "messages",
        BusinessBase.metadata,
        Column("id", UUID(), nullable=False, default=uuid4),
        Column("conversation_id", UUID(), nullable=False),
        Column("sender_user_id", UUID(), nullable=False),
        Column("client_message_id", UUID(), nullable=False),
        Column(
            "message_sequence",
            BIGINT(),
            Identity(
                always=True,
                start=1,
                increment=1,
                minvalue=1,
                maxvalue=9223372036854775807,
                cache=1,
                cycle=False,
            ),
            nullable=False,
        ),
        Column("body", VARCHAR(length=4000), nullable=False),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=text("now()"),
            default=utcnow,
        ),
        PrimaryKeyConstraint("id", name="PK_messages"),
        CheckConstraint(
            "char_length(btrim(body::text)) >= 1 AND char_length(btrim(body::text)) <= 4000",
            name="messages_body_check",
        ),
        ForeignKeyConstraint(
            ["sender_user_id"],
            ["app_users.id"],
            name="FK_messages_app_users_sender_user_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.claim_id"],
            name="FK_messages_conversations_conversation_id",
            ondelete="RESTRICT",
        ),
    )


Index(
    "IX_messages_conversation_id_message_sequence",
    Message.__table__.c["conversation_id"],
    Message.__table__.c["message_sequence"],
    unique=False,
)

Index(
    "IX_messages_conversation_id_sender_user_id_client_message_id",
    Message.__table__.c["conversation_id"],
    Message.__table__.c["sender_user_id"],
    Message.__table__.c["client_message_id"],
    unique=True,
)

Index(
    "IX_messages_message_sequence", Message.__table__.c["message_sequence"], unique=True
)

Index("IX_messages_sender_user_id", Message.__table__.c["sender_user_id"], unique=False)
