from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Document(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "documents"

    knowledge_base_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(400), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    document_type: Mapped[str] = mapped_column(String(64), default="general", nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(20), default="id", nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="UPLOADED", nullable=False, index=True)
    current_version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    current_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    latest_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    uploaded_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class DocumentVersion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_number", name="uq_doc_versions_doc_ver"),
    )

    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(24), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    storage_backend: Mapped[str] = mapped_column(String(32), default="local", nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_password_protected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_supported: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    unsupported_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="UPLOADED", nullable=False, index=True)
    ingestion_method: Mapped[str] = mapped_column(String(40), default="single_upload", nullable=False)
    uploaded_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class DocumentPage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_version_id", "page_number", name="uq_doc_pages_ver_num"),
    )

    document_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    page_type: Mapped[str] = mapped_column(String(32), default="digital", nullable=False)
    text_layer_quality: Mapped[float | None] = mapped_column(Float, nullable=True)
    needs_ocr: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ocr_applied: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ocr_engine: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Never fabricate confidence: stays NULL when engine does not supply it
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    ocr_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    bounding_boxes_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    preview_storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_irrelevant: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quality_flags_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)


class DocumentSection(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "document_sections"

    document_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_section_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("document_sections.id", ondelete="SET NULL"), nullable=True
    )
    section_type: Mapped[str] = mapped_column(String(48), default="section", nullable=False)
    numbering: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    page_start: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    page_end: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    reading_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    section_path_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)


class DocumentBlock(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "document_blocks"

    document_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("document_sections.id", ondelete="SET NULL"), nullable=True
    )
    block_type: Mapped[str] = mapped_column(String(48), default="paragraph", nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    page_start: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    page_end: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    section_path_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    reading_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False, index=True)
    source_reference_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    quality_flags_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    table_data_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    image_meta_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class ExtractedContent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Stores separated immutable/versioned content layers per document version:
    layer in ('raw_extracted', 'normalized', 'reviewed').
    Raw extracted content is NEVER overwritten by operator edits.
    """

    __tablename__ = "extracted_contents"
    __table_args__ = (
        UniqueConstraint(
            "document_version_id", "layer", "revision_number", name="uq_extracted_ver_layer_rev"
        ),
    )

    document_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    layer: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    revision_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    plain_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    markdown_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    intermediate_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    change_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class DocumentReview(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "document_reviews"

    document_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), default="in_review", nullable=False)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    changes_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MetadataSchema(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "metadata_schemas"
    __table_args__ = (
        UniqueConstraint("knowledge_base_id", "field_key", name="uq_metadata_schema_kb_key"),
    )

    knowledge_base_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=True, index=True
    )
    field_key: Mapped[str] = mapped_column(String(100), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    data_type: Mapped[str] = mapped_column(String(32), default="string", nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_value: Mapped[str | None] = mapped_column(String(500), nullable=True)
    enum_options_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    validation_rules_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_searchable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_filterable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    template_name: Mapped[str | None] = mapped_column(String(100), nullable=True)


class DocumentMetadata(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "document_metadata"

    document_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    document_title: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    document_type: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    organization: Mapped[str | None] = mapped_column(String(200), nullable=True)
    department: Mapped[str | None] = mapped_column(String(200), nullable=True)
    author: Mapped[str | None] = mapped_column(String(200), nullable=True)
    language: Mapped[str] = mapped_column(String(20), default="id", nullable=False)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    tags_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiration_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    document_number: Mapped[str | None] = mapped_column(String(160), nullable=True)
    confidentiality_level: Mapped[str] = mapped_column(String(40), default="internal", nullable=False)
    regulation_meta_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    custom_fields_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
