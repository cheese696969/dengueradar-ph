"""Typed application settings for DengueRadar PH."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _parse_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "*")
    return [o.strip() for o in raw.split(",") if o.strip()]


@dataclass(frozen=True)
class Settings:
    app_title: str = "DengueRadar PH API"
    app_description: str = (
        "White-box dengue outbreak forecasting and 4S dispatch optimizer "
        "for Philippine cities and barangays."
    )
    app_version: str = "1.0.0"
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = field(default_factory=_parse_cors_origins)
    snap_radius_km: float = 3.0

    artifacts_dir: Path = REPO_ROOT / "artifacts"
    locations_path: Path = REPO_ROOT / "artifacts" / "locations.json"
    models_adm3_path: Path = REPO_ROOT / "artifacts" / "models_adm3.joblib"
    models_adm4_path: Path = REPO_ROOT / "artifacts" / "models_adm4.joblib"
    diagnostics_path: Path = REPO_ROOT / "artifacts" / "model_diagnostics.json"
    frontend_dist_dir: Path = REPO_ROOT / "frontend" / "dist"
    static_dir: Path = REPO_ROOT / "static"
    templates_dir: Path = REPO_ROOT / "templates"


settings = Settings()
