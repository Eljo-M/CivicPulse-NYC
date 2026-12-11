"""Analytics, housing cluster, transit reliability, and triage REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.analytics.hotspots import compute_district_hotspots
from app.analytics.housing import compute_chronic_building_clusters
from app.analytics.transit import compute_corridor_reliability
from app.analytics.triage import build_nonprofit_triage_queue
from app.db.repository import CivicRepository
from app.models import (
    AuthUser,
    ChronicBuildingCluster,
    CorridorReliability,
    DistrictHotspot,
    PaginatedResponse,
    TriageQueueItem,
)
from app.security.auth import get_optional_user
from app.security.pii_redactor import sanitize_records
from app.security.rbac import Permission, require_permission

router = APIRouter(prefix="/api/v1", tags=["analytics"])


def _get_repo(request: Request) -> CivicRepository:
    return request.app.state.repository


@router.get("/hotspots", response_model=list[DistrictHotspot])
def get_district_hotspots(
    borough: str | None = Query(default=None, description="Optional NYC borough filter"),
    _user: AuthUser = Depends(get_optional_user),
    repo: CivicRepository = Depends(_get_repo),
) -> list[DistrictHotspot]:
    """Return rolling 7-day / 30-day Community District bottleneck hotspot scores."""
    return compute_district_hotspots(repo, borough=borough)


@router.get("/housing/chronic-buildings", response_model=list[ChronicBuildingCluster])
def get_chronic_buildings(
    borough: str | None = Query(default=None, description="Optional NYC borough filter"),
    min_violations: int = Query(default=2, ge=1, le=50),
    _user: AuthUser = Depends(get_optional_user),
    repo: CivicRepository = Depends(_get_repo),
) -> list[ChronicBuildingCluster]:
    """Return chronic landlord/building repeat-violation clusters keyed by 10-digit BBL."""
    return compute_chronic_building_clusters(
        repo,
        borough=borough,
        min_violations=min_violations,
    )


@router.get("/transit/corridors", response_model=list[CorridorReliability])
def get_transit_corridors(
    borough: str | None = Query(default=None, description="Optional NYC borough filter"),
    route_id: str | None = Query(default=None, description="Optional MTA route ID (e.g. S79-SBS)"),
    _user: AuthUser = Depends(get_optional_user),
    repo: CivicRepository = Depends(_get_repo),
) -> list[CorridorReliability]:
    """Return MTA bus corridor headway variance and bunching ratio metrics."""
    return compute_corridor_reliability(repo, borough=borough, route_id=route_id)


@router.get("/service-requests", response_model=PaginatedResponse)
def list_service_requests(
    borough: str | None = Query(default=None),
    community_district: str | None = Query(default=None),
    complaint_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=250),
    _user: AuthUser = Depends(get_optional_user),
    repo: CivicRepository = Depends(_get_repo),
) -> PaginatedResponse:
    """List paginated, PII-redacted NYC 311 service requests."""
    offset = (page - 1) * page_size
    rows, total = repo.list_service_requests(
        borough=borough,
        community_district=community_district,
        complaint_type=complaint_type,
        limit=page_size,
        offset=offset,
    )
    sanitized, _ = sanitize_records(rows)
    return PaginatedResponse(
        items=sanitized,
        total=total,
        page=page,
        page_size=page_size,
        has_next=(offset + len(sanitized)) < total,
    )


@router.get("/triage/queue", response_model=list[TriageQueueItem])
def get_triage_queue(
    borough: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    user: AuthUser = Depends(require_permission(Permission.READ_TRIAGE_QUEUE)),
    repo: CivicRepository = Depends(_get_repo),
) -> list[TriageQueueItem]:
    """Return prioritized nonprofit intake triage queue (Caseworker or Org Admin only)."""
    request_count = limit
    items = build_nonprofit_triage_queue(repo, borough=borough, limit=request_count)
    _ = user
    return items
