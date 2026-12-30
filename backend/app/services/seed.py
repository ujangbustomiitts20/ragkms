"""Idempotent database seeder for roles, permissions, default users, templates, vector & embedding configs."""

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.governance import KBGlossaryTerm, SystemSetting
from app.models.identity import Organization, Permission, Role, User, UserRole
from app.models.pipeline import PipelineTemplate
from app.models.vectors import EmbeddingModel, VectorConnection
from app.services.templates import KB_TEMPLATES

ROLE_DEFINITIONS = [
    (
        "administrator",
        "Administrator",
        "Konfigurasi sistem, manajemen user, database, model, izin, monitoring, backup dan restore.",
        [
            "system:admin",
            "users:manage",
            "kb:read",
            "kb:write",
            "kb:delete",
            "kb:publish",
            "doc:upload",
            "doc:process",
            "doc:review",
            "chunk:edit",
            "approval:decide",
            "retrieval:query",
            "apikey:manage",
            "backup:manage",
        ],
    ),
    (
        "operator",
        "Operator",
        "Upload dokumen, melengkapi metadata, memulai pemrosesan, koreksi teks, mengelola chunk, dan mengulang proses gagal.",
        [
            "kb:read",
            "kb:write",
            "doc:upload",
            "doc:process",
            "doc:review",
            "chunk:edit",
            "retrieval:query",
        ],
    ),
    (
        "reviewer",
        "Reviewer",
        "Memvalidasi dokumen, hasil OCR, chunk, dan menyetujui atau menolak publikasi knowledge base.",
        [
            "kb:read",
            "kb:publish",
            "doc:review",
            "chunk:edit",
            "approval:decide",
            "retrieval:query",
        ],
    ),
    (
        "developer",
        "Developer / API Consumer",
        "Mengakses knowledge base yang dipublikasikan, melakukan retrieval melalui API, dan melihat dokumentasi integrasi.",
        [
            "kb:read",
            "retrieval:query",
            "apikey:read",
        ],
    ),
]

DEFAULT_USERS = [
    ("admin@ragkms.local", "Administrator RAG-KMS", "Admin@RagKms2026!", "administrator"),
    ("operator@ragkms.local", "Operator Dokumen", "Operator@RagKms2026!", "operator"),
    ("reviewer@ragkms.local", "Reviewer Pengetahuan", "Reviewer@RagKms2026!", "reviewer"),
    ("developer@ragkms.local", "Developer Integrasi", "Developer@RagKms2026!", "developer"),
]


def compute_embedding_fingerprint(
    provider: str,
    model_identifier: str,
    model_version: str,
    dimension: int,
    normalize: bool,
    query_instruction: str | None,
    document_instruction: str | None,
    distance_metric: str,
) -> str:
    payload = {
        "provider": provider,
        "model_identifier": model_identifier,
        "model_version": model_version,
        "dimension": dimension,
        "normalize": normalize,
        "query_instruction": query_instruction or "",
        "document_instruction": document_instruction or "",
        "distance_metric": distance_metric,
    }
    raw = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def seed_database(db: Session) -> dict[str, int]:
    settings = get_settings()
    counts = {"organizations": 0, "roles": 0, "users": 0, "templates": 0, "embeddings": 0, "vectors": 0}

    # 1. Default Organization
    org = db.execute(select(Organization).where(Organization.slug == "default-org")).scalar_one_or_none()
    if not org:
        org = Organization(
            name="Instansi / Organisasi Utama",
            slug="default-org",
            description="Organisasi default pengelola Knowledge Base RAG-KMS",
        )
        db.add(org)
        db.flush()
        counts["organizations"] += 1

    # 2. Roles & Permissions
    role_map: dict[str, Role] = {}
    for role_name, display_name, desc, perm_codes in ROLE_DEFINITIONS:
        role = db.execute(select(Role).where(Role.name == role_name)).scalar_one_or_none()
        if not role:
            role = Role(name=role_name, display_name=display_name, description=desc, is_system=True)
            db.add(role)
            db.flush()
            counts["roles"] += 1
        role_map[role_name] = role

        existing_perms = set(
            db.execute(select(Permission.code).where(Permission.role_id == role.id)).scalars().all()
        )
        for code in perm_codes:
            if code not in existing_perms:
                db.add(Permission(role_id=role.id, code=code, description=f"Permission {code}"))

    # 3. Default Users
    for email, full_name, password, role_name in DEFAULT_USERS:
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if not user:
            user = User(
                organization_id=org.id,
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                is_active=True,
                locale="id",
            )
            db.add(user)
            db.flush()
            db.add(UserRole(user_id=user.id, role_id=role_map[role_name].id))
            counts["users"] += 1

    # 4. Pipeline Templates (from 8 KB templates)
    for tpl in KB_TEMPLATES:
        exists = db.execute(
            select(PipelineTemplate).where(PipelineTemplate.key == tpl["key"])
        ).scalar_one_or_none()
        if not exists:
            db.add(
                PipelineTemplate(
                    key=tpl["key"],
                    name=tpl["name"],
                    description=tpl["description"],
                    default_mode=tpl["pipeline_mode"],
                    stages_config_json={
                        "parser_config": tpl["parser_config"],
                        "ocr_config": tpl["ocr_config"],
                        "normalization_config": tpl["normalization_config"],
                        "chunking_config": tpl["chunking_config"],
                    },
                    is_system=True,
                )
            )
            counts["templates"] += 1

    # 5. Default Vector Connections (Qdrant active + transparent planned adapters)
    default_qdrant = db.execute(
        select(VectorConnection).where(VectorConnection.name == "Qdrant Default")
    ).scalar_one_or_none()
    if not default_qdrant:
        db.add(
            VectorConnection(
                name="Qdrant Default",
                adapter_type="qdrant",
                mode=settings.QDRANT_MODE,
                url=settings.QDRANT_URL if settings.QDRANT_MODE == "server" else None,
                local_path=settings.QDRANT_LOCAL_PATH if settings.QDRANT_MODE == "local" else None,
                is_default=True,
                status="active",
            )
        )
        counts["vectors"] += 1

    # 6. Default Embedding Models
    default_models = [
        {
            "name": "Ollama all-minilm (Neural Embedding 384d)",
            "provider": "ollama",
            "model_identifier": "all-minilm",
            "model_version": "latest",
            "endpoint": settings.OLLAMA_BASE_URL,
            "dimension": 384,
            "max_input_tokens": 512,
            "batch_size": 32,
            "device": "auto",
            "normalize_embeddings": True,
            "distance_metric": "cosine",
            "is_cloud": False,
            "is_default": False,
        },
        {
            "name": "Ollama nomic-embed-text",
            "provider": "ollama",
            "model_identifier": "nomic-embed-text",
            "model_version": "latest",
            "endpoint": settings.OLLAMA_BASE_URL,
            "dimension": 768,
            "max_input_tokens": 8192,
            "batch_size": 32,
            "device": "auto",
            "normalize_embeddings": True,
            "distance_metric": "cosine",
            "is_cloud": False,
            "is_default": False,
        },
        {
            "name": "BAAI/bge-m3 (Sentence Transformers Local)",
            "provider": "sentence_transformers",
            "model_identifier": "BAAI/bge-m3",
            "model_version": "1.0",
            "endpoint": None,
            "dimension": 1024,
            "max_input_tokens": 8192,
            "batch_size": 16,
            "device": settings.EMBEDDING_DEVICE,
            "normalize_embeddings": True,
            "distance_metric": "cosine",
            "is_cloud": False,
            "is_default": False,
        },
        {
            "name": "intfloat/multilingual-e5-base (Local)",
            "provider": "sentence_transformers",
            "model_identifier": "intfloat/multilingual-e5-base",
            "model_version": "1.0",
            "endpoint": None,
            "dimension": 768,
            "max_input_tokens": 512,
            "batch_size": 32,
            "device": settings.EMBEDDING_DEVICE,
            "normalize_embeddings": True,
            "query_instruction": "query: ",
            "document_instruction": "passage: ",
            "distance_metric": "cosine",
            "is_cloud": False,
            "is_default": False,
        },
        {
            "name": "Local Offline Hash-Projection (Zero-Dependency CPU)",
            "provider": "local_hash",
            "model_identifier": "ragkms-hash-v1",
            "model_version": "1.0",
            "endpoint": None,
            "dimension": 384,
            "max_input_tokens": 8192,
            "batch_size": 64,
            "device": "cpu",
            "normalize_embeddings": True,
            "distance_metric": "cosine",
            "is_cloud": False,
            "is_default": True,
        },
    ]
    for m in default_models:
        exists = db.execute(select(EmbeddingModel).where(EmbeddingModel.name == m["name"])).scalar_one_or_none()
        if not exists:
            fp = compute_embedding_fingerprint(
                provider=m["provider"],
                model_identifier=m["model_identifier"],
                model_version=m["model_version"],
                dimension=m["dimension"],
                normalize=m["normalize_embeddings"],
                query_instruction=m.get("query_instruction"),
                document_instruction=m.get("document_instruction"),
                distance_metric=m["distance_metric"],
            )
            db.add(EmbeddingModel(**m, fingerprint=fp))
            counts["embeddings"] += 1

    # 7. Default System Settings
    default_settings = [
        ("offline_mode", settings.OFFLINE_MODE, "Jalankan aplikasi dalam mode offline/local-first"),
        ("cloud_ai_enabled", settings.CLOUD_AI_ENABLED, "Izinkan pengiriman dokumen ke provider AI cloud (default nonaktif)"),
        ("default_locale", "id", "Bahasa antarmuka default (id | en)"),
        ("quality_gate_min_overall", 70.0, "Skor kualitas minimum (0-100) agar knowledge base lolos quality gate"),
        ("quality_gate_min_document", 60.0, "Skor kualitas dokumen minimum"),
        ("quality_gate_min_chunk", 60.0, "Skor kualitas chunk minimum"),
        ("quality_gate_min_vector", 80.0, "Skor sinkronisasi vector minimum"),
        ("backup_schedule_cron", "0 2 * * *", "Jadwal backup otomatis (cron)"),
        ("max_upload_size_mb", settings.MAX_UPLOAD_SIZE_MB, "Ukuran unggahan maksimum per file (MB)"),
    ]
    for key, val, desc in default_settings:
        exists = db.execute(select(SystemSetting).where(SystemSetting.key == key)).scalar_one_or_none()
        if not exists:
            db.add(SystemSetting(key=key, value_json=val, description=desc, is_secret=False))

    # 8. Default Indonesian Institutional Glossary / Synonym Dictionary (Global)
    default_glossary = [
        ("perda", ["peraturan daerah"], "hukum"),
        ("perwali", ["peraturan walikota"], "hukum"),
        ("perbup", ["peraturan bupati"], "hukum"),
        ("uu", ["undang-undang"], "hukum"),
        ("pp", ["peraturan pemerintah"], "hukum"),
        ("ptsp", ["pelayanan terpadu satu pintu"], "layanan"),
        ("oss", ["online single submission", "perizinan berusaha"], "layanan"),
        ("nib", ["nomor induk berusaha"], "layanan"),
        ("ktp", ["kartu tanda penduduk", "ktp elektronik"], "kependudukan"),
        ("umkm", ["usaha mikro kecil dan menengah", "usaha mikro"], "ekonomi"),
        ("sop", ["standar operasional prosedur"], "operasional"),
        ("sla", ["service level agreement", "batas waktu penyelesaian"], "operasional"),
        ("ukt", ["uang kuliah tunggal"], "akademik"),
        ("krs", ["kartu rencana studi"], "akademik"),
        ("soc", ["security operations center", "keamanan jaringan"], "keamanan"),
        ("rbac", ["role-based access control", "kontrol akses berbasis peran"], "keamanan"),
    ]
    for term, expansions, cat in default_glossary:
        exists = db.execute(
            select(KBGlossaryTerm).where(KBGlossaryTerm.knowledge_base_id.is_(None), KBGlossaryTerm.term == term)
        ).scalar_one_or_none()
        if not exists:
            db.add(KBGlossaryTerm(knowledge_base_id=None, term=term, expansions_json=expansions, category=cat, is_active=True))

    db.commit()
    return counts
