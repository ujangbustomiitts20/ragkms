from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class KnowledgeBase(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "knowledge_bases"

    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(140), nullable=False, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(100), default="General", nullable=False, index=True)
    template_key: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="id", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False, index=True)

    # Processing & AI Configuration
    parser_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    ocr_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    normalization_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    chunking_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    pipeline_mode: Mapped[str] = mapped_column(String(32), default="semi_automatic", nullable=False)
    approval_policy: Mapped[str] = mapped_column(String(32), default="reviewer", nullable=False)
    required_approvals: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    allow_cloud_ai: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Embedding & Vector DB Configuration
    embedding_model_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("embedding_models.id", ondelete="SET NULL"), nullable=True
    )
    embedding_dimension: Mapped[int] = mapped_column(Integer, default=768, nullable=False)
    vector_connection_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vector_connections.id", ondelete="SET NULL"), nullable=True
    )
    vector_db_type: Mapped[str] = mapped_column(String(32), default="qdrant", nullable=False)
    collection_name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)

    # Publication & Versioning Pointers
    active_publication_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    active_index_generation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class KnowledgeBasePermission(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "knowledge_base_permissions"

    knowledge_base_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    role_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("roles.id", ondelete="CASCADE"), nullable=True, index=True
    )
    can_read: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_upload: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_edit: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_approve: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_publish: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_retrieve: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_manage: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class KnowledgeBaseVersion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "knowledge_base_versions"
    __table_args__ = (
        UniqueConstraint("knowledge_base_id", "version_number", name="uq_kb_versions_kb_ver"),
    )

    knowledge_base_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    config_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
