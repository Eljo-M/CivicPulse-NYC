# CivicPulse-NYC

**Staten Island & NYC Nonprofit 311, Housing & Transit Bottleneck Tracker**

CivicPulse-NYC is a full-stack civic analytics and intake triage platform built for under-resourced Staten Island and outer-borough NYC nonprofits, tenant legal-aid clinics, and mutual-aid coordinators. It normalizes NYC 311 Service Requests, HPD Housing Maintenance Code Violations, and MTA bus headway telemetry into rolling Community District hotspot scores, chronic landlord/building clusters (keyed by canonical 10-digit BBL), corridor bunching diagnostics, and RBAC-protected, PII-redacted casework exports.

Built by **Eljo Mustafaj** (B.E. Computer Engineering, Stony Brook University; Staten Island, NY).

---

## Why CivicPulse-NYC

Small legal-aid and neighborhood advocacy teams on Staten Island's North Shore (`SI01`) and across outer-borough corridors regularly juggle three disconnected public data feeds:

1. **NYC 311 Service Requests** (heat/hot water outages, clogged catch basins / street flooding, missed sanitation pickups), which frequently duplicate tickets across inter-agency handoffs (`HPD` -> `DOB`, `DEP` -> `DSNY`).
2. **NYC HPD Housing Violations**, where repeat Class C (immediately hazardous) violations concentrate inside specific residential buildings and holding LLCs.
3. **MTA Bus Headway Telemetry** on high-dependency corridors such as `S79-SBS` (Hylan Blvd to Bay Ridge), `S74` (Richmond Rd to St. George Ferry), and `B46-SBS` (Utica Ave), where bunching and long headway gaps disrupt clinic, work, and school commutes.

CivicPulse-NYC joins these three streams cleanly offline or online, ranks actionable bottlenecks for caseworkers, and strips tenant PII automatically before any CSV or JSON report leaves the API.

---

## Architecture Overview

```
CivicPulse-NYC/
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── config.py                  # Env-driven runtime settings
│       ├── models.py                  # Pydantic v2 domain & API schemas
│       ├── db/
│       │   ├── database.py            # SQLite WAL / PostgreSQL-compatible DDL
│       │   └── repository.py          # Typed batch upserts, indexed queries, audit log
│       ├── ingestion/
│       │   ├── validators.py          # Borough/ZIP/CD reconciliation & BBL validation
│       │   ├── pipeline.py            # Deterministic dedup (311 agency handoffs) + quarantine
│       │   └── fixtures.py            # Offline Staten Island & NYC synthetic dataset generator
│       ├── analytics/
│       │   ├── hotspots.py            # Rolling 7d/30d Community District surge scoring
│       │   ├── housing.py             # Chronic landlord/building BBL cluster risk scoring
│       │   ├── transit.py             # MTA bunching ratio, p95 gap, excess wait time (EWT)
│       │   └── triage.py              # Unified nonprofit intake triage queue
│       ├── security/
│       │   ├── auth.py                # Constant-time HS256 JWT signing & verification
│       │   ├── rbac.py                # Role matrix (Public Viewer, Caseworker, Org Admin)
│       │   ├── pii_redactor.py        # Automated PII redaction preserving 10-digit BBLs
│       │   └── audit.py               # Immutable audit logging for exports & admin mutations
│       └── api/
│           ├── main.py                # FastAPI app factory, CORS, /health, /metrics
│           ├── routes_analytics.py    # Hotspots, chronic BBLs, corridors, triage, 311 pagination
│           ├── routes_ingestion.py    # Org Admin batch ingestion & audit log inspection
│           └── routes_exports.py      # PII-redacted CSV/JSON nonprofit report exports
├── frontend/
│   └── src/
│       ├── types/civicpulse.ts        # Shared TypeScript interfaces
│       ├── lib/                       # API client, formatters, RBAC guards, PII-safe CSV helper
│       ├── components/                # Accessible Borough, Chronic BBL, MTA, and Triage views
│       └── app/                       # Next.js App Router layout, styles, and dashboard page
├── data/
│   └── sample_nyc_open_data.json      # Offline Staten Island & NYC fixture dataset
├── tests/                             # Pytest unit & FastAPI integration suite
└── benchmarks/
    ├── bench_pipeline.py              # Executable throughput & latency benchmark harness
    └── results.json                   # Real measured benchmark results
```

---

## Security, RBAC & Data-Handling Controls

CivicPulse-NYC is engineered around strict public-interest data-handling boundaries:

| Role | Public Analytics & Redacted 311 | Triage Queue | PII-Redacted CSV/JSON Export | Batch Ingest & Audit Logs |
| :--- | :---: | :---: | :---: | :---: |
| `public_viewer` | Yes | No (`403`) | No (`403`) | No (`403`) |
| `nonprofit_caseworker` | Yes | Yes | Yes (audited) | No (`403`) |
| `org_admin` | Yes | Yes | Yes (audited) | Yes |

- **Signed HS256 JWT Authentication**: Constant-time HMAC verification (`hmac.compare_digest`), strict algorithm allow-listing, expiration checks, and `401 Unauthorized` / `403 Forbidden` enforcement.
- **Automated PII Redaction**: Strips tenant/caller names, US/NYC phone numbers (formatted or labeled), apartment/unit numbers, and email addresses before returning or exporting records, while preserving 10-digit NYC **BBL** (Borough-Block-Lot) identifiers so legal-aid teams retain building-level linkage.
- **CSV Formula Injection Defense**: Client-side CSV exports neutralize leading `=`, `+`, `-`, and `@` characters before writing spreadsheet cells.
- **Audit Trail**: Every export and ingestion event logs actor subject, role, endpoint, status code, and count of redacted fields into `audit_logs`.

---

## Quick Start

### 1. Run the Backend Locally (Offline-Ready)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

PYTHONPATH=backend uvicorn app.api.main:app --reload --port 8000
```

On first startup, the backend automatically seeds SQLite from `data/sample_nyc_open_data.json`. Interactive OpenAPI docs are served at `http://localhost:8000/docs`.

### 2. Run the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` to explore the Staten Island and NYC dashboard.

### 3. Run with Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

---

## Automated Test Results

All backend and frontend tests run offline with zero external network dependencies:

```bash
# Backend unit & FastAPI integration tests
pytest -v

# Frontend utility unit tests (Node native test runner)
node --test frontend/tests/frontend.test.mjs
```

| Suite | Command | Passed | Failed | Runtime |
| :--- | :--- | :---: | :---: | :---: |
| Backend (`pytest`) | `pytest -v` | 17 | 0 | 0.25 s |
| Frontend (`node:test`) | `node --test frontend/tests/frontend.test.mjs` | 4 | 0 | 0.18 s |
| **Total** | | **21** | **0** | **0.43 s** |

---

## Real Measured Benchmarks

Measured on Linux x86_64 (Python 3.11.2, SQLite WAL mode) via `python3 benchmarks/bench_pipeline.py` (full JSON output saved in [`benchmarks/results.json`](benchmarks/results.json)):

### Ingestion & PII Redaction Throughput

| Workload | Records Processed | Dedup / Redactions | Elapsed | Throughput |
| :--- | :---: | :---: | :---: | :---: |
| 10k NYC 311/HPD/MTA Ingest | 10,275 raw -> 10,000 unique | 275 handoff dedups | 0.1705 s | **60,247.5 rec/s** |
| 50k NYC 311/HPD/MTA Ingest | 51,375 raw -> 50,000 unique | 1,375 handoff dedups | 0.8428 s | **60,960.2 rec/s** |
| 10k Automated PII Redaction | 10,000 311 records | 27,905 PII fields stripped | 550.41 ms | **18,168.4 rec/s** (p50 `54.06 µs`, p95 `65.35 µs`) |

### SQL & Analytics Query Latency (10,000-Record Database)

| Query / Analytics Endpoint | Iterations | p50 Latency | p95 Latency | Mean Latency |
| :--- | :---: | :---: | :---: | :---: |
| `list_service_requests_paginated` (Staten Island, 50 rows) | 40 | **2.313 ms** | **2.436 ms** | 2.287 ms |
| `mta_corridor_reliability_all` (bunching + EWT) | 25 | **6.713 ms** | **6.921 ms** | 6.968 ms |
| `district_hotspots_staten_island` (7d/30d surge) | 25 | **22.891 ms** | **30.538 ms** | 23.695 ms |
| `chronic_building_clusters_all` (HPD + 311 BBL join) | 25 | **31.304 ms** | **39.333 ms** | 32.678 ms |
| `nonprofit_triage_queue_si` (full unified triage) | 20 | **45.503 ms** | **54.698 ms** | 47.406 ms |

---

## Nonprofit Workflow Guide

1. **Morning Surge Check**: Caseworkers open the dashboard filtered to `STATEN ISLAND` (or any borough) to review Community Districts with elevated 7d/30d surge ratios and open `HEAT/HOT WATER` complaints.
2. **Chronic Building Escalation**: Click a Community District row (e.g., `SI01`) to filter Chronic Building Alerts to that district, then note the 10-digit BBL and open Class C HPD count for HP Action legal intake.
3. **Transit Advocacy Evidence**: Review `S79-SBS`, `S74`, or `B46-SBS` bunching ratios and excess wait times in the MTA Corridor Reliability table.
4. **Safe Export**: Authenticate as `nonprofit_caseworker` or `org_admin` and download `/api/v1/exports/nonprofit-report?format=csv` (or use the UI button) to receive a PII-redacted CSV with BBLs intact and an automatic audit log entry.

See [`POSTMORTEM.md`](POSTMORTEM.md) for a candid technical writeup of real data-quality and security bugs caught and resolved during development.

---

## License

MIT License — Copyright (c) 2026 Eljo Mustafaj. See [`LICENSE`](LICENSE).
