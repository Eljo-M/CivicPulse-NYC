"""NYC Open Data validation, borough/ZIP/CD normalization, and BBL verification."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from app.models import (
    Borough,
    HousingViolationRecord,
    ServiceRequestRecord,
    TransitTelemetryRecord,
)


BOROUGH_ALIASES: dict[str, Borough] = {
    "STATEN ISLAND": Borough.STATEN_ISLAND,
    "STATEN_ISLAND": Borough.STATEN_ISLAND,
    "SI": Borough.STATEN_ISLAND,
    "RICHMOND": Borough.STATEN_ISLAND,
    "BROOKLYN": Borough.BROOKLYN,
    "BK": Borough.BROOKLYN,
    "KINGS": Borough.BROOKLYN,
    "BRONX": Borough.BRONX,
    "THE BRONX": Borough.BRONX,
    "BX": Borough.BRONX,
    "QUEENS": Borough.QUEENS,
    "QN": Borough.QUEENS,
    "MANHATTAN": Borough.MANHATTAN,
    "MN": Borough.MANHATTAN,
    "NEW YORK": Borough.MANHATTAN,
}

BOROUGH_CODE_PREFIX: dict[Borough, str] = {
    Borough.MANHATTAN: "MN",
    Borough.BRONX: "BX",
    Borough.BROOKLYN: "BK",
    Borough.QUEENS: "QN",
    Borough.STATEN_ISLAND: "SI",
}

NUMERIC_BORO_TO_PREFIX: dict[str, str] = {
    "1": "MN",
    "2": "BX",
    "3": "BK",
    "4": "QN",
    "5": "SI",
}

# Canonical NYC ZIP -> Community District fallback mapping, with full Staten Island coverage
ZIP_TO_COMMUNITY_DISTRICT: dict[str, tuple[Borough, str]] = {
    # Staten Island North Shore (SI01)
    "10301": (Borough.STATEN_ISLAND, "SI01"),
    "10302": (Borough.STATEN_ISLAND, "SI01"),
    "10303": (Borough.STATEN_ISLAND, "SI01"),
    "10304": (Borough.STATEN_ISLAND, "SI01"),
    "10310": (Borough.STATEN_ISLAND, "SI01"),
    # Staten Island Mid-Island (SI02)
    "10305": (Borough.STATEN_ISLAND, "SI02"),
    "10306": (Borough.STATEN_ISLAND, "SI02"),
    "10314": (Borough.STATEN_ISLAND, "SI02"),
    # Staten Island South Shore (SI03)
    "10307": (Borough.STATEN_ISLAND, "SI03"),
    "10308": (Borough.STATEN_ISLAND, "SI03"),
    "10309": (Borough.STATEN_ISLAND, "SI03"),
    "10312": (Borough.STATEN_ISLAND, "SI03"),
    # Brooklyn corridors (Bay Ridge, Crown Heights, Brownsville, East Flatbush)
    "11209": (Borough.BROOKLYN, "BK10"),
    "11220": (Borough.BROOKLYN, "BK07"),
    "11213": (Borough.BROOKLYN, "BK08"),
    "11212": (Borough.BROOKLYN, "BK16"),
    "11203": (Borough.BROOKLYN, "BK17"),
    "11226": (Borough.BROOKLYN, "BK14"),
    # Bronx corridors (Mott Haven, Hunts Point, Fordham)
    "10454": (Borough.BRONX, "BX01"),
    "10455": (Borough.BRONX, "BX01"),
    "10459": (Borough.BRONX, "BX02"),
    "10458": (Borough.BRONX, "BX07"),
    # Queens corridors (Jackson Heights, Jamaica, Far Rockaway)
    "11372": (Borough.QUEENS, "QN03"),
    "11432": (Borough.QUEENS, "QN12"),
    "11691": (Borough.QUEENS, "QN14"),
    # Manhattan corridors (East Harlem, Washington Heights, Lower East Side)
    "10029": (Borough.MANHATTAN, "MN11"),
    "10033": (Borough.MANHATTAN, "MN12"),
    "10002": (Borough.MANHATTAN, "MN03"),
}

COMMUNITY_DISTRICT_LABELS: dict[str, str] = {
    "SI01": "Staten Island CB 1 (North Shore / St. George / Stapleton)",
    "SI02": "Staten Island CB 2 (Mid-Island / New Dorp / Willowbrook)",
    "SI03": "Staten Island CB 3 (South Shore / Tottenville / Great Kills)",
    "BK07": "Brooklyn CB 7 (Sunset Park / Windsor Terrace)",
    "BK08": "Brooklyn CB 8 (Crown Heights North / Prospect Heights)",
    "BK10": "Brooklyn CB 10 (Bay Ridge / Dyker Heights)",
    "BK14": "Brooklyn CB 14 (Flatbush / Midwood)",
    "BK16": "Brooklyn CB 16 (Brownsville / Ocean Hill)",
    "BK17": "Brooklyn CB 17 (East Flatbush)",
    "BX01": "Bronx CB 1 (Mott Haven / Melrose)",
    "BX02": "Bronx CB 2 (Hunts Point / Longwood)",
    "BX07": "Bronx CB 7 (Fordham / Kingsbridge)",
    "QN03": "Queens CB 3 (Jackson Heights / East Elmhurst)",
    "QN12": "Queens CB 12 (Jamaica / St. Albans)",
    "QN14": "Queens CB 14 (Far Rockaway / Rockaway Peninsula)",
    "MN03": "Manhattan CB 3 (Lower East Side / Chinatown)",
    "MN11": "Manhattan CB 11 (East Harlem)",
    "MN12": "Manhattan CB 12 (Washington Heights / Inwood)",
}

_CD_CANONICAL_RE = re.compile(r"^(SI|BK|BX|QN|MN)(\d{2})$")
_CD_OPEN_DATA_RE = re.compile(r"^(\d{1,2})\s+([A-Z\s]+)$")
_CD_NUMERIC_RE = re.compile(r"^([1-5])(\d{2})$")
_BBL_RE = re.compile(r"^[1-5]\d{9}$")
_ZIP_RE = re.compile(r"^\d{5}$")


class ValidationError(ValueError):
    """Raised when a raw NYC Open Data record fails schema normalization."""


def normalize_borough(raw: Any, incident_zip: str | None = None) -> Borough:
    """Normalize borough names or infer from NYC ZIP when missing/unspecified."""
    if raw is not None:
        cleaned = str(raw).strip().upper()
        if cleaned in BOROUGH_ALIASES:
            return BOROUGH_ALIASES[cleaned]
    if incident_zip and incident_zip in ZIP_TO_COMMUNITY_DISTRICT:
        return ZIP_TO_COMMUNITY_DISTRICT[incident_zip][0]
    raise ValidationError(f"Unrecognized borough: {raw!r}")


def normalize_zip(raw: Any) -> str:
    """Normalize 5-digit or ZIP+4 codes into a 5-digit string."""
    if raw is None:
        raise ValidationError("Missing incident_zip")
    digits = re.sub(r"\D", "", str(raw).strip())
    if len(digits) >= 5:
        zip5 = digits[:5]
        if _ZIP_RE.match(zip5):
            return zip5
    raise ValidationError(f"Invalid NYC ZIP code: {raw!r}")


def normalize_bbl(raw: Any) -> str | None:
    """Validate and normalize a 10-digit NYC Borough-Block-Lot (BBL) identifier."""
    if raw is None or str(raw).strip() == "":
        return None
    digits = re.sub(r"\D", "", str(raw).strip())
    if _BBL_RE.match(digits):
        return digits
    raise ValidationError(f"Invalid 10-digit BBL: {raw!r}")


def normalize_community_district(
    raw_cd: Any,
    borough: Borough,
    incident_zip: str,
) -> str:
    """Reconcile NYC 311/HPD community board strings against canonical ZIP/CD boundaries.

    Handles formats such as 'SI01', '01 STATEN ISLAND', '501', or 'Unspecified STATEN ISLAND'.
    When raw_cd is missing, unspecified, or has a cross-borough mismatch (common on Staten
    Island ZIP borders like 10304/10305), falls back cleanly to the ZIP-to-CD lookup.
    """
    expected_prefix = BOROUGH_CODE_PREFIX[borough]

    if raw_cd is not None:
        text = str(raw_cd).strip().upper()
        if _CD_CANONICAL_RE.match(text):
            if text.startswith(expected_prefix):
                return text
        m_num = _CD_NUMERIC_RE.match(text)
        if m_num:
            prefix = NUMERIC_BORO_TO_PREFIX.get(m_num.group(1))
            cd_num = int(m_num.group(2))
            if prefix == expected_prefix and 1 <= cd_num <= 18:
                return f"{prefix}{cd_num:02d}"
        m_text = _CD_OPEN_DATA_RE.match(text)
        if m_text:
            cd_num = int(m_text.group(1))
            boro_str = m_text.group(2).strip()
            parsed_boro = BOROUGH_ALIASES.get(boro_str)
            if parsed_boro == borough and 1 <= cd_num <= 18:
                return f"{expected_prefix}{cd_num:02d}"

    zip_match = ZIP_TO_COMMUNITY_DISTRICT.get(incident_zip)
    if zip_match is not None and zip_match[0] == borough:
        return zip_match[1]

    # Last-resort deterministic fallback for valid NYC boroughs outside the curated ZIP list
    return f"{expected_prefix}01"


def parse_timestamp(raw: Any, field_name: str = "timestamp") -> datetime:
    """Parse ISO-8601 or NYC Open Data timestamp strings into timezone-aware UTC datetimes."""
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if raw is None or not str(raw).strip():
        raise ValidationError(f"Missing {field_name}")
    text = str(raw).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(f"Invalid {field_name}: {raw!r}") from exc
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def normalize_service_request(raw: dict[str, Any]) -> ServiceRequestRecord:
    """Validate and normalize a raw NYC 311 service request row."""
    if not isinstance(raw, dict):
        raise ValidationError("Service request row must be a JSON object")

    unique_key = str(raw.get("unique_key", "")).strip()
    if len(unique_key) < 3:
        raise ValidationError("Missing or too-short unique_key")

    incident_zip = normalize_zip(raw.get("incident_zip"))
    borough = normalize_borough(raw.get("borough"), incident_zip=incident_zip)
    cd = normalize_community_district(
        raw.get("community_district") or raw.get("community_board"),
        borough=borough,
        incident_zip=incident_zip,
    )
    created_at = parse_timestamp(raw.get("created_at") or raw.get("created_date"), "created_at")
    closed_raw = raw.get("closed_at") or raw.get("closed_date")
    closed_at = parse_timestamp(closed_raw, "closed_at") if closed_raw else None
    if closed_at is not None and closed_at < created_at:
        raise ValidationError("closed_at cannot precede created_at")

    complaint_type = str(raw.get("complaint_type", "")).strip()
    if len(complaint_type) < 2:
        raise ValidationError("Missing complaint_type")

    agency = str(raw.get("agency", "311")).strip().upper()
    bbl = normalize_bbl(raw.get("bbl"))

    lat = raw.get("latitude")
    lon = raw.get("longitude")
    lat_val = float(lat) if lat is not None and str(lat).strip() != "" else None
    lon_val = float(lon) if lon is not None and str(lon).strip() != "" else None

    return ServiceRequestRecord(
        unique_key=unique_key,
        created_at=created_at,
        closed_at=closed_at,
        agency=agency,
        complaint_type=complaint_type,
        descriptor=str(raw.get("descriptor", "") or "").strip(),
        borough=borough,
        community_district=cd,
        incident_zip=incident_zip,
        bbl=bbl,
        latitude=lat_val,
        longitude=lon_val,
        status=str(raw.get("status", "Open") or "Open").strip(),
        resolution_notes=str(raw.get("resolution_notes", "") or "").strip(),
        agency_handoff_count=int(raw.get("agency_handoff_count", 0) or 0),
    )


def normalize_housing_violation(raw: dict[str, Any]) -> HousingViolationRecord:
    """Validate and normalize a raw NYC HPD housing violation row."""
    if not isinstance(raw, dict):
        raise ValidationError("Housing violation row must be a JSON object")

    violation_id = str(raw.get("violation_id", "")).strip()
    if len(violation_id) < 3:
        raise ValidationError("Missing or too-short violation_id")

    bbl = normalize_bbl(raw.get("bbl"))
    if bbl is None:
        raise ValidationError("Housing violation requires a valid 10-digit BBL")

    incident_zip = normalize_zip(raw.get("incident_zip"))
    borough = normalize_borough(raw.get("borough"), incident_zip=incident_zip)
    cd = normalize_community_district(
        raw.get("community_district") or raw.get("community_board"),
        borough=borough,
        incident_zip=incident_zip,
    )

    v_class = str(raw.get("violation_class", "")).strip().upper()
    if v_class not in {"A", "B", "C"}:
        raise ValidationError(f"Invalid HPD violation_class: {v_class!r}")

    inspection_date = parse_timestamp(raw.get("inspection_date"), "inspection_date")
    building_address = str(raw.get("building_address", "")).strip()
    landlord_entity = str(raw.get("landlord_entity", "")).strip()
    category = str(raw.get("category", "")).strip()
    if not building_address or not landlord_entity or not category:
        raise ValidationError("Missing required housing violation fields")

    return HousingViolationRecord(
        violation_id=violation_id,
        bbl=bbl,
        building_address=building_address,
        landlord_entity=landlord_entity,
        borough=borough,
        community_district=cd,
        incident_zip=incident_zip,
        violation_class=v_class,
        category=category,
        inspection_date=inspection_date,
        status=str(raw.get("status", "Open") or "Open").strip(),
        inspector_notes=str(raw.get("inspector_notes", "") or "").strip(),
    )


def normalize_transit_telemetry(raw: dict[str, Any]) -> TransitTelemetryRecord:
    """Validate and normalize a raw MTA bus headway/bunching telemetry row."""
    if not isinstance(raw, dict):
        raise ValidationError("Transit telemetry row must be a JSON object")

    observation_id = str(raw.get("observation_id", "")).strip()
    if len(observation_id) < 3:
        raise ValidationError("Missing or too-short observation_id")

    observed_at = parse_timestamp(raw.get("observed_at"), "observed_at")
    route_id = str(raw.get("route_id", "")).strip().upper()
    corridor_name = str(raw.get("corridor_name", "")).strip()
    if len(route_id) < 2 or len(corridor_name) < 3:
        raise ValidationError("Missing route_id or corridor_name")

    borough = normalize_borough(raw.get("borough"))
    cd = normalize_community_district(
        raw.get("community_district"),
        borough=borough,
        incident_zip=str(raw.get("incident_zip", "") or ""),
    )

    try:
        scheduled = float(raw["scheduled_headway_min"])
        actual = float(raw["actual_headway_min"])
        load_pct = float(raw.get("passenger_load_pct", 50.0))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValidationError("Invalid numeric headway or load fields") from exc

    if scheduled <= 0 or actual <= 0:
        raise ValidationError("Headway values must be strictly positive")

    # MTA standard bunching definition: actual headway <= 25% of scheduled (or <= 2.0 min)
    bunched = bool(raw.get("bunched")) or (actual <= max(2.0, scheduled * 0.25))
    gap_exceeded = bool(raw.get("gap_exceeded")) or (actual >= scheduled * 1.5)

    return TransitTelemetryRecord(
        observation_id=observation_id,
        observed_at=observed_at,
        route_id=route_id,
        corridor_name=corridor_name,
        borough=borough,
        community_district=cd,
        scheduled_headway_min=round(scheduled, 2),
        actual_headway_min=round(actual, 2),
        bunched=bunched,
        gap_exceeded=gap_exceeded,
        passenger_load_pct=round(min(max(load_pct, 0.0), 150.0), 1),
    )
