"""Executable performance benchmark for CivicPulse-NYC ingestion, PII redaction, and analytics."""

from __future__ import annotations

import json
import platform
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.analytics.hotspots import compute_district_hotspots
from app.analytics.housing import compute_chronic_building_clusters
from app.analytics.transit import compute_corridor_reliability
from app.analytics.triage import build_nonprofit_triage_queue
from app.db.database import DatabaseManager
from app.db.repository import CivicRepository
from app.ingestion.fixtures import generate_synthetic_dataset
from app.ingestion.pipeline import IngestionPipeline
from app.security.pii_redactor import sanitize_records


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return ordered[lo] + (ordered[hi] - ordered[lo]) * frac


def _measure_latency_ms(fn: Callable[[], Any], iterations: int = 25) -> dict[str, float]:
    # Warm up once
    fn()
    samples_ms: list[float] = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        fn()
        samples_ms.append((time.perf_counter() - t0) * 1000.0)
    return {
        "iterations": iterations,
        "p50_ms": round(_percentile(samples_ms, 50.0), 3),
        "p95_ms": round(_percentile(samples_ms, 95.0), 3),
        "mean_ms": round(statistics.mean(samples_ms), 3),
    }


def benchmark_ingestion(total_target: int, db_path: Path) -> dict[str, Any]:
    """Generate and ingest total_target NYC 311/HPD/MTA records into SQLite."""
    n_sr = int(total_target * 0.55)
    n_hv = int(total_target * 0.25)
    n_tt = total_target - n_sr - n_hv
    payload = generate_synthetic_dataset(
        n_service_requests=n_sr,
        n_housing_violations=n_hv,
        n_transit_observations=n_tt,
        seed=20261211,
    )
    raw_count = (
        len(payload["service_requests"])
        + len(payload["housing_violations"])
        + len(payload["transit_telemetry"])
    )

    db = DatabaseManager(db_path)
    repo = CivicRepository(db)
    pipeline = IngestionPipeline(repo)

    t0 = time.perf_counter()
    summary = pipeline.ingest_payload(payload)
    elapsed_sec = time.perf_counter() - t0
    ingested_total = (
        summary.service_requests_ingested
        + summary.housing_violations_ingested
        + summary.transit_records_ingested
    )
    db.close()

    return {
        "target_records": total_target,
        "raw_input_records": raw_count,
        "unique_records_ingested": ingested_total,
        "deduplicated_records": (
            summary.service_requests_deduplicated
            + summary.housing_violations_deduplicated
            + summary.transit_records_deduplicated
        ),
        "elapsed_seconds": round(elapsed_sec, 4),
        "throughput_records_per_sec": round(raw_count / max(elapsed_sec, 1e-6), 1),
    }


def benchmark_pii_redaction(sample_size: int = 10000) -> dict[str, Any]:
    """Measure automated PII redaction latency across realistic 311 resolution notes."""
    dataset = generate_synthetic_dataset(
        n_service_requests=sample_size,
        n_housing_violations=0,
        n_transit_observations=0,
        seed=20261211,
    )
    rows = dataset["service_requests"][:sample_size]

    t0 = time.perf_counter()
    _, total_redactions = sanitize_records(rows)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    # Per-record latency distribution on 2,000 records
    per_rec_us: list[float] = []
    for rec in rows[:2000]:
        s0 = time.perf_counter()
        sanitize_records([rec])
        per_rec_us.append((time.perf_counter() - s0) * 1_000_000.0)

    return {
        "records_scanned": len(rows),
        "total_redactions_applied": total_redactions,
        "batch_elapsed_ms": round(elapsed_ms, 2),
        "throughput_records_per_sec": round(len(rows) / max(elapsed_ms / 1000.0, 1e-6), 1),
        "per_record_p50_us": round(_percentile(per_rec_us, 50.0), 2),
        "per_record_p95_us": round(_percentile(per_rec_us, 95.0), 2),
    }


def benchmark_analytics(db_path: Path) -> dict[str, Any]:
    """Measure SQL and analytics query p50/p95 latency on a populated 10k-record DB."""
    db = DatabaseManager(db_path)
    repo = CivicRepository(db)
    metrics = {
        "list_service_requests_paginated": _measure_latency_ms(
            lambda: repo.list_service_requests(borough="STATEN ISLAND", limit=50, offset=0),
            iterations=40,
        ),
        "district_hotspots_staten_island": _measure_latency_ms(
            lambda: compute_district_hotspots(repo, borough="STATEN ISLAND"),
            iterations=25,
        ),
        "chronic_building_clusters_all": _measure_latency_ms(
            lambda: compute_chronic_building_clusters(repo, min_violations=2),
            iterations=25,
        ),
        "mta_corridor_reliability_all": _measure_latency_ms(
            lambda: compute_corridor_reliability(repo),
            iterations=25,
        ),
        "nonprofit_triage_queue_si": _measure_latency_ms(
            lambda: build_nonprofit_triage_queue(repo, borough="STATEN ISLAND", limit=25),
            iterations=20,
        ),
    }
    db.close()
    return metrics


def run_all_benchmarks() -> dict[str, Any]:
    """Execute full benchmark suite and write benchmarks/results.json."""
    with tempfile.TemporaryDirectory(prefix="civicpulse_bench_") as tmp:
        tmp_dir = Path(tmp)
        db_10k = tmp_dir / "bench_10k.db"
        db_50k = tmp_dir / "bench_50k.db"

        ing_10k = benchmark_ingestion(10_000, db_10k)
        ing_50k = benchmark_ingestion(50_000, db_50k)
        pii_metrics = benchmark_pii_redaction(10_000)
        analytics_metrics = benchmark_analytics(db_10k)

    results = {
        "benchmark_date_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "ingestion": {
            "batch_10k": ing_10k,
            "batch_50k": ing_50k,
        },
        "pii_redaction": pii_metrics,
        "analytics_queries_on_10k_db": analytics_metrics,
    }

    output_path = REPO_ROOT / "benchmarks" / "results.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)
    return results


if __name__ == "__main__":
    measured = run_all_benchmarks()
    print(json.dumps(measured, indent=2))
