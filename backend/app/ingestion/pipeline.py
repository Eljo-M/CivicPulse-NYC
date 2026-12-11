"""Ingestion and deterministic deduplication pipeline for NYC Open Data streams."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from app.db.repository import CivicRepository
from app.ingestion.validators import (
    ValidationError,
    normalize_housing_violation,
    normalize_service_request,
    normalize_transit_telemetry,
)
from app.models import (
    HousingViolationRecord,
    IngestionSummary,
    ServiceRequestRecord,
    TransitTelemetryRecord,
)


def _merge_service_request(
    existing: ServiceRequestRecord,
    incoming: ServiceRequestRecord,
) -> ServiceRequestRecord:
    """Merge duplicate 311 unique_key rows caused by NYC agency handoffs.

    NYC 311 frequently emits multiple rows with the same unique_key when a ticket
    is transferred between agencies (for example, HPD -> DOB or DEP -> DSNY).
    """
    handoffs = max(existing.agency_handoff_count, incoming.agency_handoff_count)
    if existing.agency != incoming.agency:
        handoffs += 1

    # Prefer the record with the later closed_at or created_at timestamp
    existing_ts = existing.closed_at or existing.created_at
    incoming_ts = incoming.closed_at or incoming.created_at
    primary, secondary = (
        (incoming, existing) if incoming_ts >= existing_ts else (existing, incoming)
    )

    notes = (
        primary.resolution_notes
        if len(primary.resolution_notes) >= len(secondary.resolution_notes)
        else secondary.resolution_notes
    )

    return primary.model_copy(
        update={
            "closed_at": primary.closed_at or secondary.closed_at,
            "bbl": primary.bbl or secondary.bbl,
            "latitude": primary.latitude if primary.latitude is not None else secondary.latitude,
            "longitude": primary.longitude if primary.longitude is not None else secondary.longitude,
            "resolution_notes": notes,
            "agency_handoff_count": handoffs,
        }
    )


class IngestionPipeline:
    """Validates, deduplicates, and persists NYC 311, HPD, and MTA datasets."""

    def __init__(self, repository: CivicRepository) -> None:
        self.repository = repository

    def ingest_payload(self, payload: dict[str, Any]) -> IngestionSummary:
        """Ingest a structured bundle containing 311, HPD, and MTA record lists."""
        started = time.perf_counter()
        summary = IngestionSummary()
        rejections: list[str] = []

        # 1. NYC 311 Service Requests with agency-handoff deduplication
        sr_by_key: dict[str, ServiceRequestRecord] = {}
        for idx, raw in enumerate(payload.get("service_requests", []) or []):
            try:
                rec = normalize_service_request(raw)
            except (ValidationError, PydanticValidationError, ValueError) as exc:
                summary.service_requests_rejected += 1
                if len(rejections) < 10:
                    rejections.append(f"service_requests[{idx}]: {exc}")
                continue
            if rec.unique_key in sr_by_key:
                summary.service_requests_deduplicated += 1
                sr_by_key[rec.unique_key] = _merge_service_request(
                    sr_by_key[rec.unique_key], rec
                )
            else:
                sr_by_key[rec.unique_key] = rec

        sr_records = list(sr_by_key.values())
        summary.service_requests_ingested = self.repository.upsert_service_requests(sr_records)

        # 2. NYC HPD Housing Violations
        hv_by_id: dict[str, HousingViolationRecord] = {}
        for idx, raw in enumerate(payload.get("housing_violations", []) or []):
            try:
                rec = normalize_housing_violation(raw)
            except (ValidationError, PydanticValidationError, ValueError) as exc:
                summary.housing_violations_rejected += 1
                if len(rejections) < 10:
                    rejections.append(f"housing_violations[{idx}]: {exc}")
                continue
            if rec.violation_id in hv_by_id:
                summary.housing_violations_deduplicated += 1
                prev = hv_by_id[rec.violation_id]
                if rec.inspection_date >= prev.inspection_date:
                    hv_by_id[rec.violation_id] = rec
            else:
                hv_by_id[rec.violation_id] = rec

        hv_records = list(hv_by_id.values())
        summary.housing_violations_ingested = self.repository.upsert_housing_violations(hv_records)

        # 3. MTA Bus Headway & Bunching Telemetry
        tt_by_id: dict[str, TransitTelemetryRecord] = {}
        for idx, raw in enumerate(payload.get("transit_telemetry", []) or []):
            try:
                rec = normalize_transit_telemetry(raw)
            except (ValidationError, PydanticValidationError, ValueError) as exc:
                summary.transit_records_rejected += 1
                if len(rejections) < 10:
                    rejections.append(f"transit_telemetry[{idx}]: {exc}")
                continue
            if rec.observation_id in tt_by_id:
                summary.transit_records_deduplicated += 1
            tt_by_id[rec.observation_id] = rec

        tt_records = list(tt_by_id.values())
        summary.transit_records_ingested = self.repository.upsert_transit_telemetry(tt_records)

        summary.elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        summary.rejection_samples = rejections
        return summary

    def ingest_file(self, path: Path) -> IngestionSummary:
        """Load a JSON fixture file from disk and run the ingestion pipeline."""
        with path.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        return self.ingest_payload(payload)
