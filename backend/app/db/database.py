"""SQLite and PostgreSQL-ready database connection manager and schema bootstrap."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS service_requests (
    unique_key TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    closed_at TEXT,
    agency TEXT NOT NULL,
    complaint_type TEXT NOT NULL,
    descriptor TEXT NOT NULL DEFAULT '',
    borough TEXT NOT NULL,
    community_district TEXT NOT NULL,
    incident_zip TEXT NOT NULL,
    bbl TEXT,
    latitude REAL,
    longitude REAL,
    status TEXT NOT NULL DEFAULT 'Open',
    resolution_notes TEXT NOT NULL DEFAULT '',
    agency_handoff_count INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_sr_cd_created
    ON service_requests (community_district, created_at);
CREATE INDEX IF NOT EXISTS idx_sr_borough_type
    ON service_requests (borough, complaint_type);
CREATE INDEX IF NOT EXISTS idx_sr_bbl
    ON service_requests (bbl);

CREATE TABLE IF NOT EXISTS housing_violations (
    violation_id TEXT PRIMARY KEY,
    bbl TEXT NOT NULL,
    building_address TEXT NOT NULL,
    landlord_entity TEXT NOT NULL,
    borough TEXT NOT NULL,
    community_district TEXT NOT NULL,
    incident_zip TEXT NOT NULL,
    violation_class TEXT NOT NULL,
    category TEXT NOT NULL,
    inspection_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open',
    inspector_notes TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_hv_bbl_status
    ON housing_violations (bbl, status);
CREATE INDEX IF NOT EXISTS idx_hv_cd_class
    ON housing_violations (community_district, violation_class);

CREATE TABLE IF NOT EXISTS transit_telemetry (
    observation_id TEXT PRIMARY KEY,
    observed_at TEXT NOT NULL,
    route_id TEXT NOT NULL,
    corridor_name TEXT NOT NULL,
    borough TEXT NOT NULL,
    community_district TEXT NOT NULL,
    scheduled_headway_min REAL NOT NULL,
    actual_headway_min REAL NOT NULL,
    bunched INTEGER NOT NULL DEFAULT 0,
    gap_exceeded INTEGER NOT NULL DEFAULT 0,
    passenger_load_pct REAL NOT NULL DEFAULT 50.0
);

CREATE INDEX IF NOT EXISTS idx_tt_route_time
    ON transit_telemetry (route_id, observed_at);
CREATE INDEX IF NOT EXISTS idx_tt_borough_cd
    ON transit_telemetry (borough, community_district);

CREATE TABLE IF NOT EXISTS audit_logs (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at TEXT NOT NULL,
    actor_sub TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    resource TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    redacted_fields_count INTEGER NOT NULL DEFAULT 0,
    details TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_audit_time
    ON audit_logs (occurred_at DESC);
"""


class DatabaseManager:
    """Thread-safe SQLite database manager with PostgreSQL-compatible SQL dialect."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path) if str(db_path) != ":memory:" else Path(":memory:")
        self._is_memory = str(db_path) == ":memory:"
        self._memory_conn: sqlite3.Connection | None = None
        if not self._is_memory:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _configure_connection(self, conn: sqlite3.Connection) -> sqlite3.Connection:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        if not self._is_memory:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a managed database connection with automatic commit/rollback."""
        if self._is_memory:
            if self._memory_conn is None:
                self._memory_conn = self._configure_connection(
                    sqlite3.connect(":memory:", check_same_thread=False)
                )
            conn = self._memory_conn
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            return

        conn = self._configure_connection(
            sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        )
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Create tables and indexes idempotently."""
        with self.connection() as conn:
            conn.executescript(SCHEMA_DDL)

    def close(self) -> None:
        """Close persistent in-memory connection if open."""
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None
