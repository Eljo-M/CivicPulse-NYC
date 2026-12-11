"""Structured security audit logging service."""

from __future__ import annotations

from datetime import datetime, timezone

from app.db.repository import CivicRepository
from app.models import AuditEvent, AuthUser


class AuditLogger:
    """Records immutable audit trail entries for exports, ingestion, and admin actions."""

    def __init__(self, repository: CivicRepository, enabled: bool = True) -> None:
        self.repository = repository
        self.enabled = enabled

    def log(
        self,
        actor: AuthUser,
        action: str,
        resource: str,
        status_code: int = 200,
        redacted_fields_count: int = 0,
        details: str = "",
    ) -> int:
        """Persist an audit log entry and return its event ID."""
        if not self.enabled:
            return 0
        event = AuditEvent(
            occurred_at=datetime.now(timezone.utc),
            actor_sub=actor.sub,
            actor_role=actor.role,
            action=action,
            resource=resource,
            status_code=status_code,
            redacted_fields_count=redacted_fields_count,
            details=details,
        )
        return self.repository.record_audit_event(event)
