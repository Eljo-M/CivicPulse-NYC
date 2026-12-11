"""Priority triage queue generator for under-resourced NYC nonprofits."""

from __future__ import annotations

from datetime import datetime, timezone

from app.analytics.hotspots import compute_district_hotspots
from app.analytics.housing import compute_chronic_building_clusters
from app.analytics.transit import compute_corridor_reliability
from app.db.repository import CivicRepository
from app.models import TriageQueueItem


def _urgency_band(score: float) -> str:
    if score >= 80.0:
        return "IMMEDIATE"
    if score >= 60.0:
        return "HIGH"
    if score >= 40.0:
        return "ELEVATED"
    return "MONITOR"


def build_nonprofit_triage_queue(
    repo: CivicRepository,
    borough: str | None = None,
    limit: int = 25,
    as_of: datetime | None = None,
) -> list[TriageQueueItem]:
    """Synthesize a unified priority triage queue across 311, HPD, and MTA bottlenecks."""
    now = as_of or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    items: list[TriageQueueItem] = []

    # 1. Chronic buildings with open Class C violations (tenant legal aid priority)
    for cluster in compute_chronic_building_clusters(repo, borough=borough, min_violations=2):
        if cluster.open_violations == 0:
            continue
        score = min(100.0, round(cluster.risk_score + (8.0 if cluster.class_c_count >= 2 else 0.0), 1))
        items.append(
            TriageQueueItem(
                triage_id=f"TRIAGE-BBL-{cluster.bbl}",
                category="HOUSING_ENFORCEMENT",
                borough=cluster.borough,
                community_district=cluster.community_district,
                bbl=cluster.bbl,
                priority_score=score,
                urgency=_urgency_band(score),
                summary=(
                    f"{cluster.building_address} ({cluster.landlord_entity}): "
                    f"{cluster.open_violations} open HPD violations ({cluster.class_c_count} Class C) "
                    f"and {cluster.related_311_count} linked 311 complaints."
                ),
                recommended_action=(
                    "Assign housing caseworker for tenant outreach and HP Action packet prep "
                    f"referencing BBL {cluster.bbl}."
                ),
                supporting_count=cluster.open_violations + cluster.related_311_count,
                created_at=cluster.latest_inspection or now,
            )
        )

    # 2. Community District 311 surge hotspots
    for hotspot in compute_district_hotspots(repo, borough=borough, as_of=now):
        if hotspot.hotspot_score < 35.0:
            continue
        items.append(
            TriageQueueItem(
                triage_id=f"TRIAGE-CD-{hotspot.community_district}",
                category="DISTRICT_SURGE",
                borough=hotspot.borough,
                community_district=hotspot.community_district,
                priority_score=hotspot.hotspot_score,
                urgency=_urgency_band(hotspot.hotspot_score),
                summary=(
                    f"{hotspot.district_label}: {hotspot.requests_7d} 311 requests in 7d "
                    f"({hotspot.surge_ratio:.2f}x 30d rate), {hotspot.open_heat_water_7d} open heat/water."
                ),
                recommended_action=(
                    "Coordinate rapid canvassing with local mutual-aid partners and escalate "
                    f"open heat/flooding tickets with {hotspot.community_district} District Manager."
                ),
                supporting_count=hotspot.requests_7d,
                created_at=now,
            )
        )

    # 3. Severe MTA bus corridor bunching & gaps
    for corridor in compute_corridor_reliability(repo, borough=borough):
        if corridor.reliability_grade not in {"D", "F"}:
            continue
        transit_score = min(
            95.0,
            round(corridor.bunching_ratio * 150.0 + corridor.excess_wait_min * 6.5, 1),
        )
        items.append(
            TriageQueueItem(
                triage_id=f"TRIAGE-MTA-{corridor.route_id}",
                category="TRANSIT_BOTTLENECK",
                borough=corridor.borough,
                community_district=corridor.community_district,
                route_id=corridor.route_id,
                priority_score=transit_score,
                urgency=_urgency_band(transit_score),
                summary=(
                    f"Route {corridor.route_id} ({corridor.corridor_name}): "
                    f"{corridor.bunching_ratio * 100:.1f}% bunching ratio, "
                    f"p95 headway {corridor.p95_actual_headway_min:.1f} min "
                    f"(+{corridor.excess_wait_min:.1f} min excess wait)."
                ),
                recommended_action=(
                    "Package corridor headway telemetry for MTA Bus Time advocacy brief "
                    "and notify senior/clinic shuttle coordinators."
                ),
                supporting_count=corridor.sample_count,
                created_at=now,
            )
        )

    items.sort(key=lambda item: (-item.priority_score, -item.supporting_count, item.triage_id))
    return items[:limit]
