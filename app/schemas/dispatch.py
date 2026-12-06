"""Barangay deck and LGU 4S dispatch optimization Pydantic schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.predictions import RiskTier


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
