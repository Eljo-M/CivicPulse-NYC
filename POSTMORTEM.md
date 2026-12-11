# Engineering Postmortem — CivicPulse-NYC

This document records three concrete data-integrity and security bugs encountered while building and testing CivicPulse-NYC, how they surfaced, and the structural fixes put in place to prevent regressions.

---

## Incident 1: NYC 311 Duplicate Complaint IDs Across Inter-Agency Handoffs

### What Happened
During ingestion testing against realistic NYC 311 exports, ~5% of `unique_key` values appeared multiple times within the same batch—for example, a `HEAT/HOT WATER` ticket initially logged under `HPD` and later reassigned to `DOB` (boiler inspection) or a flooding ticket handed off from `DEP` to `DSNY`. An initial naive `INSERT OR IGNORE` dropped the second row completely, leaving tickets stuck in `Open` status with truncated intake notes and silently undercounting agency handoffs.

### Root Cause
Treating `unique_key` deduplication as "first write wins" ignores how NYC 311 models ticket lifecycle transfers across municipal agencies.

### Fix & Verification
- Implemented deterministic merge logic in `backend/app/ingestion/pipeline.py` (`_merge_service_request`) paired with an `ON CONFLICT(unique_key) DO UPDATE` upsert in `backend/app/db/repository.py`.
- The merger selects the later timestamp (`closed_at` or `created_at`) as primary, preserves the more detailed `resolution_notes`, retains any non-null `bbl`/coordinates, and increments `agency_handoff_count` whenever `existing.agency != incoming.agency`.
- Covered by `tests/test_ingestion.py::test_311_agency_handoff_deduplication` and validated at 50k scale in `benchmarks/bench_pipeline.py` (1,375 handoff duplicates merged cleanly in 0.84 s).

---

## Incident 2: Staten Island ZIP and Community Board Boundary Mismatches

### What Happened
Raw NYC 311 and HPD records frequently encode Community Districts inconsistently (`"01 STATEN ISLAND"`, `"501"`, `"Unspecified STATEN ISLAND"`) or carry cross-borough Community Board codes on border ZIP codes such as `10304` (Stapleton/Clifton) and `10305` (Rosebank/Arrochar) near the Verrazzano-Narrows corridor. Unnormalized strings fractured `SI01` and `SI02` into separate aggregation buckets, distorting rolling 7d/30d hotspot surge ratios.

### Root Cause
Relying directly on the raw `community_board` string from NYC Open Data without validating its borough prefix against the canonical NYC borough and 5-digit ZIP code.

### Fix & Verification
- Built `normalize_community_district` in `backend/app/ingestion/validators.py` to parse canonical (`SI01`), numeric (`501`), and Open Data text (`01 STATEN ISLAND`) encodings while verifying that the parsed prefix matches the normalized borough.
- Added an explicit NYC ZIP-to-Community-District lookup table (`ZIP_TO_COMMUNITY_DISTRICT`) covering all 12 Staten Island residential ZIPs (`10301`–`10314`) and key outer-borough corridors as a deterministic fallback whenever `community_board` is missing, `Unspecified`, or cross-borough mismatched.
- Covered by `tests/test_ingestion.py::test_staten_island_zip_and_community_board_reconciliation`.

---

## Incident 3: PII Redaction Collisions Between 10-Digit BBLs, Phones, and Capitalized Tenant Cues

### What Happened
Two subtle bugs appeared in the automated PII redaction pipeline:
1. A broad 10-digit phone regex initially matched bare 10-digit NYC **BBL** identifiers (such as `5005120045` for 148 Bay Street on Staten Island), stripping the exact building key that tenant legal-aid caseworkers need to link HPD violations to 311 complaints.
2. In the first pytest run, `test_pii_redaction.py` caught that `_TENANT_NAME_RE` only matched lowercase cues (`tenant`, `contact`) and missed capitalized intake sentences like `"Tenant Maria Morales in Apt 4B..."` and `"Contact: Sofia Patel..."`.

### Root Cause
Overly broad digit matching for phones without separator/context requirements, combined with omitting capitalized cue variants when keeping name-capture matching case-sensitive.

### Fix & Verification
- Split phone detection in `backend/app/security/pii_redactor.py` into two precise patterns: `_PHONE_RE` (requiring US separators/parentheses such as `(718) 555-0142` or `917-555-0198`) and `_LABELED_PHONE_RE` (matching bare 10-digit numbers only when preceded by explicit labels like `phone:`, `tel`, or `callback:`), plus an explicit `_PRESERVED_KEY_NAMES` allowlist for `bbl`.
- Updated `_TENANT_NAME_RE` in both Python (`pii_redactor.py`) and TypeScript (`frontend/src/lib/piiSafeExport.ts`) to match capitalized and lowercase intake cues while requiring capitalized proper-name tokens, preventing false positives on ordinary lowercase prose.
- Verified across `tests/test_pii_redaction.py` (3/3 passing), `frontend/tests/frontend.test.mjs` (4/4 passing), and `benchmarks/bench_pipeline.py` (27,905 PII fields stripped across 10,000 records at 18,168.4 rec/s with 100% BBL preservation).
