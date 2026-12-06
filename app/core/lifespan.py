"""FastAPI lifespan manager loading ML artifacts and spatial lookups into app.state."""

from __future__ import annotations

import json
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Any

import httpx
import joblib
import numpy as np
from fastapi import FastAPI

from app.core.config import settings


def _prepare_spatial_state(
    locations: dict[str, Any],
    diagnostics: dict[str, Any],
) -> tuple[
    dict[str, dict[str, Any]],
    dict[str, dict[str, Any]],
    dict[str, list[dict[str, Any]]],
    dict[str, float],
]:
    """Precompute fast city/barangay lookups and median spatial defaults."""
    raw_cities = locations["cities"]
    raw_barangays = locations["barangays"]

    adm3_baselines = diagnostics["tiers"]["adm3"]["location_baselines"]
    adm4_baselines = diagnostics["tiers"]["adm4"]["location_baselines"]

    by_city_raw: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for b in raw_barangays.values():
        by_city_raw[b["adm3_pcode"]].append(b)

    city_median_density: dict[str, float] = {}
    for adm3, items in by_city_raw.items():
        dens = [
            x["pop_count_total"] / x["brgy_total_area"]
            for x in items
            if x.get("pop_count_total") is not None and x.get("brgy_total_area", 0) > 0
        ]
        city_median_density[adm3] = float(np.median(dens)) if dens else 0.0

    barangays: dict[str, dict[str, Any]] = {}
    barangays_by_city: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for adm4, b in raw_barangays.items():
        adm3 = b["adm3_pcode"]
        area = float(b["brgy_total_area"])
        pop = b.get("pop_count_total")
        if pop is None:
            pop_dens = city_median_density.get(adm3, 0.0)
            pop_val = round(pop_dens * area, 2)
        else:
            pop_val = float(pop)
            pop_dens = pop_val / area if area > 0 else 0.0

        city_pop = float(raw_cities[adm3]["pop_count_total"] or 1.0)
        city_base = adm3_baselines.get(
            adm3, {"baseline_mean": 10.0, "baseline_std": 10.0, "baseline_q75": 12.0}
        )
        if adm4 in adm4_baselines:
            bl = adm4_baselines[adm4]
        else:
            share = pop_val / city_pop if city_pop > 0 else 0.0
            est_mean = max(0.5, float(city_base["baseline_mean"]) * share)
            bl = {
                "baseline_mean": round(est_mean, 4),
                "baseline_std": round(est_mean * 1.5, 4),
                "baseline_q75": round(est_mean * 1.25, 4),
            }

        entry = {
            **b,
            "pop_count_total": pop_val,
            "pop_density": pop_dens,
            "brgy_is_coastal": float(bool(b["brgy_is_coastal"])),
            "baseline_mean": float(bl["baseline_mean"]),
            "baseline_std": float(bl["baseline_std"]),
            "baseline_q75": float(bl["baseline_q75"]),
        }
        barangays[adm4] = entry
        barangays_by_city[adm3].append(entry)

    cities: dict[str, dict[str, Any]] = {}
    for adm3, c in raw_cities.items():
        items = barangays_by_city[adm3]
        areas = np.array([x["brgy_total_area"] for x in items], dtype=float)
        pops = np.array([x["pop_count_total"] for x in items], dtype=float)
        total_area = float(areas.sum())
        total_pop = float(pops.sum())

        bl = adm3_baselines.get(
            adm3, {"baseline_mean": 10.0, "baseline_std": 10.0, "baseline_q75": 12.0}
        )
        cities[adm3] = {
            **c,
            "pop_count_total": round(total_pop, 2),
            "brgy_total_area": round(total_area, 4),
            "pop_density": total_pop / total_area if total_area > 0 else 0.0,
            "brgy_distance_to_coast": float(
                np.average([x["brgy_distance_to_coast"] for x in items], weights=pops)
            ),
            "brgy_is_coastal": float(
                np.average([x["brgy_is_coastal"] for x in items], weights=pops)
            ),
            "google_bldgs_density": float(
                np.average([x["google_bldgs_density"] for x in items], weights=areas)
            ),
            "google_bldgs_pct_built_up_area": float(
                np.average([x["google_bldgs_pct_built_up_area"] for x in items], weights=areas)
            ),
            "baseline_mean": float(bl["baseline_mean"]),
            "baseline_std": float(bl["baseline_std"]),
            "baseline_q75": float(bl["baseline_q75"]),
            "has_barangay_zoom": len(items) > 0,
        }

    # Median spatial defaults across all CCHAIN cities (for weather-only pin-drop estimates)
    city_vals = list(cities.values())
    spatial_defaults = {
        "pop_density": float(np.median([c["pop_density"] for c in city_vals])),
        "brgy_total_area": float(np.median([c["brgy_total_area"] for c in city_vals])),
        "brgy_distance_to_coast": float(np.median([c["brgy_distance_to_coast"] for c in city_vals])),
        "brgy_is_coastal": float(np.median([c["brgy_is_coastal"] for c in city_vals])),
        "google_bldgs_density": float(np.median([c["google_bldgs_density"] for c in city_vals])),
        "google_bldgs_pct_built_up_area": float(
            np.median([c["google_bldgs_pct_built_up_area"] for c in city_vals])
        ),
        "baseline_mean": float(np.median([c["baseline_mean"] for c in city_vals])),
    }

    return cities, barangays, dict(barangays_by_city), spatial_defaults


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load spatial lookup, joblib model bundles, and diagnostics once at startup."""
    with open(settings.locations_path, "r", encoding="utf-8") as f:
        locations = json.load(f)
    with open(settings.diagnostics_path, "r", encoding="utf-8") as f:
        diagnostics = json.load(f)

    models_adm3 = joblib.load(settings.models_adm3_path)
    models_adm4 = joblib.load(settings.models_adm4_path)
    cities, barangays, barangays_by_city, spatial_defaults = _prepare_spatial_state(
        locations, diagnostics
    )

    app.state.settings = settings
    app.state.locations = locations
    app.state.diagnostics = diagnostics
    app.state.models_adm3 = models_adm3
    app.state.models_adm4 = models_adm4
    app.state.cities = cities
    app.state.barangays = barangays
    app.state.barangays_by_city = barangays_by_city
    app.state.spatial_defaults = spatial_defaults
    app.state.http_client = httpx.AsyncClient(timeout=15.0)

    try:
        yield
    finally:
        await app.state.http_client.aclose()
