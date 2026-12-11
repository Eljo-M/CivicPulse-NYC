"""Role-Based Access Control (RBAC) policy matrix and FastAPI guards."""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum

from fastapi import Depends, HTTPException, status

from app.models import AuthUser, Role
from app.security.auth import get_current_user


class Permission(str, Enum):
    """Fine-grained capabilities enforced across CivicPulse-NYC endpoints."""

    READ_PUBLIC_ANALYTICS = "read:public_analytics"
    READ_TRIAGE_QUEUE = "read:triage_queue"
    EXPORT_SANITIZED_REPORTS = "export:sanitized_reports"
    INGEST_OPEN_DATA = "write:ingest_open_data"
    READ_AUDIT_LOGS = "read:audit_logs"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.PUBLIC_VIEWER: frozenset(
        {
            Permission.READ_PUBLIC_ANALYTICS,
        }
    ),
    Role.NONPROFIT_CASEWORKER: frozenset(
        {
            Permission.READ_PUBLIC_ANALYTICS,
            Permission.READ_TRIAGE_QUEUE,
            Permission.EXPORT_SANITIZED_REPORTS,
        }
    ),
    Role.ORG_ADMIN: frozenset(
        {
            Permission.READ_PUBLIC_ANALYTICS,
            Permission.READ_TRIAGE_QUEUE,
            Permission.EXPORT_SANITIZED_REPORTS,
            Permission.INGEST_OPEN_DATA,
            Permission.READ_AUDIT_LOGS,
        }
    ),
}


def has_permission(role: Role, permission: Permission) -> bool:
    """Return True if the given RBAC role grants the requested permission."""
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def require_permission(permission: Permission) -> Callable[..., AuthUser]:
    """FastAPI dependency factory enforcing RBAC permission boundaries (401/403)."""

    def _dependency(user: AuthUser = Depends(get_current_user)) -> AuthUser:
        if not has_permission(user.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Role '{user.role.value}' lacks required permission "
                    f"'{permission.value}'"
                ),
            )
        return user

    return _dependency
