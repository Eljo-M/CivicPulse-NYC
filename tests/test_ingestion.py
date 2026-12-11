"""Tests for NYC Open Data ingestion, normalization, deduplication, and quarantine."""

from __future__ import annotations

from app.db.repository import CivicRepository
from app.ingestion.pipeline import IngestionPipeline
from app.ingestion.validators import (
    ValidationError,
    normalize_bbl,
    normalize_borough,
    normalize_community_district,
    normalize_zip,
)
from app.models import Borough
import pytest


def test_staten_island_zip_and_community_board_reconciliation() -> None:
    """Reconcile Staten Island ZIP/CB mismatches and numeric/text CB encodings."""
    assert normalize_borough("Richmond") == Borough.STATEN_ISLAND
    assert normalize_borough("Unspecified", incident_zip="10301") == Borough.STATEN_ISLAND
    assert normalize_zip("10304-1234") == "10304"

    # Standard NYC Open Data formats
    assert normalize_community_district("01 STATEN ISLAND", Borough.STATEN_ISLAND, "10301") == "SI01"
    assert normalize_community_district("502", Borough.STATEN_ISLAND, "10305") == "SI02"

    # Cross-borough mismatch or Unspecified falls back to canonical ZIP mapping
    assert normalize_community_district("Unspecified STATEN ISLAND", Borough.STATEN_ISLAND, "10308") == "SI03"
    assert normalize_community_district("BK10", Borough.STATEN_ISLAND, "10304") == "SI01"


def test_bbl_validation_accepts_10_digit_and_rejects_malformed() -> None:
    assert normalize_bbl("5005120045") == "5005120045"
    assert normalize_bbl("5-00512-0045") == "5005120045"
    assert normalize_bbl("") is None
    with pytest.raises(ValidationError):
        normalize_bbl("9999999999")  # Borough digit must be 1-5
    with pytest.raises(ValidationError):
        normalize_bbl("500512")


def test_311_agency_handoff_deduplication(repo: CivicRepository) -> None:
    """Duplicate 311 unique_keys across agency handoffs merge deterministically."""
    payload = {
        "service_requests": [
            {
                "unique_key": "NYC311-555001",
                "created_at": "2026-12-09T10:00:00Z",
                "agency": "HPD",
                "complaint_type": "HEAT/HOT WATER",
                "descriptor": "ENTIRE BUILDING",
                "borough": "STATEN ISLAND",
                "community_board": "01 STATEN ISLAND",
                "incident_zip": "10301",
                "bbl": "5005120045",
                "status": "Open",
                "resolution_notes": "Initial intake.",
            },
            {
                "unique_key": "NYC311-555001",
                "created_at": "2026-12-09T10:00:00Z",
                "closed_at": "2026-12-10T15:30:00Z",
                "agency": "DOB",
                "complaint_type": "HEAT/HOT WATER",
                "descriptor": "ENTIRE BUILDING",
                "borough": "STATEN ISLAND",
                "community_board": "01 STATEN ISLAND",
                "incident_zip": "10301",
                "bbl": "5005120045",
                "status": "Closed",
                "resolution_notes": "Transferred to DOB boiler unit; temporary heat restored.",
            },
        ]
    }
    summary = IngestionPipeline(repo).ingest_payload(payload)
    assert summary.service_requests_ingested == 1
    assert summary.service_requests_deduplicated == 1
    assert summary.service_requests_rejected == 0

    rows, total = repo.list_service_requests(borough="STATEN ISLAND")
    assert total == 1
    assert rows[0]["agency"] == "DOB"
    assert rows[0]["status"] == "Closed"
    assert rows[0]["agency_handoff_count"] == 1
    assert "boiler unit" in rows[0]["resolution_notes"]


def test_malformed_open_data_rows_are_quarantined_without_crashing(repo: CivicRepository) -> None:
    """Malformed rows are rejected cleanly while valid sibling rows ingest normally."""
    payload = {
        "service_requests": [
            {"unique_key": "X", "borough": "STATEN ISLAND"},  # Too short + missing fields
            {
                "unique_key": "NYC311-BAD-TIME",
                "created_at": "2026-12-10T12:00:00Z",
                "closed_at": "2026-12-09T12:00:00Z",  # closed before created
                "agency": "HPD",
                "complaint_type": "HEAT/HOT WATER",
                "borough": "STATEN ISLAND",
                "incident_zip": "10301",
            },
            {
                "unique_key": "NYC311-GOOD-001",
                "created_at": "2026-12-10T12:00:00Z",
                "agency": "DEP",
                "complaint_type": "Street Flooding",
                "borough": "STATEN ISLAND",
                "incident_zip": "10305",
            },
        ],
        "housing_violations": [
            {
                "violation_id": "HPDV-BAD-CLASS",
                "bbl": "5005120045",
                "building_address": "148 Bay Street",
                "landlord_entity": "North Shore Holdings",
                "borough": "STATEN ISLAND",
                "incident_zip": "10301",
                "violation_class": "Z",  # Invalid class
                "category": "NO HEAT",
                "inspection_date": "2026-12-10T09:00:00Z",
            }
        ],
        "transit_telemetry": [
            {
                "observation_id": "MTA-BAD-HEADWAY",
                "observed_at": "2026-12-10T08:00:00Z",
                "route_id": "S79-SBS",
                "corridor_name": "Hylan Blvd",
                "borough": "STATEN ISLAND",
                "scheduled_headway_min": 0,  # Invalid non-positive headway
                "actual_headway_min": 12,
            }
        ],
    }

    summary = IngestionPipeline(repo).ingest_payload(payload)
    assert summary.service_requests_ingested == 1
    assert summary.service_requests_rejected == 2
    assert summary.housing_violations_rejected == 1
    assert summary.transit_records_rejected == 1
    assert len(summary.rejection_samples) == 4
