import type { Permission, Role } from "../types/civicpulse";

const ROLE_PERMISSIONS: Record<Role, ReadonlySet<Permission>> = {
  public_viewer: new Set<Permission>(["read:public_analytics"]),
  nonprofit_caseworker: new Set<Permission>([
    "read:public_analytics",
    "read:triage_queue",
    "export:sanitized_reports",
  ]),
  org_admin: new Set<Permission>([
    "read:public_analytics",
    "read:triage_queue",
    "export:sanitized_reports",
    "write:ingest_open_data",
    "read:audit_logs",
  ]),
};

export function hasPermission(role: Role, permission: Permission): boolean {
  return ROLE_PERMISSIONS[role]?.has(permission) ?? false;
}

export function canViewTriageQueue(role: Role): boolean {
  return hasPermission(role, "read:triage_queue");
}

export function canExportSanitizedReport(role: Role): boolean {
  return hasPermission(role, "export:sanitized_reports");
}

export function canManageIngestion(role: Role): boolean {
  return hasPermission(role, "write:ingest_open_data");
}
