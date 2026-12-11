"""Deterministic synthetic Staten Island & NYC Open Data fixture generator."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


ANCHOR_DATE = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)

BUILDING_PROFILES: list[dict[str, str]] = [
    {
        "bbl": "5005120045",
        "address": "148 Bay Street",
        "landlord": "North Shore Harbor Holdings LLC",
        "borough": "STATEN ISLAND",
        "cd": "SI01",
        "zip": "10301",
    },
    {
        "bbl": "5001880021",
        "address": "742 Castleton Avenue",
        "landlord": "West Brighton Residential Partners LLC",
        "borough": "STATEN ISLAND",
        "cd": "SI01",
        "zip": "10310",
    },
    {
        "bbl": "5006420019",
        "address": "215 Broad Street",
        "landlord": "Stapleton Corridor Realty Corp",
        "borough": "STATEN ISLAND",
        "cd": "SI01",
        "zip": "10304",
    },
    {
        "bbl": "5031120088",
        "address": "1890 Hylan Boulevard",
        "landlord": "Mid-Island Estates Group LLC",
        "borough": "STATEN ISLAND",
        "cd": "SI02",
        "zip": "10305",
    },
    {
        "bbl": "5054210014",
        "address": "4120 Amboy Road",
        "landlord": "Great Kills Commons LLC",
        "borough": "STATEN ISLAND",
        "cd": "SI03",
        "zip": "10308",
    },
    {
        "bbl": "3013780032",
        "address": "945 Utica Avenue",
        "landlord": "Crown Utica Management LLC",
        "borough": "BROOKLYN",
        "cd": "BK17",
        "zip": "11203",
    },
    {
        "bbl": "3035240018",
        "address": "518 Rockaway Avenue",
        "landlord": "Brownsville Equity Properties LLC",
        "borough": "BROOKLYN",
        "cd": "BK16",
        "zip": "11212",
    },
    {
        "bbl": "2022870051",
        "address": "380 East 143rd Street",
        "landlord": "Mott Haven Housing Associates LP",
        "borough": "BRONX",
        "cd": "BX01",
        "zip": "10454",
    },
    {
        "bbl": "4014820029",
        "address": "84-12 Roosevelt Avenue",
        "landlord": "Jackson Heights Terrace LLC",
        "borough": "QUEENS",
        "cd": "QN03",
        "zip": "11372",
    },
    {
        "bbl": "1016450011",
        "address": "2114 Second Avenue",
        "landlord": "East Harlem Residential Trust",
        "borough": "MANHATTAN",
        "cd": "MN11",
        "zip": "10029",
    },
]

TRANSIT_CORRIDORS: list[dict[str, Any]] = [
    {
        "route_id": "S79-SBS",
        "corridor_name": "Hylan Blvd / Verrazzano-Narrows to Bay Ridge 86 St",
        "borough": "STATEN ISLAND",
        "cd": "SI02",
        "scheduled": 10.0,
        "bunch_prob": 0.34,
        "gap_prob": 0.28,
    },
    {
        "route_id": "S74",
        "corridor_name": "Arthur Kill Rd / Richmond Rd to St. George Ferry",
        "borough": "STATEN ISLAND",
        "cd": "SI01",
        "scheduled": 12.0,
        "bunch_prob": 0.29,
        "gap_prob": 0.25,
    },
    {
        "route_id": "S44",
        "corridor_name": "Richmond Ave / Staten Island Mall to St. George",
        "borough": "STATEN ISLAND",
        "cd": "SI01",
        "scheduled": 15.0,
        "bunch_prob": 0.22,
        "gap_prob": 0.20,
    },
    {
        "route_id": "B46-SBS",
        "corridor_name": "Utica Ave Select Bus Service (Kings Plaza - Williamsburg)",
        "borough": "BROOKLYN",
        "cd": "BK17",
        "scheduled": 8.0,
        "bunch_prob": 0.37,
        "gap_prob": 0.31,
    },
    {
        "route_id": "BX12-SBS",
        "corridor_name": "Fordham Rd / Pelham Pkwy Select Bus Service",
        "borough": "BRONX",
        "cd": "BX07",
        "scheduled": 9.0,
        "bunch_prob": 0.31,
        "gap_prob": 0.26,
    },
    {
        "route_id": "Q44-SBS",
        "corridor_name": "Main St / Sutphin Blvd (Jamaica - Flushing - Bronx)",
        "borough": "QUEENS",
        "cd": "QN12",
        "scheduled": 10.0,
        "bunch_prob": 0.24,
        "gap_prob": 0.21,
    },
]

COMPLAINT_TEMPLATES: list[tuple[str, str, str]] = [
    ("HEAT/HOT WATER", "ENTIRE BUILDING", "HPD"),
    ("HEAT/HOT WATER", "APARTMENT ONLY", "HPD"),
    ("Street Flooding", "Catch Basin Clogged/Flooding", "DEP"),
    ("Sanitation Condition", "Missed Collection / Overflowing Litter", "DSNY"),
    ("PLUMBING", "WATER LEAK", "HPD"),
    ("UNSANITARY CONDITION", "MOLD", "HPD"),
]

VIOLATION_CATEGORIES: list[tuple[str, str]] = [
    ("C", "NO HEAT OR HOT WATER"),
    ("C", "LEAD-BASED PAINT HAZARD"),
    ("B", "PERSISTENT WATER LEAK / MOLD"),
    ("B", "BROKEN SELF-CLOSING FIRE DOOR"),
    ("A", "PLASTER / PAINT DEFECT"),
]

SAMPLE_PII_NOTES: list[str] = [
    "Tenant Maria Morales in Apt 4B called from 718-555-0142 (mmorales@example.org) reporting 52F radiator.",
    "Resident David Chen (Unit 2A, phone (917) 555-0198) reported standing water near basement boiler.",
    "Contact: Sofia Patel, Apartment 6C, email spatel.si@example.net, 347-555-0177 — no hot water 3 days.",
    "Boiler pressure valve inspected; super notified. Building BBL 5005120045 requires follow-up.",
    "Catch basin cleared on corner; standing water receded after 45 minutes.",
]


def generate_synthetic_dataset(
    n_service_requests: int = 180,
    n_housing_violations: int = 85,
    n_transit_observations: int = 120,
    seed: int = 20261211,
    anchor: datetime = ANCHOR_DATE,
) -> dict[str, list[dict[str, Any]]]:
    """Generate a realistic, deterministic Staten Island & NYC Open Data dataset."""
    rng = random.Random(seed)
    service_requests: list[dict[str, Any]] = []
    housing_violations: list[dict[str, Any]] = []
    transit_telemetry: list[dict[str, Any]] = []

    # Bias weights toward Staten Island North Shore / Mid-Island and Brooklyn Utica Ave
    building_weights = [22, 16, 14, 12, 6, 15, 10, 12, 8, 7]

    for i in range(n_service_requests):
        bldg = rng.choices(BUILDING_PROFILES, weights=building_weights, k=1)[0]
        ctype, desc, agency = rng.choices(
            COMPLAINT_TEMPLATES, weights=[32, 20, 18, 12, 10, 8], k=1
        )[0]
        # Concentrate 60% of requests in the last 7 days to produce clear surge signals
        days_ago = rng.uniform(0.1, 6.8) if rng.random() < 0.60 else rng.uniform(7.1, 29.5)
        created = anchor - timedelta(days=days_ago)
        is_closed = rng.random() < 0.42
        closed = created + timedelta(hours=rng.uniform(4.0, 96.0)) if is_closed else None
        if closed and closed > anchor:
            closed = anchor - timedelta(minutes=15)

        note = rng.choice(SAMPLE_PII_NOTES)
        rec = {
            "unique_key": f"NYC311-{2026100000 + i}",
            "created_at": created.isoformat(),
            "closed_at": closed.isoformat() if closed else None,
            "agency": agency,
            "complaint_type": ctype,
            "descriptor": desc,
            "borough": bldg["borough"],
            "community_district": bldg["cd"],
            "incident_zip": bldg["zip"],
            "bbl": bldg["bbl"],
            "latitude": round(40.58 + rng.uniform(-0.04, 0.25), 5),
            "longitude": round(-74.09 + rng.uniform(-0.08, 0.22), 5),
            "status": "Closed" if is_closed else "Open",
            "resolution_notes": note,
        }
        service_requests.append(rec)

        # Inject realistic 5% agency-handoff duplicates for dedup testing
        if i % 20 == 0:
            handoff_agency = "DOB" if agency == "HPD" else "DSNY"
            dup = dict(rec)
            dup["agency"] = handoff_agency
            dup["resolution_notes"] = f"{note} Transferred to {handoff_agency} for field verification."
            service_requests.append(dup)

    for j in range(n_housing_violations):
        bldg = rng.choices(BUILDING_PROFILES, weights=building_weights, k=1)[0]
        v_class, category = rng.choices(
            VIOLATION_CATEGORIES, weights=[35, 18, 22, 15, 10], k=1
        )[0]
        days_ago = rng.uniform(0.2, 28.0)
        inspected = anchor - timedelta(days=days_ago)
        status = "Open" if rng.random() < 0.78 else "Closed"
        housing_violations.append(
            {
                "violation_id": f"HPDV-{900000 + j}",
                "bbl": bldg["bbl"],
                "building_address": bldg["address"],
                "landlord_entity": bldg["landlord"],
                "borough": bldg["borough"],
                "community_district": bldg["cd"],
                "incident_zip": bldg["zip"],
                "violation_class": v_class,
                "category": category,
                "inspection_date": inspected.isoformat(),
                "status": status,
                "inspector_notes": rng.choice(SAMPLE_PII_NOTES),
            }
        )

    for k in range(n_transit_observations):
        corridor = TRANSIT_CORRIDORS[k % len(TRANSIT_CORRIDORS)]
        sched = float(corridor["scheduled"])
        roll = rng.random()
        if roll < corridor["bunch_prob"]:
            actual = round(rng.uniform(0.6, max(1.8, sched * 0.24)), 2)
        elif roll < corridor["bunch_prob"] + corridor["gap_prob"]:
            actual = round(rng.uniform(sched * 1.55, sched * 2.6), 2)
        else:
            actual = round(rng.uniform(sched * 0.75, sched * 1.25), 2)

        obs_time = anchor - timedelta(hours=rng.uniform(0.5, 168.0))
        transit_telemetry.append(
            {
                "observation_id": f"MTA-{700000 + k}",
                "observed_at": obs_time.isoformat(),
                "route_id": corridor["route_id"],
                "corridor_name": corridor["corridor_name"],
                "borough": corridor["borough"],
                "community_district": corridor["cd"],
                "scheduled_headway_min": sched,
                "actual_headway_min": actual,
                "passenger_load_pct": round(rng.uniform(25.0, 118.0), 1),
            }
        )

    return {
        "service_requests": service_requests,
        "housing_violations": housing_violations,
        "transit_telemetry": transit_telemetry,
    }


def write_sample_fixture(output_path: Path) -> Path:
    """Materialize the canonical offline NYC/Staten Island fixture JSON file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data = generate_synthetic_dataset()
    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    return output_path
