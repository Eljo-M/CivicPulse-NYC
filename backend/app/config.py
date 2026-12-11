"""Application configuration for CivicPulse-NYC."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = BASE_DIR / "data" / "civicpulse.db"
DEFAULT_FIXTURE_PATH = BASE_DIR / "data" / "sample_nyc_open_data.json"


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings loaded from environment variables."""

    app_name: str = "CivicPulse-NYC"
    app_version: str = "1.0.0"
    environment: str = "development"
    database_url: str = f"sqlite:///{DEFAULT_DB_PATH}"
    jwt_secret: str = "dev-only-change-in-production-civicpulse-secret"
    jwt_algorithm: str = "HS256"
    jwt_ttl_seconds: int = 3600
    default_page_size: int = 50
    max_page_size: int = 250
    cors_origins: tuple[str, ...] = (
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    )
    sample_fixture_path: Path = DEFAULT_FIXTURE_PATH
    enable_audit_log: bool = True

    @property
    def sqlite_path(self) -> Path:
        """Resolve SQLite filesystem path from database_url."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            return Path(self.database_url[len(prefix) :])
        return DEFAULT_DB_PATH


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load settings from environment variables with safe local defaults."""
    raw_origins = os.getenv(
        "CIVICPULSE_CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())
    fixture_override = os.getenv("CIVICPULSE_FIXTURE_PATH")
    return Settings(
        environment=os.getenv("CIVICPULSE_ENV", "development"),
        database_url=os.getenv("CIVICPULSE_DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH}"),
        jwt_secret=os.getenv(
            "CIVICPULSE_JWT_SECRET",
            "dev-only-change-in-production-civicpulse-secret",
        ),
        jwt_ttl_seconds=int(os.getenv("CIVICPULSE_JWT_TTL_SECONDS", "3600")),
        default_page_size=int(os.getenv("CIVICPULSE_DEFAULT_PAGE_SIZE", "50")),
        max_page_size=int(os.getenv("CIVICPULSE_MAX_PAGE_SIZE", "250")),
        cors_origins=origins,
        sample_fixture_path=Path(fixture_override) if fixture_override else DEFAULT_FIXTURE_PATH,
        enable_audit_log=os.getenv("CIVICPULSE_ENABLE_AUDIT_LOG", "true").lower() == "true",
    )
