"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.schemas.locations import HealthResponse
from app.services.features import FEATURE_COLUMNS

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    state = request.app.state
    return HealthResponse(
        status="ok",
        models_loaded=bool(state.models_adm3 and state.models_adm4),
        cities_count=len(state.cities),
        barangays_count=len(state.barangays),
        feature_count=len(FEATURE_COLUMNS),
    )
