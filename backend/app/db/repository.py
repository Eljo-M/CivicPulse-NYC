"""Typed repository layer for batch upserts, analytical queries, and audit logs."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.db.database import DatabaseManager
from app.models import (
    AuditEvent,
    Borough,
    HousingViolationRecord,
    Role,
    ServiceRequestRecord,
    TransitTelemetryRecord,
)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.isoformat()


class CivicRepository:
    """Data access layer encapsulating SQL queries for CivicPulse-NYC."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def upsert_service_requests(self, records: list[ServiceRequestRecord]) -> int:
        """Batch upsert normalized 311 service requests, preserving latest handoff state."""
        if not records:
            return 0
        sql = """
        INSERT INTO service_requests (
            unique_key, created_at, closed_at, agency, complaint_type, descriptor,
            borough, community_district, incident_zip, bbl, latitude, longitude,
            status, resolution_notes, agency_handoff_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(unique_key) DO UPDATE SET
            closed_at = COALESCE(excluded.closed_at, service_requests.closed_at),
            agency = excluded.agency,
            status = excluded.status,
            resolution_notes = CASE
                WHEN length(excluded.resolution_notes) >= length(service_requests.resolution_notes)
                THEN excluded.resolution_notes
                ELSE service_requests.resolution_notes
            END,
            agency_handoff_count = MAX(
                service_requests.agency_handoff_count,
                excluded.agency_handoff_count
            )
        """
        rows = [
            (
                r.unique_key,
                _iso(r.created_at),
                _iso(r.closed_at),
                r.agency,
                r.complaint_type,
                r.descriptor,
                r.borough.value,
                r.community_district,
                r.incident_zip,
                r.bbl,
                r.latitude,
                r.longitude,
                r.status,
                r.resolution_notes,
                r.agency_handoff_count,
            )
            for r in records
        ]
        with self.db.connection() as conn:
            conn.executemany(sql, rows)
        return len(rows)

    def upsert_housing_violations(self, records: list[HousingViolationRecord]) -> int:
        """Batch upsert normalized HPD housing violations."""
        if not records:
            return 0
        sql = """
        INSERT INTO housing_violations (
            violation_id, bbl, building_address, landlord_entity, borough,
            community_district, incident_zip, violation_class, category,
            inspection_date, status, inspector_notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(violation_id) DO UPDATE SET
            status = excluded.status,
            inspector_notes = excluded.inspector_notes
        """
        rows = [
            (
                r.violation_id,
                r.bbl,
                r.building_address,
                r.landlord_entity,
                r.borough.value,
                r.community_district,
                r.incident_zip,
                r.violation_class,
                r.category,
                _iso(r.inspection_date),
                r.status,
                r.inspector_notes,
            )
            for r in records
        ]
        with self.db.connection() as conn:
            conn.executemany(sql, rows)
        return len(rows)

    def upsert_transit_telemetry(self, records: list[TransitTelemetryRecord]) -> int:
        """Batch upsert normalized MTA bus headway observations."""
        if not records:
            return 0
        sql = """
        INSERT INTO transit_telemetry (
            observation_id, observed_at, route_id, corridor_name, borough,
            community_district, scheduled_headway_min, actual_headway_min,
            bunched, gap_exceeded, passenger_load_pct
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(observation_id) DO UPDATE SET
            actual_headway_min = excluded.actual_headway_min,
            bunched = excluded.bunched,
            gap_exceeded = excluded.gap_exceeded,
            passenger_load_pct = excluded.passenger_load_pct
        """
        rows = [
            (
                r.observation_id,
                _iso(r.observed_at),
                r.route_id,
                r.corridor_name,
                r.borough.value,
                r.community_district,
                r.scheduled_headway_min,
                r.actual_headway_min,
                1 if r.bunched else 0,
                1 if r.gap_exceeded else 0,
                r.passenger_load_pct,
            )
            for r in records
        ]
        with self.db.connection() as conn:
            conn.executemany(sql, rows)
        return len(rows)

    def list_service_requests(
        self,
        borough: str | None = None,
        community_district: str | None = None,
        complaint_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        """Query paginated 311 service requests with optional filters."""
        clauses: list[str] = []
        params: list[Any] = []
        if borough:
            clauses.append("borough = ?")
            params.append(borough.upper())
        if community_district:
            clauses.append("community_district = ?")
            params.append(community_district.upper())
        if complaint_type:
            clauses.append("UPPER(complaint_type) = ?")
            params.append(complaint_type.upper())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) FROM service_requests {where_sql}", params
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT * FROM service_requests
                {where_sql}
                ORDER BY created_at DESC, unique_key DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        return [dict(row) for row in rows], int(total)

    def list_housing_violations(
        self,
        borough: str | None = None,
        bbl: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        """Query paginated HPD housing violations."""
        clauses: list[str] = []
        params: list[Any] = []
        if borough:
            clauses.append("borough = ?")
            params.append(borough.upper())
        if bbl:
            clauses.append("bbl = ?")
            params.append(bbl)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) FROM housing_violations {where_sql}", params
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT * FROM housing_violations
                {where_sql}
                ORDER BY inspection_date DESC, violation_id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        return [dict(row) for row in rows], int(total)

    def fetch_all_service_requests(self, borough: str | None = None) -> list[dict[str, Any]]:
        """Fetch service requests for analytical aggregation."""
        with self.db.connection() as conn:
            if borough:
                rows = conn.execute(
                    "SELECT * FROM service_requests WHERE borough = ?",
                    (borough.upper(),),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM service_requests").fetchall()
        return [dict(r) for r in rows]

    def fetch_all_housing_violations(self, borough: str | None = None) -> list[dict[str, Any]]:
        """Fetch housing violations for analytical aggregation."""
        with self.db.connection() as conn:
            if borough:
                rows = conn.execute(
                    "SELECT * FROM housing_violations WHERE borough = ?",
                    (borough.upper(),),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM housing_violations").fetchall()
        return [dict(r) for r in rows]

    def fetch_all_transit_telemetry(
        self, borough: str | None = None, route_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Fetch MTA transit telemetry for corridor reliability analytics."""
        clauses: list[str] = []
        params: list[Any] = []
        if borough:
            clauses.append("borough = ?")
            params.append(borough.upper())
        if route_id:
            clauses.append("UPPER(route_id) = ?")
            params.append(route_id.upper())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM transit_telemetry {where_sql}", params
            ).fetchall()
        return [dict(r) for r in rows]

    def get_table_counts(self) -> dict[str, int]:
        """Return live row counts across all domain tables."""
        with self.db.connection() as conn:
            return {
                "service_requests": int(
                    conn.execute("SELECT COUNT(*) FROM service_requests").fetchone()[0]
                ),
                "housing_violations": int(
                    conn.execute("SELECT COUNT(*) FROM housing_violations").fetchone()[0]
                ),
                "transit_telemetry": int(
                    conn.execute("SELECT COUNT(*) FROM transit_telemetry").fetchone()[0]
                ),
                "audit_logs": int(
                    conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
                ),
            }

    def record_audit_event(self, event: AuditEvent) -> int:
        """Persist a security audit log entry."""
        with self.db.connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_logs (
                    occurred_at, actor_sub, actor_role, action, resource,
                    status_code, redacted_fields_count, details
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.occurred_at.isoformat(),
                    event.actor_sub,
                    event.actor_role.value,
                    event.action,
                    event.resource,
                    event.status_code,
                    event.redacted_fields_count,
                    event.details,
                ),
            )
            return int(cur.lastrowid or 0)

    def list_audit_events(self, limit: int = 50, offset: int = 0) -> tuple[list[AuditEvent], int]:
        """List recent security audit events."""
        with self.db.connection() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0])
            rows = conn.execute(
                """
                SELECT * FROM audit_logs
                ORDER BY event_id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        events = [
            AuditEvent(
                event_id=row["event_id"],
                occurred_at=datetime.fromisoformat(row["occurred_at"]),
                actor_sub=row["actor_sub"],
                actor_role=Role(row["actor_role"]),
                action=row["action"],
                resource=row["resource"],
                status_code=row["status_code"],
                redacted_fields_count=row["redacted_fields_count"],
                details=row["details"],
            )
            for row in rows
        ]
        return events, total
