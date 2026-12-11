"""PII-redacted CSV and JSON report export endpoints with RBAC and audit logging."""

from __future__ import annotations

import csv
import io
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from app.db.repository import CivicRepository
from app.models import AuthUser
from app.security.audit import AuditLogger
from app.security.pii_redactor import sanitize_records
from app.security.rbac import Permission, require_permission

router = APIRouter(prefix="/api/v1/exports", tags=["exports"])


def _get_repo(request: Request) -> CivicRepository:
    return request.app.state.repository


def _get_audit(request: Request) -> AuditLogger:
    return request.app.state.audit_logger


def _rows_to_csv(rows: list[dict[str, object]]) -> str:
    if not rows:
        return ""
    buf = io.StringIO()
    fieldnames = list(rows[0].keys())
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


@router.get("/nonprofit-report")
def export_sanitized_nonprofit_report(
    dataset: Literal["service_requests", "housing_violations"] = Query(
        default="service_requests",
        description="Dataset to export after automated PII redaction",
    ),
    export_format: Literal["json", "csv"] = Query(
        default="json",
        alias="format",
        description="Output format: json or csv",
    ),
    borough: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
    user: AuthUser = Depends(require_permission(Permission.EXPORT_SANITIZED_REPORTS)),
    repo: CivicRepository = Depends(_get_repo),
    audit: AuditLogger = Depends(_get_audit),
):
    """Export PII-redacted 311 or HPD records for nonprofit casework (Caseworker/Admin)."""
    if dataset == "service_requests":
        rows, total = repo.list_service_requests(borough=borough, limit=limit, offset=0)
    else:
        rows, total = repo.list_housing_violations(borough=borough, limit=limit, offset=0)

    sanitized_rows, redacted_count = sanitize_records(rows)
    audit.log(
        actor=user,
        action=f"EXPORT_{export_format.upper()}",
        resource=f"/api/v1/exports/nonprofit-report?dataset={dataset}",
        status_code=200,
        redacted_fields_count=redacted_count,
        details=f"exported={len(sanitized_rows)} total={total} borough={borough or 'ALL'}",
    )

    if export_format == "csv":
        csv_body = _rows_to_csv(sanitized_rows)
        return PlainTextResponse(
            content=csv_body,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="civicpulse_{dataset}_sanitized.csv"',
                "X-CivicPulse-Redactions": str(redacted_count),
            },
        )

    return JSONResponse(
        content={
            "dataset": dataset,
            "borough_filter": borough,
            "exported_count": len(sanitized_rows),
            "total_available": total,
            "redactions_applied": redacted_count,
            "records": sanitized_rows,
        },
        headers={"X-CivicPulse-Redactions": str(redacted_count)},
    )
