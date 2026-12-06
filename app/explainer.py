"""Backwards-compatible re-export shim for `app.services.explainer`."""

from app.services.explainer import (
    FEATURE_METADATA,
    explain_decision_tree,
    explain_linear_drivers,
)

__all__ = [
    "FEATURE_METADATA",
    "explain_decision_tree",
    "explain_linear_drivers",
]
