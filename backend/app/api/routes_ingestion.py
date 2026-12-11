"""Admin ingestion and audit log inspection endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.db.repository import CivicRepository
from app.ingestion.pipeline import IngestionPipeline
from app.models import AuthUser, IngestionSummary, PaginatedResponse
from app.security.audit import AuditLogger
from app.security.rbac import Permission, require_permission

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def _get_repo(request: Request) -> CivicRepository:
    return request.app.state.repository


def _get_audit(request: Request) -> AuditLogger:
    return request.app.state.audit_logger


@router.post("/ingest", response_model=IngestionSummary, status_code=status.HTTP_200_OK)
def ingest_open_data_batch(
    payload: dict[str, Any],
    user: AuthUser = Depends(require_permission(Permission.INGEST_OPEN_DATA)),
    repo: CivicRepository = Depends(_get_repo),
    audit: AuditLogger = Depends(_get_audit),
) -> IngestionSummary:
    """Ingest a batch of NYC 311, HPD, and MTA Open Data records (Org Admin only)."""
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ingestion payload must be a JSON object",
        )
    pipeline = IngestionPipeline(repo)
    summary = pipeline.ingest_payload(payload)
    audit.log(
        actor=user,
        action="INGEST_BATCH",
        resource="/api/v1/admin/ingest",
        status_code=200,
        details=(
            f"311={summary.service_requests_ingested} "
            f"hpd={summary.housing_violations_ingested} "
            f"mta={summary.transit_records_ingested}"
        ),
    )
    return summary


@router.get("/audit-logs", response_model=PaginatedResponse)
def get_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user: AuthUser = Depends(require_permission(Permission.READ_AUDIT_LOGS)),
    repo: CivicRepository = Depends(_get_repo),
) -> PaginatedResponse:
    """Return paginated security audit trail (Org Admin only)."""
    _ = user
    offset = (page - 1) * page_size
    events, total = repo.list_audit_events(limit=page_size, offset=offset)
    return PaginatedResponse(
        items=[e.model_dump(mode="json") for e in events],
        total=total,
        page=page,
        page_size=page_size,
        has_next=(offset + len(events)) < total,
    )
