"""Pure city-level barangay deck scoring and 4S dispatch optimization service."""

from __future__ import annotations

from collections import Counter
from typing import Any

import httpx
import numpy as np
import pandas as pd

from app.schemas.dispatch import (
    BarangayDeckResponse,
    BarangayRiskItem,
    DispatchOptimizationResponse,
    DispatchPriorityItem,
)
from app.schemas.predictions import RiskTier
from app.services.features import FEATURE_COLUMNS, SPATIAL_FEATURE_COLUMNS, compute_weather_features
from app.services.inference import LocationNotFoundError, classify_risk_tier
from app.services.weather import (
    fetch_open_meteo_daily,
    get_manila_today,
    summarize_forecast_outlook,
)

RISK_TIERS_ORDER: tuple[RiskTier, ...] = (
    "Normal",
    "Breeding Watch",
    "Pre-Outbreak Alert",
    "Active Outbreak / Dispatch 4S",
)


async def evaluate_city_barangays(
    adm3_pcode: str,
    *,
    cities: dict[str, dict[str, Any]],
    barangays_by_city: dict[str, list[dict[str, Any]]],
    models_adm4: dict[str, Any],
    http_client: httpx.AsyncClient,
) -> tuple[pd.Timestamp, list[dict[str, Any]]]:
    """Fetch city Open-Meteo telemetry once and score all barangays in batch."""
    if adm3_pcode not in cities:
        raise LocationNotFoundError(f"Unknown adm3_pcode: {adm3_pcode}")

    city = cities[adm3_pcode]
    brgys = barangays_by_city[adm3_pcode]

    daily_df = await fetch_open_meteo_daily(
        lat=float(city["centroid_lat"]),
        lon=float(city["centroid_lon"]),
        client=http_client,
    )

    anchor_date = get_manila_today()
    weather_feats = compute_weather_features(daily_df, pd.Series([anchor_date]))
    _, fc_heavy_days, _ = summarize_forecast_outlook(daily_df, anchor_date)
    rainy_days_30d = int(round(float(weather_feats["rainy_days_30d"].iloc[0])))

    weather_row = weather_feats.iloc[0].to_dict()
    rows = []
    for b in brgys:
        row = dict(weather_row)
        for col in SPATIAL_FEATURE_COLUMNS:
            row[col] = float(b[col])
        rows.append(row)

    X_batch = pd.DataFrame(rows)[FEATURE_COLUMNS]

    probs_pct = np.round(models_adm4["logistic_regression"].predict_proba(X_batch)[:, 1] * 100.0, 2)
    tree_alerts = models_adm4["decision_tree_classifier"].predict(X_batch).astype(int)
    cases_ridge = np.round(np.maximum(0.0, np.expm1(models_adm4["ridge_regressor"].predict(X_batch))), 2)
    cases_tree = np.round(np.maximum(0.0, np.expm1(models_adm4["decision_tree_regressor"].predict(X_batch))), 2)

    scored: list[dict[str, Any]] = []
    for idx, b in enumerate(brgys):
        prob_pct = float(probs_pct[idx])
        alert = int(tree_alerts[idx])
        c_ridge = float(cases_ridge[idx])
        c_tree = float(cases_tree[idx])
        avg_cases = 0.5 * (c_ridge + c_tree)
        surge = round((avg_cases + 1.0) / (float(b["baseline_mean"]) + 1.0), 2)
        risk_tier, _ = classify_risk_tier(
            outbreak_prob_pct=prob_pct,
            tree_alert=alert,
            surge_ratio=surge,
            rainy_days_30d=rainy_days_30d,
            forecast_14d_heavy_rain_days=fc_heavy_days,
        )
        scored.append(
            {
                "adm4_pcode": b["adm4_pcode"],
                "adm4_en": b["adm4_en"],
                "centroid_lat": b["centroid_lat"],
                "centroid_lon": b["centroid_lon"],
                "pop_count_total": b["pop_count_total"],
                "pop_density": round(b["pop_density"], 4),
                "google_bldgs_density": b["google_bldgs_density"],
                "outbreak_probability_pct": prob_pct,
                "tree_alert": alert,
                "risk_tier": risk_tier,
                "expected_cases_ridge": c_ridge,
                "expected_cases_tree": c_tree,
                "surge_ratio": surge,
            }
        )

    return anchor_date, scored


async def build_barangay_deck(
    adm3_pcode: str,
    *,
    cities: dict[str, dict[str, Any]],
    barangays_by_city: dict[str, list[dict[str, Any]]],
    models_adm4: dict[str, Any],
    http_client: httpx.AsyncClient,
) -> BarangayDeckResponse:
    anchor_date, scored = await evaluate_city_barangays(
        adm3_pcode,
        cities=cities,
        barangays_by_city=barangays_by_city,
        models_adm4=models_adm4,
        http_client=http_client,
    )
    scored.sort(key=lambda x: (x["outbreak_probability_pct"], x["surge_ratio"]), reverse=True)
    counts = Counter(x["risk_tier"] for x in scored)
    tier_counts = {tier: int(counts.get(tier, 0)) for tier in RISK_TIERS_ORDER}

    return BarangayDeckResponse(
        adm3_pcode=adm3_pcode,
        adm3_en=cities[adm3_pcode]["adm3_en"],
        anchor_date=anchor_date.strftime("%Y-%m-%d"),
        tier_counts=tier_counts,
        barangays=[BarangayRiskItem(**item) for item in scored],
    )


async def optimize_city_dispatch(
    adm3_pcode: str,
    available_teams: int,
    *,
    cities: dict[str, dict[str, Any]],
    barangays_by_city: dict[str, list[dict[str, Any]]],
    models_adm4: dict[str, Any],
    http_client: httpx.AsyncClient,
) -> DispatchOptimizationResponse:
    anchor_date, scored = await evaluate_city_barangays(
        adm3_pcode,
        cities=cities,
        barangays_by_city=barangays_by_city,
        models_adm4=models_adm4,
        http_client=http_client,
    )

    max_pop_dens = max((x["pop_density"] for x in scored), default=1.0) or 1.0
    max_bldg_dens = max((x["google_bldgs_density"] for x in scored), default=1.0) or 1.0

    for item in scored:
        prob_norm = item["outbreak_probability_pct"] / 100.0
        surge_norm = min(item["surge_ratio"] / 3.0, 1.0)
        pop_norm = item["pop_density"] / max_pop_dens
        bldg_norm = item["google_bldgs_density"] / max_bldg_dens
        score = 100.0 * (0.45 * prob_norm + 0.25 * surge_norm + 0.15 * pop_norm + 0.15 * bldg_norm)
        item["priority_score"] = round(score, 2)

        if item["risk_tier"] == "Active Outbreak / Dispatch 4S":
            item["recommended_action"] = "Deploy 4S larviciding, targeted misting & fever surveillance team"
        elif item["risk_tier"] == "Pre-Outbreak Alert":
            item["recommended_action"] = "Dispatch search-and-destroy clean-up crew & container inspection"
        elif item["risk_tier"] == "Breeding Watch":
            item["recommended_action"] = "Pre-position larvicide & issue barangay 4S advisory"
        else:
            item["recommended_action"] = "Routine barangay source-reduction monitoring"

    scored.sort(key=lambda x: x["priority_score"], reverse=True)
    top_n = scored[:available_teams]

    dispatches = [
        DispatchPriorityItem(
            rank=idx + 1,
            adm4_pcode=item["adm4_pcode"],
            adm4_en=item["adm4_en"],
            centroid_lat=item["centroid_lat"],
            centroid_lon=item["centroid_lon"],
            pop_count_total=item["pop_count_total"],
            pop_density=item["pop_density"],
            google_bldgs_density=item["google_bldgs_density"],
            outbreak_probability_pct=item["outbreak_probability_pct"],
            surge_ratio=item["surge_ratio"],
            risk_tier=item["risk_tier"],
            priority_score=item["priority_score"],
            recommended_action=item["recommended_action"],
        )
        for idx, item in enumerate(top_n)
    ]

    return DispatchOptimizationResponse(
        adm3_pcode=adm3_pcode,
        adm3_en=cities[adm3_pcode]["adm3_en"],
        anchor_date=anchor_date.strftime("%Y-%m-%d"),
        available_teams=available_teams,
        total_barangays_evaluated=len(scored),
        dispatches=dispatches,
    )
