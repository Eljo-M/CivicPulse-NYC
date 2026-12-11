"""FastAPI application factory, health/metrics endpoints, and startup seeding."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_analytics import router as analytics_router
from app.api.routes_exports import router as exports_router
from app.api.routes_ingestion import router as ingestion_router
from app.config import Settings, get_settings
from app.db.database import DatabaseManager
from app.db.repository import CivicRepository
from app.ingestion.pipeline import IngestionPipeline
from app.security.audit import AuditLogger


def create_app(
    settings: Settings | None = None,
    db_path: Path | str | None = None,
    seed_sample_data: bool = True,
) -> FastAPI:
    """Create and configure the CivicPulse-NYC FastAPI application."""
    cfg = settings or get_settings()
    resolved_db = db_path if db_path is not None else cfg.sqlite_path
    db_manager = DatabaseManager(resolved_db)
    repository = CivicRepository(db_manager)
    audit_logger = AuditLogger(repository, enabled=cfg.enable_audit_log)
    started_at = time.monotonic()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if seed_sample_data and cfg.sample_fixture_path.exists():
            counts = repository.get_table_counts()
            if counts["service_requests"] == 0:
                IngestionPipeline(repository).ingest_file(cfg.sample_fixture_path)
        yield
        db_manager.close()

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Staten Island & NYC Nonprofit 311, Housing & Transit Bottleneck Tracker. "
            "Provides rolling Community District hotspot analytics, chronic BBL "
            "repeat-violation clustering, MTA bus corridor bunching metrics, and "
            "RBAC-protected PII-redacted nonprofit exports."
        ),
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.db = db_manager
    app.state.repository = repository
    app.state.audit_logger = audit_logger
    app.state.request_count = 0

    app.dependency_overrides[get_settings] = lambda: cfg

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def track_request_metrics(request: Request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        app.state.request_count += 1
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
        return response

    @app.get("/health", tags=["system"])
    def health_check() -> dict[str, Any]:
        counts = repository.get_table_counts()
        return {
            "status": "ok",
            "service": cfg.app_name,
            "version": cfg.app_version,
            "uptime_seconds": round(time.monotonic() - started_at, 2),
            "records": counts,
        }

    @app.get("/metrics", tags=["system"])
    def service_metrics() -> dict[str, Any]:
        counts = repository.get_table_counts()
        return {
            "uptime_seconds": round(time.monotonic() - started_at, 2),
            "http_requests_total": app.state.request_count,
            "table_rows": counts,
        }

    app.include_router(analytics_router)
    app.include_router(ingestion_router)
    app.include_router(exports_router)
    return app


app = create_app()
