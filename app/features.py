"""Backwards-compatible re-export shim for `app.services.features`."""

from app.services.features import (
    FEATURE_COLUMNS,
    REQUIRED_DAILY_COLUMNS,
    SPATIAL_FEATURE_COLUMNS,
    WEATHER_FEATURE_COLUMNS,
    compute_weather_features,
)

__all__ = [
    "FEATURE_COLUMNS",
    "REQUIRED_DAILY_COLUMNS",
    "SPATIAL_FEATURE_COLUMNS",
    "WEATHER_FEATURE_COLUMNS",
    "compute_weather_features",
]
