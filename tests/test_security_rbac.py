"""Tests for HS256 JWT signing, RBAC 401/403 enforcement, and audit logging."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.models import Role
from app.security.auth import TokenError, create_access_token, verify_access_token
from conftest import TEST_JWT_SECRET


def test_jwt_create_verify_and_tamper_rejection() -> None:
    token = create_access_token(
        subject="eljo@stonybrook.edu",
        role=Role.NONPROFIT_CASEWORKER,
        secret=TEST_JWT_SECRET,
        ttl_seconds=600,
    )
    user = verify_access_token(token, secret=TEST_JWT_SECRET)
    assert user.sub == "eljo@stonybrook.edu"
    assert user.role == Role.NONPROFIT_CASEWORKER

    # Wrong secret must fail
    with pytest.raises(TokenError):
        verify_access_token(token, secret="wrong-secret")

    # Tampered payload must fail
    header, payload, sig = token.split(".")
    tampered = f"{header}.{payload[:-2]}AA.{sig}"
    with pytest.raises(TokenError):
        verify_access_token(tampered, secret=TEST_JWT_SECRET)

    # Expired token must fail
    expired = create_access_token(
        subject="expired@nyc.org",
        role=Role.ORG_ADMIN,
        secret=TEST_JWT_SECRET,
        ttl_seconds=10,
        now=int(time.time()) - 120,
    )
    with pytest.raises(TokenError):
        verify_access_token(expired, secret=TEST_JWT_SECRET)


def test_rbac_401_and_403_boundaries(
    api_client: TestClient,
    role_tokens: dict[Role, str],
) -> None:
    # Unauthenticated requests to protected endpoints return 401
    assert api_client.get("/api/v1/triage/queue").status_code == 401
    assert api_client.get("/api/v1/exports/nonprofit-report").status_code == 401
    assert api_client.post("/api/v1/admin/ingest", json={}).status_code == 401
    assert api_client.get("/api/v1/admin/audit-logs").status_code == 401

    viewer_hdr = {"Authorization": f"Bearer {role_tokens[Role.PUBLIC_VIEWER]}"}
    worker_hdr = {"Authorization": f"Bearer {role_tokens[Role.NONPROFIT_CASEWORKER]}"}
    admin_hdr = {"Authorization": f"Bearer {role_tokens[Role.ORG_ADMIN]}"}

    # Public Viewer is forbidden (403) from triage, exports, ingest, audit logs
    assert api_client.get("/api/v1/triage/queue", headers=viewer_hdr).status_code == 403
    assert api_client.get("/api/v1/exports/nonprofit-report", headers=viewer_hdr).status_code == 403
    assert api_client.post("/api/v1/admin/ingest", json={}, headers=viewer_hdr).status_code == 403
    assert api_client.get("/api/v1/admin/audit-logs", headers=viewer_hdr).status_code == 403

    # Nonprofit Caseworker can read triage & export sanitized reports, but cannot ingest or read audit logs
    assert api_client.get("/api/v1/triage/queue", headers=worker_hdr).status_code == 200
    assert api_client.get("/api/v1/exports/nonprofit-report", headers=worker_hdr).status_code == 200
    assert api_client.post("/api/v1/admin/ingest", json={}, headers=worker_hdr).status_code == 403
    assert api_client.get("/api/v1/admin/audit-logs", headers=worker_hdr).status_code == 403

    # Org Admin has full access, and the caseworker export above is recorded in audit logs
    audit_resp = api_client.get("/api/v1/admin/audit-logs", headers=admin_hdr)
    assert audit_resp.status_code == 200
    audit_body = audit_resp.json()
    assert audit_body["total"] >= 1
    assert audit_body["items"][0]["action"] == "EXPORT_JSON"
    assert audit_body["items"][0]["actor_role"] == "nonprofit_caseworker"
