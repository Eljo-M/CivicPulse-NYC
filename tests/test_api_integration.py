"""End-to-end FastAPI integration tests covering analytics, pagination, exports, and health."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.models import Role


def test_health_and_metrics_endpoints(api_client: TestClient) -> None:
    health = api_client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["records"]["service_requests"] > 0
    assert body["records"]["housing_violations"] > 0
    assert body["records"]["transit_telemetry"] > 0
    assert "X-Process-Time-Ms" in health.headers

    metrics = api_client.get("/metrics")
    assert metrics.status_code == 200
    assert metrics.json()["http_requests_total"] >= 1


def test_public_analytics_and_pagination_flow(api_client: TestClient) -> None:
    hotspots = api_client.get("/api/v1/hotspots?borough=STATEN%20ISLAND")
    assert hotspots.status_code == 200
    assert len(hotspots.json()) >= 1

    clusters = api_client.get("/api/v1/housing/chronic-buildings?borough=STATEN%20ISLAND")
    assert clusters.status_code == 200
    assert len(clusters.json()) >= 1

    corridors = api_client.get("/api/v1/transit/corridors?route_id=S79-SBS")
    assert corridors.status_code == 200
    assert corridors.json()[0]["route_id"] == "S79-SBS"

    page1 = api_client.get("/api/v1/service-requests?page=1&page_size=10")
    assert page1.status_code == 200
    p1_data = page1.json()
    assert len(p1_data["items"]) == 10
    assert p1_data["has_next"] is True
    # Confirm public service-request listing strips PII automatically
    for row in p1_data["items"]:
        assert "@example." not in row["resolution_notes"]


def test_sanitized_csv_and_json_nonprofit_exports(
    api_client: TestClient,
    role_tokens: dict[Role, str],
) -> None:
    worker_hdr = {"Authorization": f"Bearer {role_tokens[Role.NONPROFIT_CASEWORKER]}"}

    json_resp = api_client.get(
        "/api/v1/exports/nonprofit-report?dataset=service_requests&format=json&borough=STATEN%20ISLAND",
        headers=worker_hdr,
    )
    assert json_resp.status_code == 200
    payload = json_resp.json()
    assert payload["exported_count"] > 0
    assert payload["redactions_applied"] > 0
    assert int(json_resp.headers["X-CivicPulse-Redactions"]) == payload["redactions_applied"]
    for rec in payload["records"]:
        assert "718-555-0142" not in rec["resolution_notes"]
        assert "mmorales@example.org" not in rec["resolution_notes"]
        if rec["bbl"]:
            assert len(rec["bbl"]) == 10

    csv_resp = api_client.get(
        "/api/v1/exports/nonprofit-report?dataset=housing_violations&format=csv&borough=STATEN%20ISLAND",
        headers=worker_hdr,
    )
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    csv_text = csv_resp.text
    assert "violation_id,bbl,building_address" in csv_text
    assert "mmorales@example.org" not in csv_text
    assert "5005120045" in csv_text


def test_admin_ingest_endpoint_end_to_end(
    api_client: TestClient,
    role_tokens: dict[Role, str],
) -> None:
    admin_hdr = {"Authorization": f"Bearer {role_tokens[Role.ORG_ADMIN]}"}
    batch = {
        "service_requests": [
            {
                "unique_key": "NYC311-API-NEW-01",
                "created_at": "2026-12-11T08:00:00Z",
                "agency": "HPD",
                "complaint_type": "HEAT/HOT WATER",
                "borough": "STATEN ISLAND",
                "incident_zip": "10301",
                "bbl": "5005120045",
                "status": "Open",
                "resolution_notes": "Tenant Alex Rivera Apt 3D 718-555-0199",
            }
        ]
    }
    resp = api_client.post("/api/v1/admin/ingest", json=batch, headers=admin_hdr)
    assert resp.status_code == 200
    assert resp.json()["service_requests_ingested"] == 1
