"""Chronic landlord and building repeat-violation clustering keyed by 10-digit BBL."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from app.db.repository import CivicRepository
from app.models import Borough, ChronicBuildingCluster


def _parse_dt(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def compute_chronic_building_clusters(
    repo: CivicRepository,
    borough: str | None = None,
    min_violations: int = 2,
) -> list[ChronicBuildingCluster]:
    """Identify repeat-violation residential buildings and landlords by BBL.

    Cross-joins HPD violations with 311 heat/water/plumbing complaints sharing
    the same 10-digit Borough-Block-Lot (BBL) so tenant legal-aid nonprofits
    can prioritize systemic housing enforcement cases.
    """
    hv_rows = repo.fetch_all_housing_violations(borough=borough)
    sr_rows = repo.fetch_all_service_requests(borough=borough)

    sr_count_by_bbl: dict[str, int] = defaultdict(int)
    for sr in sr_rows:
        bbl = sr.get("bbl")
        if bbl:
            sr_count_by_bbl[bbl] += 1

    grouped: dict[str, dict[str, Any]] = {}
    for row in hv_rows:
        bbl = row["bbl"]
        insp_dt = _parse_dt(row["inspection_date"])
        if bbl not in grouped:
            grouped[bbl] = {
                "bbl": bbl,
                "building_address": row["building_address"],
                "landlord_entity": row["landlord_entity"],
                "borough": Borough(row["borough"]),
                "community_district": row["community_district"],
                "total_violations": 0,
                "open_violations": 0,
                "class_c_count": 0,
                "latest_inspection": insp_dt,
            }
        g = grouped[bbl]
        g["total_violations"] += 1
        if row["status"].upper() != "CLOSED":
            g["open_violations"] += 1
        if row["violation_class"] == "C":
            g["class_c_count"] += 1
        if insp_dt > g["latest_inspection"]:
            g["latest_inspection"] = insp_dt

    clusters: list[ChronicBuildingCluster] = []
    for bbl, g in grouped.items():
        if g["total_violations"] < min_violations:
            continue
        related_311 = sr_count_by_bbl.get(bbl, 0)
        risk = min(
            100.0,
            round(
                g["open_violations"] * 7.5
                + g["class_c_count"] * 10.0
                + related_311 * 1.8,
                1,
            ),
        )
        clusters.append(
            ChronicBuildingCluster(
                bbl=bbl,
                building_address=g["building_address"],
                landlord_entity=g["landlord_entity"],
                borough=g["borough"],
                community_district=g["community_district"],
                total_violations=g["total_violations"],
                open_violations=g["open_violations"],
                class_c_count=g["class_c_count"],
                related_311_count=related_311,
                risk_score=risk,
                latest_inspection=g["latest_inspection"],
            )
        )

    clusters.sort(key=lambda c: (-c.risk_score, -c.class_c_count, c.bbl))
    return clusters
