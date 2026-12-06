"""Pydantic v2 request and response schemas for DengueRadar PH FastAPI service."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

RiskTier = Literal[
    "Normal",
    "Breeding Watch",
    "Pre-Outbreak Alert",
    "Active Outbreak / Dispatch 4S",
]
TrafficLight = Literal["green", "yellow", "orange", "red"]


class HealthResponse(BaseModel):
    status: str
    models_loaded: bool
    cities_count: int
    barangays_count: int
    feature_count: int


class LocationSummary(BaseModel):
    adm3_pcode: str
    adm4_pcode: str | None = None
    adm1_en: str
    adm2_en: str
    adm3_en: str
    adm4_en: str | None = None
    centroid_lat: float
    centroid_lon: float
    pop_count_total: float | None = None
    brgy_total_area: float
    barangay_count: int | None = None
    has_barangay_zoom: bool = True


class LocationDetail(LocationSummary):
    pop_density: float
    brgy_distance_to_coast: float
    brgy_is_coastal: float
    google_bldgs_density: float
    google_bldgs_pct_built_up_area: float
    google_bldgs_count: float | None = None
    baseline_mean: float | None = None
    baseline_std: float | None = None
    baseline_q75: float | None = None


class LocationsResponse(BaseModel):
    cities: list[LocationSummary]
    selected_adm3_pcode: str | None = None
    barangays: list[LocationDetail] = Field(default_factory=list)


class PredictionRequest(BaseModel):
    pcode: str = Field(..., description="City (adm3_pcode) or Barangay (adm4_pcode) code.")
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
    pcode: str
    tier: Literal["adm3", "adm4"]
    location_name: str
    adm3_pcode: str
    adm3_en: str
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


class BarangayRiskItem(BaseModel):
    adm4_pcode: str
    adm4_en: str
    centroid_lat: float
    centroid_lon: float
    pop_count_total: float
    pop_density: float
    google_bldgs_density: float
    outbreak_probability_pct: float
    tree_alert: int
    risk_tier: RiskTier
    expected_cases_ridge: float
    expected_cases_tree: float
    surge_ratio: float


class BarangayDeckResponse(BaseModel):
    adm3_pcode: str
    adm3_en: str
    anchor_date: str
    tier_counts: dict[str, int]
    barangays: list[BarangayRiskItem]


class DispatchOptimizationRequest(BaseModel):
    adm3_pcode: str | None = None
    available_teams: int = Field(..., ge=1, le=200)


class DispatchPriorityItem(BaseModel):
    rank: int
    adm4_pcode: str
    adm4_en: str
    centroid_lat: float
    centroid_lon: float
    pop_count_total: float
    pop_density: float
    google_bldgs_density: float
    outbreak_probability_pct: float
    surge_ratio: float
    risk_tier: RiskTier
    priority_score: float
    recommended_action: str


class DispatchOptimizationResponse(BaseModel):
    adm3_pcode: str
    adm3_en: str
    anchor_date: str
    available_teams: int
    total_barangays_evaluated: int
    dispatches: list[DispatchPriorityItem]


class DiagnosticsResponse(BaseModel):
    feature_columns: list[str]
    split_cutoff: str
    tiers: dict[str, Any]
