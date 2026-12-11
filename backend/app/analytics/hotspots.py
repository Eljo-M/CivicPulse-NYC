"""Rolling 7-day and 30-day Community District bottleneck hotspot analytics."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from app.db.repository import CivicRepository
from app.ingestion.validators import COMMUNITY_DISTRICT_LABELS
from app.models import Borough, DistrictHotspot


def _parse_dt(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _severity_from_score(score: float) -> str:
    if score >= 75.0:
        return "CRITICAL"
    if score >= 50.0:
        return "HIGH"
    if score >= 25.0:
        return "MODERATE"
    return "LOW"


def compute_district_hotspots(
    repo: CivicRepository,
    borough: str | None = None,
    as_of: datetime | None = None,
) -> list[DistrictHotspot]:
    """Compute rolling 7d/30d hotspot scores per NYC Community District.

    Combines 7-day surge ratio (7d daily rate vs 30d daily baseline), open
    heat/hot water urgency, street flooding/sanitation backlog, and open HPD
    Class C immediately hazardous violations.
    """
    sr_rows = repo.fetch_all_service_requests(borough=borough)
    hv_rows = repo.fetch_all_housing_violations(borough=borough)

    if as_of is None:
        all_dates = [_parse_dt(r["created_at"]) for r in sr_rows]
        as_of = max(all_dates) if all_dates else datetime.now(timezone.utc)
    elif as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=timezone.utc)

    cutoff_7d = as_of - timedelta(days=7)
    cutoff_30d = as_of - timedelta(days=30)

    stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "borough": None,
            "req_7d": 0,
            "req_30d": 0,
            "open_heat_7d": 0,
            "flood_san_7d": 0,
            "open_class_c": 0,
        }
    )

    for row in sr_rows:
        created = _parse_dt(row["created_at"])
        if created < cutoff_30d or created > as_of + timedelta(minutes=5):
            continue
        cd = row["community_district"]
        bucket = stats[cd]
        bucket["borough"] = Borough(row["borough"])
        bucket["req_30d"] += 1
        if created >= cutoff_7d:
            bucket["req_7d"] += 1
            ctype = row["complaint_type"].upper()
            status = row["status"].upper()
            if "HEAT" in ctype or "HOT WATER" in ctype:
                if status != "CLOSED":
                    bucket["open_heat_7d"] += 1
            elif "FLOOD" in ctype or "SANITATION" in ctype:
                bucket["flood_san_7d"] += 1

    for row in hv_rows:
        cd = row["community_district"]
        bucket = stats[cd]
        if bucket["borough"] is None:
            bucket["borough"] = Borough(row["borough"])
        if row["violation_class"] == "C" and row["status"].upper() != "CLOSED":
            bucket["open_class_c"] += 1

    results: list[DistrictHotspot] = []
    for cd, s in stats.items():
        if s["borough"] is None:
            continue
        rate_7d = s["req_7d"] / 7.0
        rate_30d = max(s["req_30d"] / 30.0, 0.05)
        surge_ratio = round(rate_7d / rate_30d, 2)

        raw_score = (
            min(s["req_7d"] * 1.4, 30.0)
            + min(s["open_heat_7d"] * 3.5, 25.0)
            + min(s["flood_san_7d"] * 2.0, 15.0)
            + min(s["open_class_c"] * 2.5, 20.0)
            + min(max(surge_ratio - 1.0, 0.0) * 10.0, 10.0)
        )
        hotspot_score = round(min(raw_score, 100.0), 1)
        results.append(
            DistrictHotspot(
                borough=s["borough"],
                community_district=cd,
                district_label=COMMUNITY_DISTRICT_LABELS.get(cd, cd),
                requests_7d=s["req_7d"],
                requests_30d=s["req_30d"],
                open_heat_water_7d=s["open_heat_7d"],
                flooding_sanitation_7d=s["flood_san_7d"],
                open_class_c_violations=s["open_class_c"],
                surge_ratio=surge_ratio,
                hotspot_score=hotspot_score,
                severity_tier=_severity_from_score(hotspot_score),
            )
        )

    results.sort(key=lambda item: (-item.hotspot_score, -item.requests_7d, item.community_district))
    return results
