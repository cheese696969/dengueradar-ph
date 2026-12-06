"""Pydantic v2 schema package for DengueRadar PH."""

from app.schemas.diagnostics import DiagnosticsResponse
from app.schemas.dispatch import (
    BarangayDeckResponse,
    BarangayRiskItem,
    DispatchOptimizationRequest,
    DispatchOptimizationResponse,
    DispatchPriorityItem,
)
from app.schemas.locations import (
    GeocodeCandidate,
    GeocodeResponse,
    HealthResponse,
    LocationDetail,
    LocationsResponse,
    LocationSummary,
)
from app.schemas.predictions import (
    CoordPredictionRequest,
    DriverAttribution,
    PredictionMode,
    PredictionRequest,
    PredictionResponse,
    ResidentAdvisory,
    RiskTier,
    TrafficLight,
    WeatherSummary,
)

__all__ = [
    "BarangayDeckResponse",
    "BarangayRiskItem",
    "CoordPredictionRequest",
    "DiagnosticsResponse",
    "DispatchOptimizationRequest",
    "DispatchOptimizationResponse",
    "DispatchPriorityItem",
    "DriverAttribution",
    "GeocodeCandidate",
    "GeocodeResponse",
    "HealthResponse",
    "LocationDetail",
    "LocationSummary",
    "LocationsResponse",
    "PredictionMode",
    "PredictionRequest",
    "PredictionResponse",
    "ResidentAdvisory",
    "RiskTier",
    "TrafficLight",
    "WeatherSummary",
]
