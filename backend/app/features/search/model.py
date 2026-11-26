"""The search projection has its own metadata and migration history."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    BigInteger,
    PrimaryKeyConstraint,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR, UUID
from sqlalchemy.types import UserDefinedType

from backend.app.shared.database import SearchBase


class Vector(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kw):
        return "vector"


class SearchState(SearchBase):
    __tablename__ = "ai_search_state"
    singleton = Column(Boolean, primary_key=True, server_default=text("true"))
    version = Column(UUID, nullable=False, server_default=text("gen_random_uuid()"))
    __table_args__ = (
        CheckConstraint("singleton", name="ai_search_state_singleton_check"),
    )


class SearchItem(SearchBase):
    __tablename__ = "ai_items"
    item_id = Column(UUID, primary_key=True)
    document_version = Column(BigInteger, nullable=False)
    snapshot_sha256 = Column(Text, nullable=False)
    tombstone = Column(Boolean, nullable=False)
    __table_args__ = (
        CheckConstraint("document_version > 0", name="ai_items_document_version_check"),
        CheckConstraint(
            "snapshot_sha256 ~ '^[0-9a-f]{64}$'", name="ai_items_snapshot_sha256_check"
        ),
    )


class SearchDocument(SearchBase):
    __tablename__ = "ai_documents"
    item_id = Column(UUID, ForeignKey("ai_items.item_id"), nullable=False)
    model_id = Column(Text, nullable=False)
    model_revision = Column(Text, nullable=False)
    dimensions = Column(Integer, nullable=False)
    processing_profile = Column(Text, nullable=False)
    document_version = Column(BigInteger, nullable=False)
    source_id = Column(UUID, nullable=False)
    source_version = Column(BigInteger, nullable=False)
    source_sha256 = Column(Text, nullable=False)
    found_area = Column(Text, nullable=False)
    found_on = Column(Date)
    found_from = Column(DateTime(timezone=True))
    found_until = Column(DateTime(timezone=True))
    search_terms = Column(TSVECTOR, nullable=False)
    location_tokens = Column(ARRAY(Text), nullable=False)
    embedding = Column(Vector(), nullable=False)
    __table_args__ = (
        PrimaryKeyConstraint(
            "model_id",
            "model_revision",
            "dimensions",
            "processing_profile",
            "item_id",
            "source_id",
        ),
        CheckConstraint("dimensions > 0", name="ai_documents_dimensions_check"),
        CheckConstraint(
            "document_version > 0", name="ai_documents_document_version_check"
        ),
        CheckConstraint("source_version > 0", name="ai_documents_source_version_check"),
        CheckConstraint(
            "source_sha256 ~ '^[0-9a-f]{64}$'", name="ai_documents_source_sha256_check"
        ),
        CheckConstraint(
            "vector_dims(embedding) = dimensions", name="ai_documents_check"
        ),
        Index("ai_documents_item", "item_id"),
    )
