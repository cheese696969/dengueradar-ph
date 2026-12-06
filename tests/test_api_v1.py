"""Automated API v1 and static serving tests for DengueRadar PH."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.locations import GeocodeCandidate


def _synthetic_daily_weather() -> pd.DataFrame:
    dates = pd.date_range(end=pd.Timestamp.today().normalize() + pd.Timedelta(days=13), periods=75, freq="D")
    return pd.DataFrame(
        {
            "date": dates,
            "tave": [28.2] * len(dates),
            "tmin": [24.8] * len(dates),
            "tmax": [32.1] * len(dates),
            "pr": [8.5] * len(dates),
            "rh": [81.0] * len(dates),
        }
    )


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as tc:
        yield tc


def test_health(client: TestClient):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["models_loaded"] is True
    assert data["cities_count"] == 12
    assert data["barangays_count"] == 879
    assert data["feature_count"] == 30


def test_locations_and_city_barangays(client: TestClient):
    resp = client.get("/api/v1/locations")
    assert resp.status_code == 200
    assert len(resp.json()["cities"]) == 12

    resp_city = client.get("/api/v1/locations", params={"adm3_pcode": "PH137503000"})
    assert resp_city.status_code == 200
    assert len(resp_city.json()["barangays"]) == 14


def test_diagnostics_and_openapi_routes(client: TestClient):
    assert client.get("/api/v1/diagnostics").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/api/v1/nonexistent").status_code == 404


def test_geocode_endpoint(client: TestClient):
    mock_results = [
        GeocodeCandidate(
            name="Taytay",
            admin1="Calabarzon",
            admin2="Province of Rizal",
            latitude=14.55883,
            longitude=121.13285,
        )
    ]
    with patch("app.api.v1.locations.search_ph_places", new=AsyncMock(return_value=mock_results)):
        resp = client.get("/api/v1/geocode", params={"q": "Taytay"})
    assert resp.status_code == 200
    assert resp.json()["results"][0]["name"] == "Taytay"


def test_predict_pcode_and_coords_snapping(client: TestClient):
    synth = _synthetic_daily_weather()
    with patch("app.services.inference.fetch_open_meteo_daily", new=AsyncMock(return_value=synth)):
        # Calibrated city
        r_city = client.post("/api/v1/predict", json={"pcode": "PH137503000"})
        assert r_city.status_code == 200
        d_city = r_city.json()
        assert d_city["prediction_mode"] == "calibrated_city"
        assert d_city["is_weather_only_estimate"] is False

        # Pin inside Navotas -> snaps <= 3.0 km to calibrated barangay
        r_nav = client.post(
            "/api/v1/predict-coords",
            json={"lat": 14.666, "lon": 120.942, "label": "Navotas Pin"},
        )
        assert r_nav.status_code == 200
        d_nav = r_nav.json()
        assert d_nav["prediction_mode"] == "calibrated_barangay"
        assert d_nav["is_weather_only_estimate"] is False
        assert d_nav["snapped_distance_km"] <= 3.0

        # Pin in Taytay, Rizal -> weather_only_estimate
        r_tay = client.post(
            "/api/v1/predict-coords",
            json={"lat": 14.569, "lon": 121.132, "label": "Taytay, Rizal"},
        )
        assert r_tay.status_code == 200
        d_tay = r_tay.json()
        assert d_tay["prediction_mode"] == "weather_only_estimate"
        assert d_tay["is_weather_only_estimate"] is True
        assert d_tay["snapped_distance_km"] > 3.0


def test_barangay_deck_and_dispatch(client: TestClient):
    synth = _synthetic_daily_weather()
    with patch("app.services.optimizer.fetch_open_meteo_daily", new=AsyncMock(return_value=synth)):
        r_deck = client.get("/api/v1/cities/PH137503000/barangay-deck")
        assert r_deck.status_code == 200
        assert len(r_deck.json()["barangays"]) == 14

        r_disp = client.post(
            "/api/v1/cities/PH137503000/optimize-dispatch",
            json={"available_teams": 5},
        )
        assert r_disp.status_code == 200
        assert len(r_disp.json()["dispatches"]) == 5


def test_spa_static_serving(client: TestClient):
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "DengueRadar PH" in r_root.text
