"""Shared pytest fixtures for CivicPulse-NYC."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.main import create_app
from app.config import Settings
from app.db.database import DatabaseManager
from app.db.repository import CivicRepository
from app.ingestion.fixtures import generate_synthetic_dataset
from app.ingestion.pipeline import IngestionPipeline
from app.models import Role
from app.security.auth import create_access_token


TEST_JWT_SECRET = "test-only-civicpulse-hs256-signing-secret"


@pytest.fixture()
def repo() -> CivicRepository:
    """Fresh in-memory SQLite repository per test."""
    db = DatabaseManager(":memory:")
    yield CivicRepository(db)
    db.close()


@pytest.fixture()
def seeded_repo(repo: CivicRepository) -> CivicRepository:
    """In-memory repository pre-populated with deterministic NYC/Staten Island data."""
    payload = generate_synthetic_dataset(
        n_service_requests=90,
        n_housing_violations=45,
        n_transit_observations=60,
        seed=20261211,
    )
    IngestionPipeline(repo).ingest_payload(payload)
    return repo


@pytest.fixture()
def api_client(tmp_path: Path) -> TestClient:
    """FastAPI TestClient backed by an isolated temp SQLite database."""
    db_file = tmp_path / "test_civicpulse.db"
    settings = Settings(
        environment="test",
        database_url=f"sqlite:///{db_file}",
        jwt_secret=TEST_JWT_SECRET,
        sample_fixture_path=REPO_ROOT / "data" / "sample_nyc_open_data.json",
        enable_audit_log=True,
    )
    app = create_app(settings=settings, db_path=db_file, seed_sample_data=True)
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def role_tokens() -> dict[Role, str]:
    """Signed HS256 JWT tokens for each RBAC role."""
    return {
        Role.PUBLIC_VIEWER: create_access_token(
            subject="viewer@nyc.org",
            role=Role.PUBLIC_VIEWER,
            secret=TEST_JWT_SECRET,
        ),
        Role.NONPROFIT_CASEWORKER: create_access_token(
            subject="caseworker@si-legal.org",
            role=Role.NONPROFIT_CASEWORKER,
            secret=TEST_JWT_SECRET,
        ),
        Role.ORG_ADMIN: create_access_token(
            subject="admin@civicpulse-nyc.org",
            role=Role.ORG_ADMIN,
            secret=TEST_JWT_SECRET,
        ),
    }
