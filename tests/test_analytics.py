"""Tests for hotspot, chronic building, MTA bunching, and triage analytics."""

from __future__ import annotations

from datetime import datetime, timezone

from app.analytics.hotspots import compute_district_hotspots
from app.analytics.housing import compute_chronic_building_clusters
from app.analytics.transit import compute_corridor_reliability
from app.analytics.triage import build_nonprofit_triage_queue
from app.db.repository import CivicRepository
from app.ingestion.pipeline import IngestionPipeline


def test_district_hotspot_surge_scoring(seeded_repo: CivicRepository) -> None:
    hotspots = compute_district_hotspots(seeded_repo, borough="STATEN ISLAND")
    assert len(hotspots) >= 1
    # Results must be sorted descending by hotspot_score
    scores = [h.hotspot_score for h in hotspots]
    assert scores == sorted(scores, reverse=True)
    assert all(0.0 <= s <= 100.0 for s in scores)
    assert hotspots[0].community_district in {"SI01", "SI02", "SI03"}


def test_chronic_building_clustering_links_311_and_hpd_by_bbl(repo: CivicRepository) -> None:
    payload = {
        "service_requests": [
            {
                "unique_key": f"NYC311-LINK-{i}",
                "created_at": "2026-12-10T10:00:00Z",
                "agency": "HPD",
                "complaint_type": "HEAT/HOT WATER",
                "borough": "STATEN ISLAND",
                "community_district": "SI01",
                "incident_zip": "10301",
                "bbl": "5005120045",
                "status": "Open",
            }
            for i in range(4)
        ],
        "housing_violations": [
            {
                "violation_id": f"HPDV-CL-{i}",
                "bbl": "5005120045",
                "building_address": "148 Bay Street",
                "landlord_entity": "North Shore Harbor Holdings LLC",
                "borough": "STATEN ISLAND",
                "community_district": "SI01",
                "incident_zip": "10301",
                "violation_class": "C" if i < 2 else "B",
                "category": "NO HEAT OR HOT WATER",
                "inspection_date": "2026-12-10T09:00:00Z",
                "status": "Open",
            }
            for i in range(3)
        ],
    }
    IngestionPipeline(repo).ingest_payload(payload)
    clusters = compute_chronic_building_clusters(repo, borough="STATEN ISLAND", min_violations=2)
    assert len(clusters) == 1
    c = clusters[0]
    assert c.bbl == "5005120045"
    assert c.total_violations == 3
    assert c.class_c_count == 2
    assert c.related_311_count == 4
    assert c.risk_score > 40.0


def test_mta_corridor_bunching_ratio_and_excess_wait(repo: CivicRepository) -> None:
    """Verify exact bunching ratio and excess wait time on S79-SBS synthetic headways."""
    headways = [1.5, 1.8, 22.0, 18.0, 10.0, 9.5, 10.5, 2.0, 21.0, 10.0]
    payload = {
        "transit_telemetry": [
            {
                "observation_id": f"MTA-S79-{i}",
                "observed_at": "2026-12-10T08:00:00Z",
                "route_id": "S79-SBS",
                "corridor_name": "Hylan Blvd / Verrazzano-Narrows to Bay Ridge 86 St",
                "borough": "STATEN ISLAND",
                "community_district": "SI02",
                "scheduled_headway_min": 10.0,
                "actual_headway_min": h,
            }
            for i, h in enumerate(headways)
        ]
    }
    IngestionPipeline(repo).ingest_payload(payload)
    corridors = compute_corridor_reliability(repo, route_id="S79-SBS")
    assert len(corridors) == 1
    s79 = corridors[0]
    assert s79.sample_count == 10
    # 3 observations <= 2.5 min (1.5, 1.8, 2.0) -> 0.30 bunching ratio
    assert s79.bunching_ratio == 0.3
    assert s79.p95_actual_headway_min >= 21.0
    assert s79.excess_wait_min > 2.0
    assert s79.reliability_grade == "F"


def test_nonprofit_triage_queue_merges_and_prioritizes_all_domains(
    seeded_repo: CivicRepository,
) -> None:
    anchor = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
    queue = build_nonprofit_triage_queue(seeded_repo, limit=15, as_of=anchor)
    assert len(queue) > 0
    scores = [item.priority_score for item in queue]
    assert scores == sorted(scores, reverse=True)
    categories = {item.category for item in queue}
    assert "HOUSING_ENFORCEMENT" in categories
