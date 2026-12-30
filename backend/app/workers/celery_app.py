"""Celery Application, Background Worker Tasks & Celery Beat Scheduled Jobs (Backup + Reconciliation)."""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "rag_kms_worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    task_time_limit=1800,
    task_soft_time_limit=1500,
    task_routes={
        "ragkms.run_document_pipeline": {"queue": "documents"},
        "ragkms.reindex_kb": {"queue": "indexing"},
        "ragkms.scheduled_backup": {"queue": "maintenance"},
        "ragkms.reconcile_all_kbs": {"queue": "maintenance"},
    },
    beat_schedule={
        "daily-verified-backup": {
            "task": "ragkms.scheduled_backup",
            "schedule": crontab(hour=2, minute=0),
        },
        "nightly-vector-reconciliation": {
            "task": "ragkms.reconcile_all_kbs",
            "schedule": crontab(hour=3, minute=30),
        },
    },
)


@celery_app.task(
    name="ragkms.run_document_pipeline",
    bind=True,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def run_document_pipeline_task(self, job_id: str, start_stage: int = 1, end_stage: int = 24) -> dict:
    from app.pipeline.engine import execute_pipeline_job

    return execute_pipeline_job(job_id, start_stage=start_stage, end_stage=end_stage)


@celery_app.task(name="ragkms.reindex_kb", bind=True)
def reindex_kb_task(self, kb_id: str, force_reembed: bool = False) -> dict:
    from app.core import database as db_mod
    from app.models.knowledge_base import KnowledgeBase
    from app.services.indexing import reindex_knowledge_base

    db = db_mod.SessionLocal()
    try:
        kb = db.get(KnowledgeBase, kb_id)
        if not kb:
            return {"error": f"KB '{kb_id}' not found"}
        return reindex_knowledge_base(db, kb, force_reembed=force_reembed)
    finally:
        db.close()


@celery_app.task(name="ragkms.scheduled_backup", bind=True)
def scheduled_backup_task(self) -> dict:
    from app.core import database as db_mod
    from app.services.backup import create_backup, verify_backup

    db = db_mod.SessionLocal()
    try:
        manifest = create_backup(db, label="scheduled")
        verification = verify_backup(manifest["backup_id"])
        return {"backup_id": manifest["backup_id"], "verified": verification["verified"]}
    finally:
        db.close()


@celery_app.task(name="ragkms.reconcile_all_kbs", bind=True)
def reconcile_all_kbs_task(self) -> dict:
    from sqlalchemy import select

    from app.core import database as db_mod
    from app.models.knowledge_base import KnowledgeBase
    from app.services.indexing import reconcile_knowledge_base_vectors

    db = db_mod.SessionLocal()
    try:
        kbs = db.execute(select(KnowledgeBase).where(KnowledgeBase.is_deleted.is_(False))).scalars().all()
        summary = []
        for kb in kbs:
            try:
                res = reconcile_knowledge_base_vectors(db, kb, fix_orphans=True)
                summary.append({"kb_id": kb.id, "consistent": res.get("is_consistent")})
            except Exception as exc:
                summary.append({"kb_id": kb.id, "error": str(exc)})
        return {"checked_kbs": len(summary), "results": summary}
    finally:
        db.close()
