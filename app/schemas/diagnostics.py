"""Model diagnostics and benchmark Pydantic schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class DiagnosticsResponse(BaseModel):
    feature_columns: list[str]
    split_cutoff: str
    tiers: dict[str, Any]
