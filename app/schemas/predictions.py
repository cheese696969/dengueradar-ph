"""Prediction, explainability, and resident advisory Pydantic schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

RiskTier = Literal[
    "Normal",
    "Breeding Watch",
    "Pre-Outbreak Alert",
    "Active Outbreak / Dispatch 4S",
]
TrafficLight = Literal["green", "yellow", "orange", "red"]
PredictionMode = Literal[
    "calibrated_city",
    "calibrated_barangay",
    "weather_only_estimate",
]


class PredictionRequest(BaseModel):
    pcode: str = Field(..., description="City (adm3_pcode) or Barangay (adm4_pcode) code.")
    rainfall_delta_pct: float = Field(default=0.0, ge=-100.0, le=500.0)
    temp_delta_c: float = Field(default=0.0, ge=-10.0, le=10.0)
    humidity_delta_pct: float = Field(default=0.0, ge=-100.0, le=100.0)


class CoordPredictionRequest(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0, description="Latitude in decimal degrees.")
    lon: float = Field(..., ge=-180.0, le=180.0, description="Longitude in decimal degrees.")
    label: str | None = Field(default=None, description="Optional display label for pin-drop location.")
    rainfall_delta_pct: float = Field(default=0.0, ge=-100.0, le=500.0)
    temp_delta_c: float = Field(default=0.0, ge=-10.0, le=10.0)
    humidity_delta_pct: float = Field(default=0.0, ge=-100.0, le=100.0)


class DriverAttribution(BaseModel):
    feature: str
    label: str
    value: float
    unit: str
    z_score: float
    contribution: float
    direction: Literal["increases_risk", "decreases_risk"]


class WeatherSummary(BaseModel):
    anchor_date: str
    pr_sum_14d: float
    pr_sum_30d: float
    pr_sum_60d: float
    pr_lag_31_60d: float
    rainy_days_30d: int
    tave_mean_30d: float
    rh_mean_30d: float
    warm_days_30d: int
    humid_warm_days_30d: int
    forecast_14d_pr_sum: float
    forecast_14d_heavy_rain_days: int
    forecast_14d_breeding_outlook: str


class ResidentAdvisory(BaseModel):
    traffic_light: TrafficLight
    risk_tier: RiskTier
    headline: str
    weather_narrative: str
    doh_4s_checklist: list[str]


class PredictionResponse(BaseModel):
    pcode: str | None = None
    tier: Literal["adm3", "adm4"]
    prediction_mode: PredictionMode
    is_weather_only_estimate: bool
    snapped_distance_km: float | None = None
    resolved_name: str
    resolved_lat: float
    resolved_lon: float
    location_name: str
    adm3_pcode: str | None = None
    adm3_en: str | None = None
    adm4_pcode: str | None = None
    adm4_en: str | None = None
    outbreak_probability_pct: float
    tree_alert: int
    risk_tier: RiskTier
    expected_cases_ridge: float
    expected_cases_tree: float
    surge_ratio: float
    baseline_mean: float
    decision_rules: list[str]
    top_drivers: list[DriverAttribution]
    weather_summary: WeatherSummary
    resident_advisory: ResidentAdvisory
    what_if_applied: bool = False
