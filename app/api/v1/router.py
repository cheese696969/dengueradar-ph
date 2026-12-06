"""Aggregated API v1 router."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import diagnostics, dispatch, health, locations, predictions

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(locations.router)
api_router.include_router(predictions.router)
api_router.include_router(dispatch.router)
api_router.include_router(diagnostics.router)
