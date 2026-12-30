"""All 43 SQLAlchemy ORM models exported for Alembic autogenerate & runtime imports."""

from app.models.chunks import Chunk, ChunkingConfiguration, ChunkReview, ChunkVersion
from app.models.documents import (
    Document,
    DocumentBlock,
    DocumentMetadata,
    DocumentPage,
    DocumentReview,
    DocumentSection,
    DocumentVersion,
    ExtractedContent,
    MetadataSchema,
)
from app.models.governance import (
    ApiKey,
    Approval,
    AuditLog,
    EvaluationDataset,
    EvaluationQuery,
    EvaluationResult,
    KBGlossaryTerm,
    Publication,
    QualityReport,
    RelevanceJudgment,
    RetrievalFeedback,
    RetrievalQueryLog,
    SystemSetting,
    WebhookEndpoint,
)
from app.models.identity import Organization, Permission, Role, User, UserRole
from app.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBasePermission,
    KnowledgeBaseVersion,
)
from app.models.pipeline import (
    PipelineTemplate,
    ProcessingArtifact,
    ProcessingJob,
    ProcessingLog,
    ProcessingStage,
)
from app.models.vectors import (
    EmbeddingConfiguration,
    EmbeddingModel,
    EmbeddingsRegistry,
    IndexGeneration,
    VectorCollection,
    VectorConnection,
    VectorPointMapping,
)

__all__ = [
    # Identity (5)
    "Organization",
    "User",
    "Role",
    "Permission",
    "UserRole",
    # Knowledge Base (3)
    "KnowledgeBase",
    "KnowledgeBasePermission",
    "KnowledgeBaseVersion",
    # Documents & Metadata (9)
    "Document",
    "DocumentVersion",
    "DocumentPage",
    "DocumentSection",
    "DocumentBlock",
    "ExtractedContent",
    "DocumentReview",
    "MetadataSchema",
    "DocumentMetadata",
    # Pipeline (5)
    "PipelineTemplate",
    "ProcessingJob",
    "ProcessingStage",
    "ProcessingArtifact",
    "ProcessingLog",
    # Chunks (4)
    "ChunkingConfiguration",
    "Chunk",
    "ChunkVersion",
    "ChunkReview",
    # Embeddings & Vectors (7)
    "EmbeddingModel",
    "EmbeddingConfiguration",
    "EmbeddingsRegistry",
    "VectorConnection",
    "VectorCollection",
    "IndexGeneration",
    "VectorPointMapping",
    # Governance & Quality (10)
    "QualityReport",
    "EvaluationDataset",
    "EvaluationQuery",
    "RelevanceJudgment",
    "EvaluationResult",
    "Approval",
    "Publication",
    "ApiKey",
    "AuditLog",
    "SystemSetting",
    "KBGlossaryTerm",
    "RetrievalQueryLog",
    "RetrievalFeedback",
    "WebhookEndpoint",
]
