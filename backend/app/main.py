"""FastAPI Application Entrypoint for RAG Knowledge Management System (RAG-KMS)."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401
from app.api.v1 import (
    auth_users,
    documents,
    jobs,
    knowledge_bases,
    manuals,
    metadata_models_vectors,
    retrieval_quality_gov,
    review_chunks,
)
from app.core import database as db_mod
from app.core.config import get_settings
from app.core.database import Base
from app.services.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    settings.ensure_local_dirs()
    # Ensure schema exists if running fresh local dev without manual migration first
    Base.metadata.create_all(bind=db_mod.engine)
    db = db_mod.SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Platform produksi pengelolaan & pengolahan dokumen menjadi Knowledge Base terstruktur "
            "dan terindeks pada Vector Database (Qdrant) untuk konsumsi aplikasi RAG & LLM eksternal."
        ),
        openapi_url="/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api_prefix = "/api/v1"
    app.include_router(auth_users.router, prefix=api_prefix)
    app.include_router(knowledge_bases.router, prefix=api_prefix)
    app.include_router(documents.router, prefix=api_prefix)
    app.include_router(review_chunks.router, prefix=api_prefix)
    app.include_router(jobs.router, prefix=api_prefix)
    app.include_router(metadata_models_vectors.router, prefix=api_prefix)
    app.include_router(retrieval_quality_gov.router, prefix=api_prefix)
    app.include_router(manuals.router, prefix=api_prefix)

    @app.get("/")
    def root() -> dict[str, str]:
        return {
            "service": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs": "/docs",
            "health": "/api/v1/system/health",
        }

    return app


app = create_app()
