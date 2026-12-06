"""Prediction endpoints for PSGC pcodes and arbitrary pin-drop coordinates."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Request

from app.schemas.predictions import (
    CoordPredictionRequest,
    PredictionRequest,
    PredictionResponse,
)
from app.services.inference import (
    LocationNotFoundError,
    predict_by_coords,
    predict_by_pcode,
)

router = APIRouter(tags=["predictions"])


@router.post("/predict", response_model=PredictionResponse)
async def predict(req: PredictionRequest, request: Request) -> PredictionResponse:
    state = request.app.state
    try:
        return await predict_by_pcode(
            req,
            cities=state.cities,
            barangays=state.barangays,
            models_adm3=state.models_adm3,
            models_adm4=state.models_adm4,
            http_client=state.http_client,
        )
    except LocationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Open-Meteo telemetry error: {exc}") from exc


@router.post("/predict-coords", response_model=PredictionResponse)
async def predict_coords(req: CoordPredictionRequest, request: Request) -> PredictionResponse:
    state = request.app.state
    try:
        return await predict_by_coords(
            req,
            cities=state.cities,
            barangays=state.barangays,
            spatial_defaults=state.spatial_defaults,
            models_adm3=state.models_adm3,
            models_adm4=state.models_adm4,
            http_client=state.http_client,
            snap_radius_km=state.settings.snap_radius_km,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Open-Meteo telemetry error: {exc}") from exc
