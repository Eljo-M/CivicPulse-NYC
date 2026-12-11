"""MTA bus corridor headway variance and bunching ratio analytics."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.db.repository import CivicRepository
from app.models import Borough, CorridorReliability


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    lo = int(rank)
    hi = min(lo + 1, len(sorted_values) - 1)
    frac = rank - lo
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * frac


def _grade_corridor(bunching_ratio: float, excess_wait_min: float) -> str:
    if bunching_ratio >= 0.30 or excess_wait_min >= 5.0:
        return "F"
    if bunching_ratio >= 0.22 or excess_wait_min >= 3.5:
        return "D"
    if bunching_ratio >= 0.14 or excess_wait_min >= 2.0:
        return "C"
    if bunching_ratio >= 0.08 or excess_wait_min >= 1.0:
        return "B"
    return "A"


def compute_corridor_reliability(
    repo: CivicRepository,
    borough: str | None = None,
    route_id: str | None = None,
) -> list[CorridorReliability]:
    """Compute MTA bus corridor bunching ratios and excess wait times.

    Calculates average scheduled vs. actual headway, p95 headway gap,
    bunching ratio, and excess wait time (EWT) using the standard transit
    reliability formula: EWT = (mean(h^2) / (2 * mean(h))) - (mean(s) / 2).
    """
    rows = repo.fetch_all_transit_telemetry(borough=borough, route_id=route_id)

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["route_id"]].append(row)

    results: list[CorridorReliability] = []
    for rid, samples in grouped.items():
        first = samples[0]
        scheduled = [float(s["scheduled_headway_min"]) for s in samples]
        actual = sorted(float(s["actual_headway_min"]) for s in samples)
        bunched_count = sum(1 for s in samples if int(s["bunched"]) == 1)

        n = len(samples)
        avg_sched = sum(scheduled) / n
        avg_actual = sum(actual) / n
        p95_actual = _percentile(actual, 95.0)
        bunching_ratio = round(bunched_count / n, 3)

        # Standard Excess Wait Time (minutes) for random passenger arrivals
        mean_sq_actual = sum(h * h for h in actual) / n
        actual_wait = mean_sq_actual / (2.0 * max(avg_actual, 0.1))
        scheduled_wait = avg_sched / 2.0
        excess_wait = round(max(0.0, actual_wait - scheduled_wait), 2)

        results.append(
            CorridorReliability(
                route_id=rid,
                corridor_name=first["corridor_name"],
                borough=Borough(first["borough"]),
                community_district=first["community_district"],
                sample_count=n,
                avg_scheduled_headway_min=round(avg_sched, 2),
                avg_actual_headway_min=round(avg_actual, 2),
                p95_actual_headway_min=round(p95_actual, 2),
                bunching_ratio=bunching_ratio,
                excess_wait_min=excess_wait,
                reliability_grade=_grade_corridor(bunching_ratio, excess_wait),
            )
        )

    results.sort(key=lambda c: (-c.bunching_ratio, -c.excess_wait_min, c.route_id))
    return results
