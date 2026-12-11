"""Pydantic v2 domain and API schemas for CivicPulse-NYC."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Borough(str, Enum):
    """Canonical NYC borough names."""

    STATEN_ISLAND = "STATEN ISLAND"
    BROOKLYN = "BROOKLYN"
    BRONX = "BRONX"
    QUEENS = "QUEENS"
    MANHATTAN = "MANHATTAN"


class Role(str, Enum):
    """RBAC roles for CivicPulse-NYC."""

    PUBLIC_VIEWER = "public_viewer"
    NONPROFIT_CASEWORKER = "nonprofit_caseworker"
    ORG_ADMIN = "org_admin"


class ServiceRequestRecord(BaseModel):
    """Normalized NYC 311 service request."""

    model_config = ConfigDict(extra="ignore")

    unique_key: str = Field(..., min_length=3, max_length=64)
    created_at: datetime
    closed_at: datetime | None = None
    agency: str = Field(..., min_length=2, max_length=32)
    complaint_type: str = Field(..., min_length=2, max_length=120)
    descriptor: str = Field(default="", max_length=255)
    borough: Borough
    community_district: str = Field(..., pattern=r"^(SI|BK|BX|QN|MN)\d{2}$")
    incident_zip: str = Field(..., pattern=r"^\d{5}$")
    bbl: str | None = Field(default=None, pattern=r"^\d{10}$")
    latitude: float | None = Field(default=None, ge=40.45, le=40.95)
    longitude: float | None = Field(default=None, ge=-74.30, le=-73.65)
    status: str = Field(default="Open", max_length=40)
    resolution_notes: str = Field(default="", max_length=2000)
    agency_handoff_count: int = Field(default=0, ge=0)


class HousingViolationRecord(BaseModel):
    """Normalized NYC HPD housing maintenance code violation."""

    model_config = ConfigDict(extra="ignore")

    violation_id: str = Field(..., min_length=3, max_length=64)
    bbl: str = Field(..., pattern=r"^\d{10}$")
    building_address: str = Field(..., min_length=3, max_length=200)
    landlord_entity: str = Field(..., min_length=2, max_length=160)
    borough: Borough
    community_district: str = Field(..., pattern=r"^(SI|BK|BX|QN|MN)\d{2}$")
    incident_zip: str = Field(..., pattern=r"^\d{5}$")
    violation_class: str = Field(..., pattern=r"^[ABC]$")
    category: str = Field(..., min_length=2, max_length=100)
    inspection_date: datetime
    status: str = Field(default="Open", max_length=40)
    inspector_notes: str = Field(default="", max_length=2000)


class TransitTelemetryRecord(BaseModel):
    """Normalized MTA bus corridor headway and bunching observation."""

    model_config = ConfigDict(extra="ignore")

    observation_id: str = Field(..., min_length=3, max_length=64)
    observed_at: datetime
    route_id: str = Field(..., min_length=2, max_length=24)
    corridor_name: str = Field(..., min_length=3, max_length=120)
    borough: Borough
    community_district: str = Field(..., pattern=r"^(SI|BK|BX|QN|MN)\d{2}$")
    scheduled_headway_min: float = Field(..., gt=0, le=120)
    actual_headway_min: float = Field(..., gt=0, le=240)
    bunched: bool = False
    gap_exceeded: bool = False
    passenger_load_pct: float = Field(default=50.0, ge=0.0, le=150.0)


class IngestionSummary(BaseModel):
    """Result summary from an ingestion pipeline run."""

    service_requests_ingested: int = 0
    service_requests_deduplicated: int = 0
    service_requests_rejected: int = 0
    housing_violations_ingested: int = 0
    housing_violations_deduplicated: int = 0
    housing_violations_rejected: int = 0
    transit_records_ingested: int = 0
    transit_records_deduplicated: int = 0
    transit_records_rejected: int = 0
    elapsed_ms: float = 0.0
    rejection_samples: list[str] = Field(default_factory=list)


class DistrictHotspot(BaseModel):
    """Rolling 7-day and 30-day Community District bottleneck hotspot score."""

    borough: Borough
    community_district: str
    district_label: str
    requests_7d: int
    requests_30d: int
    open_heat_water_7d: int
    flooding_sanitation_7d: int
    open_class_c_violations: int
    surge_ratio: float
    hotspot_score: float
    severity_tier: str


class ChronicBuildingCluster(BaseModel):
    """Chronic landlord/building repeat-violation cluster keyed by 10-digit BBL."""

    bbl: str
    building_address: str
    landlord_entity: str
    borough: Borough
    community_district: str
    total_violations: int
    open_violations: int
    class_c_count: int
    related_311_count: int
    risk_score: float
    latest_inspection: datetime | None = None


class CorridorReliability(BaseModel):
    """MTA bus corridor headway variance and bunching summary."""

    route_id: str
    corridor_name: str
    borough: Borough
    community_district: str
    sample_count: int
    avg_scheduled_headway_min: float
    avg_actual_headway_min: float
    p95_actual_headway_min: float
    bunching_ratio: float
    excess_wait_min: float
    reliability_grade: str


class TriageQueueItem(BaseModel):
    """Actionable priority triage item for under-resourced NYC nonprofits."""

    triage_id: str
    category: str
    borough: Borough
    community_district: str
    bbl: str | None = None
    route_id: str | None = None
    priority_score: float
    urgency: str
    summary: str
    recommended_action: str
    supporting_count: int
    created_at: datetime


class PaginatedResponse(BaseModel):
    """Generic paginated API response envelope."""

    items: list[Any]
    total: int
    page: int
    page_size: int
    has_next: bool


class AuthUser(BaseModel):
    """Authenticated principal extracted from a signed JWT."""

    sub: str
    role: Role
    org_id: str = "nyc-public"
    exp: int


class AuditEvent(BaseModel):
    """Structured security audit log record."""

    event_id: int | None = None
    occurred_at: datetime
    actor_sub: str
    actor_role: Role
    action: str
    resource: str
    status_code: int
    redacted_fields_count: int = 0
    details: str = ""
