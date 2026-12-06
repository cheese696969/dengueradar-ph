"""Model validation diagnostics endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.schemas.diagnostics import DiagnosticsResponse

router = APIRouter(tags=["diagnostics"])


@router.get("/diagnostics", response_model=DiagnosticsResponse)
async def get_diagnostics(request: Request) -> DiagnosticsResponse:
    diag = request.app.state.diagnostics
    return DiagnosticsResponse(
        feature_columns=diag["feature_columns"],
        split_cutoff=diag["split_cutoff"],
        tiers=diag["tiers"],
    )
