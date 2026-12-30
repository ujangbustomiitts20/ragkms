from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ChunkingConfiguration(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "chunking_configurations"

    knowledge_base_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    strategy: Mapped[str] = mapped_column(String(64), default="recursive", nullable=False)
    chunk_size: Mapped[int] = mapped_column(Integer, default=512, nullable=False)
    chunk_overlap: Mapped[int] = mapped_column(Integer, default=64, nullable=False)
    min_chunk_size: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    max_chunk_size: Mapped[int] = mapped_column(Integer, default=1024, nullable=False)
    tokenizer: Mapped[str] = mapped_column(String(64), default="whitespace_approx", nullable=False)
    separator: Mapped[str] = mapped_column(String(64), default="\n\n", nullable=False)
    preserve_sentence: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    preserve_paragraph: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    preserve_table: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    preserve_section: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    include_title: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    include_heading_context: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    include_document_metadata: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    extra_params_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    config_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Chunk(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "chunks"

    knowledge_base_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunking_config_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("chunking_configurations.id", ondelete="SET NULL"), nullable=True
    )
    parent_chunk_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("chunks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    is_parent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    strategy_used: Mapped[str] = mapped_column(String(64), default="recursive", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    page_start: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    page_end: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    section_title: Mapped[str | None] = mapped_column(String(400), nullable=True)
    section_path_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    article_ref: Mapped[str | None] = mapped_column(String(160), nullable=True)
    source_reference_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    quality_flags_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False, index=True)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    current_version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class ChunkVersion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "chunk_versions"

    chunk_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    change_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    edited_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class ChunkReview(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "chunk_reviews"

    chunk_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), default="approved", nullable=False)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
