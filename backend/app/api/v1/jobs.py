"""Processing Center: Job Queue, 24-Stage Inspection, Pause/Resume/Cancel/Retry, SSE Stream & Telemetry."""

import asyncio
import json
import shutil
from collections.abc import AsyncGenerator
from typing import Any

import psutil
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.core import database as db_mod
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import AuthContext, enforce_kb_permission, get_auth_context
from app.models.documents import Document
from app.models.pipeline import ProcessingArtifact, ProcessingJob, ProcessingLog, ProcessingStage
from app.pipeline.engine import dispatch_pipeline_job

router = APIRouter(prefix="/jobs", tags=["Processing Center"])


class PriorityRequest(BaseModel):
    priority: int = Field(ge=1, le=10)


class RetryStageRequest(BaseModel):
    run_sync: bool = False


def _serialize_job(db: Session, job: ProcessingJob, include_details: bool = False) -> dict[str, Any]:
    doc = db.get(Document, job.document_id) if job.document_id else None
    data: dict[str, Any] = {
        "id": job.id,
        "knowledge_base_id": job.knowledge_base_id,
        "document_id": job.document_id,
        "document_version_id": job.document_version_id,
        "document_title": doc.title if doc else None,
        "filename": doc.filename if doc else None,
        "job_type": job.job_type,
        "mode": job.mode,
        "status": job.status,
        "priority": job.priority,
        "current_stage_number": job.current_stage_number,
        "current_stage_name": job.current_stage_name,
        "progress_percent": job.progress_percent,
        "is_paused": job.is_paused,
        "is_cancelled": job.is_cancelled,
        "retry_count": job.retry_count,
        "error_detail": job.error_detail,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "duration_ms": job.duration_ms,
        "created_at": job.created_at.isoformat() if job.created_at else None,
    }
    if include_details:
        stages = db.execute(
            select(ProcessingStage).where(ProcessingStage.job_id == job.id).order_by(ProcessingStage.stage_number.asc())
        ).scalars().all()
        logs = db.execute(
            select(ProcessingLog).where(ProcessingLog.job_id == job.id).order_by(ProcessingLog.created_at.asc())
        ).scalars().all()
        artifacts = db.execute(
            select(ProcessingArtifact).where(ProcessingArtifact.job_id == job.id)
        ).scalars().all()
        data["config_snapshot"] = job.config_snapshot_json
        data["stages"] = [
            {
                "id": s.id,
                "stage_number": s.stage_number,
                "stage_key": s.stage_key,
                "stage_name": s.stage_name,
                "status": s.status,
                "progress_percent": s.progress_percent,
                "is_checkpoint": s.is_checkpoint,
                "retry_count": s.retry_count,
                "warnings": s.warnings_json,
                "error_detail": s.error_detail,
                "metrics": s.metrics_json,
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "finished_at": s.finished_at.isoformat() if s.finished_at else None,
                "duration_ms": s.duration_ms,
            }
            for s in stages
        ]
        data["logs"] = [
            {
                "id": lg.id,
                "stage_number": lg.stage_number,
                "level": lg.level,
                "message": lg.message,
                "details": lg.details_json,
                "created_at": lg.created_at.isoformat() if lg.created_at else None,
            }
            for lg in logs
        ]
        data["artifacts"] = [
            {
                "id": a.id,
                "direction": a.direction,
                "artifact_type": a.artifact_type,
                "storage_key": a.storage_key,
                "content_hash": a.content_hash,
                "size_bytes": a.size_bytes,
            }
            for a in artifacts
        ]
    return data


def _system_telemetry() -> dict[str, Any]:
    mem = psutil.virtual_memory()
    disk = shutil.disk_usage(".")
    settings = get_settings()
    gpu_info: dict[str, Any] = {"available": False, "detail": "CPU fallback mode (no NVIDIA GPU detected on host)"}
    if shutil.which("nvidia-smi"):
        gpu_info = {"available": True, "detail": "NVIDIA GPU detected"}
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.05),
        "cpu_cores": psutil.cpu_count(logical=True),
        "ram_used_gb": round(mem.used / (1024**3), 2),
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "ram_percent": mem.percent,
        "disk_used_gb": round(disk.used / (1024**3), 2),
        "disk_total_gb": round(disk.total / (1024**3), 2),
        "disk_percent": round((disk.used / max(disk.total, 1)) * 100, 1),
        "gpu": gpu_info,
        "worker_mode": settings.TASK_RUNNER_MODE,
        "worker_concurrency": settings.CELERY_WORKER_CONCURRENCY,
    }


@router.get("")
def list_jobs(
    knowledge_base_id: str | None = None,
    status_filter: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if knowledge_base_id:
        enforce_kb_permission(db, auth, knowledge_base_id, "read")
    stmt = select(ProcessingJob)
    if knowledge_base_id:
        stmt = stmt.where(ProcessingJob.knowledge_base_id == knowledge_base_id)
    if status_filter:
        stmt = stmt.where(ProcessingJob.status == status_filter)
    jobs = db.execute(stmt.order_by(ProcessingJob.created_at.desc()).limit(limit)).scalars().all()

    all_jobs = db.execute(select(ProcessingJob)).scalars().all()
    summary = {
        "total": len(all_jobs),
        "queued": sum(1 for j in all_jobs if j.status == "QUEUED"),
        "running": sum(1 for j in all_jobs if j.status == "PROCESSING"),
        "review_required": sum(1 for j in all_jobs if j.status in {"REVIEW_REQUIRED", "READY_FOR_APPROVAL"}),
        "successful": sum(1 for j in all_jobs if j.status == "COMPLETED"),
        "failed": sum(1 for j in all_jobs if j.status == "FAILED"),
        "cancelled": sum(1 for j in all_jobs if j.status == "CANCELLED"),
    }
    return {
        "summary": summary,
        "telemetry": _system_telemetry(),
        "items": [_serialize_job(db, j, include_details=False) for j in jobs],
    }


@router.get("/dead-letter")
def list_dead_letter_jobs(
    limit: int = Query(default=50, ge=1, le=200),
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Dead-letter / failed job registry for inspection and bulk retry."""
    failed = db.execute(
        select(ProcessingJob)
        .where(ProcessingJob.status == "FAILED")
        .order_by(ProcessingJob.updated_at.desc())
        .limit(limit)
    ).scalars().all()
    return [_serialize_job(db, j, include_details=False) for j in failed]


@router.post("/dead-letter/retry-all")
def retry_all_dead_letter_jobs(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    failed = db.execute(select(ProcessingJob).where(ProcessingJob.status == "FAILED")).scalars().all()
    retried = 0
    for job in failed:
        try:
            enforce_kb_permission(db, auth, job.knowledge_base_id, "edit")
        except HTTPException:
            continue
        job.is_cancelled = False
        job.is_paused = False
        job.retry_count += 1
        start_from = max(1, job.current_stage_number or 1)
        db.commit()
        dispatch_pipeline_job(job.id, start_stage=start_from, run_sync=False)
        retried += 1
    return {"retried_count": retried}


@router.get("/{job_id}")
def get_job(
    job_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Processing job not found")
    enforce_kb_permission(db, auth, job.knowledge_base_id, "read")
    return _serialize_job(db, job, include_details=True)


@router.get("/{job_id}/stream")
async def stream_job_progress(
    job_id: str,
    auth: AuthContext = Depends(get_auth_context),
) -> EventSourceResponse:
    async def event_generator() -> AsyncGenerator[dict[str, str], None]:
        for _ in range(120):
            db = db_mod.SessionLocal()
            try:
                job = db.get(ProcessingJob, job_id)
                if not job:
                    yield {"event": "error", "data": json.dumps({"error": "Job not found"})}
                    break
                payload = _serialize_job(db, job, include_details=True)
                yield {"event": "progress", "data": json.dumps(payload)}
                if job.status in {"COMPLETED", "FAILED", "CANCELLED", "REVIEW_REQUIRED", "READY_FOR_APPROVAL"}:
                    break
            finally:
                db.close()
            await asyncio.sleep(1.0)

    return EventSourceResponse(event_generator())


@router.post("/{job_id}/pause")
def pause_job(job_id: str, auth: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    enforce_kb_permission(db, auth, job.knowledge_base_id, "edit")
    job.is_paused = True
    db.commit()
    return {"job_id": job.id, "is_paused": True, "status": job.status}


@router.post("/{job_id}/resume")
def resume_job(
    job_id: str,
    run_sync: bool = False,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    enforce_kb_permission(db, auth, job.knowledge_base_id, "edit")
    job.is_paused = False
    job.is_cancelled = False
    start_from = max(1, (job.current_stage_number or 1) + (1 if job.status == "REVIEW_REQUIRED" else 0))
    db.commit()
    res = dispatch_pipeline_job(job.id, start_stage=min(start_from, 24), run_sync=run_sync)
    return {"job_id": job.id, "resumed_from_stage": start_from, "result": res}


@router.post("/{job_id}/cancel")
def cancel_job(job_id: str, auth: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    enforce_kb_permission(db, auth, job.knowledge_base_id, "edit")
    job.is_cancelled = True
    job.status = "CANCELLED"
    db.commit()
    return {"job_id": job.id, "status": "CANCELLED"}


@router.post("/{job_id}/retry")
def retry_job(
    job_id: str,
    run_sync: bool = False,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    enforce_kb_permission(db, auth, job.knowledge_base_id, "edit")
    job.is_cancelled = False
    job.is_paused = False
    job.retry_count += 1
    start_from = max(1, job.current_stage_number or 1)
    db.commit()
    res = dispatch_pipeline_job(job.id, start_stage=start_from, run_sync=run_sync)
    return {"job_id": job.id, "restarted_from_stage": start_from, "result": res}


@router.post("/{job_id}/stages/{stage_number}/retry")
def retry_specific_stage(
    job_id: str,
    stage_number: int,
    payload: RetryStageRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    enforce_kb_permission(db, auth, job.knowledge_base_id, "edit")
    if stage_number < 1 or stage_number > 24:
        raise HTTPException(status_code=400, detail="stage_number must be between 1 and 24")
    st = db.execute(
        select(ProcessingStage).where(ProcessingStage.job_id == job.id, ProcessingStage.stage_number == stage_number)
    ).scalar_one_or_none()
    if st:
        st.retry_count += 1
        st.status = "PENDING"
        st.error_detail = None
    job.is_cancelled = False
    job.is_paused = False
    db.commit()
    res = dispatch_pipeline_job(job.id, start_stage=stage_number, run_sync=payload.run_sync)
    return {"job_id": job.id, "stage_number": stage_number, "result": res}


@router.post("/{job_id}/priority")
def update_job_priority(
    job_id: str,
    payload: PriorityRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    enforce_kb_permission(db, auth, job.knowledge_base_id, "edit")
    job.priority = payload.priority
    db.commit()
    return {"job_id": job.id, "priority": job.priority}
