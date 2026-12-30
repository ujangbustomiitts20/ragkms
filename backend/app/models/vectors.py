from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class EmbeddingModel(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "embedding_models"

    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    provider: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    model_identifier: Mapped[str] = mapped_column(String(200), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), default="latest", nullable=False)
    endpoint: Mapped[str | None] = mapped_column(String(500), nullable=True)
    encrypted_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    dimension: Mapped[int] = mapped_column(Integer, default=768, nullable=False)
    max_input_tokens: Mapped[int] = mapped_column(Integer, default=8192, nullable=False)
    batch_size: Mapped[int] = mapped_column(Integer, default=16, nullable=False)
    device: Mapped[str] = mapped_column(String(32), default="auto", nullable=False)
    normalize_embeddings: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    query_instruction: Mapped[str | None] = mapped_column(String(300), nullable=True)
    document_instruction: Mapped[str | None] = mapped_column(String(300), nullable=True)
    distance_metric: Mapped[str] = mapped_column(String(32), default="cosine", nullable=False)
    is_cloud: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)


class EmbeddingConfiguration(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "embedding_configurations"

    knowledge_base_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    embedding_model_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("embedding_models.id", ondelete="RESTRICT"), nullable=False
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    config_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class EmbeddingsRegistry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Cache & registry for generated embeddings keyed by (content_hash, embedding_fingerprint)
    enabling incremental indexing reuse when chunk text & embedding config are unchanged.
    """

    __tablename__ = "embeddings_registry"
    __table_args__ = (
        UniqueConstraint("content_hash", "embedding_fingerprint", name="uq_emb_reg_hash_fp"),
    )

    chunk_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("chunks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    embedding_config_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("embedding_configurations.id", ondelete="SET NULL"), nullable=True
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    embedding_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dimension: Mapped[int] = mapped_column(Integer, nullable=False)
    vector_json: Mapped[list[float]] = mapped_column(JSON, nullable=False)


class VectorConnection(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "vector_connections"

    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    adapter_type: Mapped[str] = mapped_column(String(32), default="qdrant", nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(32), default="local", nullable=False)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    local_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    encrypted_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    extra_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)


class VectorCollection(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "vector_collections"

    vector_connection_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("vector_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    knowledge_base_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("knowledge_bases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    collection_name: Mapped[str] = mapped_column(String(180), nullable=False, unique=True, index=True)
    alias_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    vector_dimension: Mapped[int] = mapped_column(Integer, nullable=False)
    distance_metric: Mapped[str] = mapped_column(String(32), default="cosine", nullable=False)
    point_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)


class IndexGeneration(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "index_generations"

    knowledge_base_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vector_collection_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vector_collections.id", ondelete="SET NULL"), nullable=True
    )
    generation_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    collection_name: Mapped[str] = mapped_column(String(180), nullable=False)
    embedding_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    embedding_model_name: Mapped[str] = mapped_column(String(200), nullable=False)
    vector_dimension: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="staging", nullable=False, index=True)
    point_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class VectorPointMapping(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "vector_point_mappings"
    __table_args__ = (
        UniqueConstraint("chunk_id", "index_generation_id", name="uq_vpm_chunk_gen"),
    )

    knowledge_base_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    index_generation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("index_generations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    collection_name: Mapped[str] = mapped_column(String(180), nullable=False)
    point_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    sync_status: Mapped[str] = mapped_column(String(32), default="synced", nullable=False, index=True)
