"""Barangay risk deck and LGU 4S dispatch optimization endpoints."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Request

from app.schemas.dispatch import (
    BarangayDeckResponse,
    DispatchOptimizationRequest,
    DispatchOptimizationResponse,
)
from app.services.inference import LocationNotFoundError
from app.services.optimizer import build_barangay_deck, optimize_city_dispatch

router = APIRouter(tags=["dispatch"])


@router.get("/cities/{adm3_pcode}/barangay-deck", response_model=BarangayDeckResponse)
async def get_barangay_deck(adm3_pcode: str, request: Request) -> BarangayDeckResponse:
    state = request.app.state
    try:
        return await build_barangay_deck(
            adm3_pcode,
            cities=state.cities,
            barangays_by_city=state.barangays_by_city,
            models_adm4=state.models_adm4,
            http_client=state.http_client,
        )
    except LocationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Open-Meteo telemetry error: {exc}") from exc


@router.post("/cities/{adm3_pcode}/optimize-dispatch", response_model=DispatchOptimizationResponse)
async def optimize_dispatch(
    adm3_pcode: str,
    req: DispatchOptimizationRequest,
    request: Request,
) -> DispatchOptimizationResponse:
    if req.adm3_pcode is not None and req.adm3_pcode != adm3_pcode:
        raise HTTPException(
            status_code=400,
            detail=f"Path adm3_pcode ({adm3_pcode}) does not match body adm3_pcode ({req.adm3_pcode}).",
        )

    state = request.app.state
    try:
        return await optimize_city_dispatch(
            adm3_pcode,
            req.available_teams,
            cities=state.cities,
            barangays_by_city=state.barangays_by_city,
            models_adm4=state.models_adm4,
            http_client=state.http_client,
        )
    except LocationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Open-Meteo telemetry error: {exc}") from exc
