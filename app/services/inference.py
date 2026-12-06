"""Pure ML inference, Haversine proximity snapping, and advisory service."""

from __future__ import annotations

import math
from typing import Any

import httpx
import numpy as np
import pandas as pd

from app.schemas.predictions import (
    CoordPredictionRequest,
    DriverAttribution,
    PredictionMode,
    PredictionRequest,
    PredictionResponse,
    ResidentAdvisory,
    RiskTier,
    TrafficLight,
    WeatherSummary,
)
from app.services.explainer import explain_decision_tree, explain_linear_drivers
from app.services.features import FEATURE_COLUMNS, SPATIAL_FEATURE_COLUMNS, compute_weather_features
from app.services.weather import (
    apply_what_if_deltas,
    fetch_open_meteo_daily,
    get_manila_today,
    summarize_forecast_outlook,
)

EARTH_RADIUS_KM = 6371.0088


class LocationNotFoundError(LookupError):
    """Raised when a requested pcode cannot be resolved."""


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_KM * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def find_nearest_barangay(
    lat: float,
    lon: float,
    barangays: dict[str, dict[str, Any]],
) -> tuple[str, float]:
    """Return `(adm4_pcode, distance_km)` of the closest CCHAIN barangay centroid."""
    best_pcode = ""
    best_dist = float("inf")
    for adm4, b in barangays.items():
        d = haversine_km(lat, lon, float(b["centroid_lat"]), float(b["centroid_lon"]))
        if d < best_dist:
            best_dist = d
            best_pcode = adm4
    return best_pcode, best_dist


def classify_risk_tier(
    outbreak_prob_pct: float,
    tree_alert: int,
    surge_ratio: float,
    rainy_days_30d: int,
    forecast_14d_heavy_rain_days: int,
) -> tuple[RiskTier, TrafficLight]:
    if outbreak_prob_pct >= 70.0 or (tree_alert == 1 and surge_ratio >= 1.5):
        return "Active Outbreak / Dispatch 4S", "red"
    if outbreak_prob_pct >= 50.0 or tree_alert == 1 or surge_ratio >= 1.25:
        return "Pre-Outbreak Alert", "orange"
    if outbreak_prob_pct >= 30.0 or forecast_14d_heavy_rain_days >= 3 or rainy_days_30d >= 12:
        return "Breeding Watch", "yellow"
    return "Normal", "green"


def build_resident_advisory(
    location_name: str,
    risk_tier: RiskTier,
    traffic_light: TrafficLight,
    weather_summary: WeatherSummary,
) -> ResidentAdvisory:
    weather_narrative = (
        f"Over the past 30 days in {location_name}, rainfall totaled {weather_summary.pr_sum_30d:.1f} mm "
        f"across {weather_summary.rainy_days_30d} rainy days, with mean temperature {weather_summary.tave_mean_30d:.1f}°C "
        f"and {weather_summary.rh_mean_30d:.1f}% humidity. {weather_summary.forecast_14d_breeding_outlook}"
    )

    if risk_tier == "Active Outbreak / Dispatch 4S":
        headline = f"HIGH ALERT: Immediate 4S action and vector control recommended in {location_name}."
        checklist = [
            "Search & Destroy: Inspect and empty all flower vases, tires, gutters, and water drums every 3 days.",
            "Self-Protection: Wear long sleeves, use EPA-approved insect repellent, and install window screens.",
            "Seek Early Consultation: Visit your barangay health center immediately if fever lasts >2 days.",
            "Support Fogging / Spraying: Coordinate with LGU/CHO teams for targeted misting and larviciding.",
        ]
    elif risk_tier == "Pre-Outbreak Alert":
        headline = f"ELEVATED RISK: Pre-outbreak weather & breeding conditions detected in {location_name}."
        checklist = [
            "Search & Destroy: Conduct weekly community clean-up drives targeting stagnant rainwater containers.",
            "Self-Protection: Sleep under mosquito nets or screened rooms during daytime Aedes biting peaks.",
            "Seek Early Consultation: Monitor household members for fever, rash, or retro-orbital pain.",
            "Support Fogging / Spraying: Report persistent standing-water hotspots to your Barangay Health Emergency Response Team.",
        ]
    elif risk_tier == "Breeding Watch":
        headline = f"BREEDING WATCH: Recent or forecast rainfall favors Aedes mosquito breeding in {location_name}."
        checklist = [
            "Search & Destroy: Cover water storage drums tightly and scrub container walls to remove mosquito eggs.",
            "Self-Protection: Apply repellent during early morning and late afternoon outdoor activities.",
            "Seek Early Consultation: Avoid self-medicating with aspirin/NSAIDs if dengue-like fever develops.",
            "Support Fogging / Spraying: Keep drainage canals clear ahead of upcoming heavy rain.",
        ]
    else:
        headline = f"NORMAL WATCH: Routine household dengue prevention advised in {location_name}."
        checklist = [
            "Search & Destroy: Maintain weekly inspection of roof gutters, plant saucers, and pet water bowls.",
            "Self-Protection: Keep screens intact and eliminate shaded outdoor clutter.",
            "Seek Early Consultation: Consult a clinic promptly for unexplained high fever.",
            "Support Fogging / Spraying: Participate in scheduled barangay clean-up days.",
        ]

    return ResidentAdvisory(
        traffic_light=traffic_light,
        risk_tier=risk_tier,
        headline=headline,
        weather_narrative=weather_narrative,
        doh_4s_checklist=checklist,
    )


async def _run_model_prediction(
    *,
    bundle: dict[str, Any],
    spatial_source: dict[str, float | Any],
    baseline_mean: float,
    lat: float,
    lon: float,
    tier: str,
    prediction_mode: PredictionMode,
    is_weather_only_estimate: bool,
    snapped_distance_km: float | None,
    resolved_name: str,
    location_name: str,
    pcode: str | None,
    adm3_pcode: str | None,
    adm3_en: str | None,
    adm4_pcode: str | None,
    adm4_en: str | None,
    rainfall_delta_pct: float,
    temp_delta_c: float,
    humidity_delta_pct: float,
    http_client: httpx.AsyncClient,
) -> PredictionResponse:
    daily_df = await fetch_open_meteo_daily(lat=lat, lon=lon, client=http_client)

    what_if_applied = any(
        d != 0.0 for d in (rainfall_delta_pct, temp_delta_c, humidity_delta_pct)
    )
    if what_if_applied:
        daily_df = apply_what_if_deltas(
            daily_df,
            rainfall_delta_pct=rainfall_delta_pct,
            temp_delta_c=temp_delta_c,
            humidity_delta_pct=humidity_delta_pct,
        )

    anchor_date = get_manila_today()
    weather_feats = compute_weather_features(daily_df, pd.Series([anchor_date]))

    feature_row = weather_feats.copy()
    for col in SPATIAL_FEATURE_COLUMNS:
        feature_row[col] = float(spatial_source[col])
    feature_row = feature_row[FEATURE_COLUMNS]

    lr_model = bundle["logistic_regression"]
    dt_clf = bundle["decision_tree_classifier"]
    ridge_model = bundle["ridge_regressor"]
    dt_reg = bundle["decision_tree_regressor"]

    outbreak_prob_pct = round(float(lr_model.predict_proba(feature_row)[0, 1]) * 100.0, 2)
    tree_alert = int(dt_clf.predict(feature_row)[0])
    cases_ridge = round(float(max(0.0, np.expm1(ridge_model.predict(feature_row)[0]))), 2)
    cases_tree = round(float(max(0.0, np.expm1(dt_reg.predict(feature_row)[0]))), 2)

    avg_pred_cases = 0.5 * (cases_ridge + cases_tree)
    surge_ratio = round((avg_pred_cases + 1.0) / (baseline_mean + 1.0), 2)

    fc_pr_sum, fc_heavy_days, fc_outlook = summarize_forecast_outlook(daily_df, anchor_date)
    rainy_days_30d = int(round(float(feature_row["rainy_days_30d"].iloc[0])))

    risk_tier, traffic_light = classify_risk_tier(
        outbreak_prob_pct=outbreak_prob_pct,
        tree_alert=tree_alert,
        surge_ratio=surge_ratio,
        rainy_days_30d=rainy_days_30d,
        forecast_14d_heavy_rain_days=fc_heavy_days,
    )

    weather_summary = WeatherSummary(
        anchor_date=anchor_date.strftime("%Y-%m-%d"),
        pr_sum_14d=round(float(feature_row["pr_sum_14d"].iloc[0]), 2),
        pr_sum_30d=round(float(feature_row["pr_sum_30d"].iloc[0]), 2),
        pr_sum_60d=round(float(feature_row["pr_sum_60d"].iloc[0]), 2),
        pr_lag_31_60d=round(float(feature_row["pr_lag_31_60d"].iloc[0]), 2),
        rainy_days_30d=rainy_days_30d,
        tave_mean_30d=round(float(feature_row["tave_mean_30d"].iloc[0]), 2),
        rh_mean_30d=round(float(feature_row["rh_mean_30d"].iloc[0]), 2),
        warm_days_30d=int(round(float(feature_row["warm_days_30d"].iloc[0]))),
        humid_warm_days_30d=int(round(float(feature_row["humid_warm_days_30d"].iloc[0]))),
        forecast_14d_pr_sum=fc_pr_sum,
        forecast_14d_heavy_rain_days=fc_heavy_days,
        forecast_14d_breeding_outlook=fc_outlook,
    )

    rules = explain_decision_tree(dt_clf, feature_row, FEATURE_COLUMNS)
    drivers = [
        DriverAttribution(**d)
        for d in explain_linear_drivers(lr_model, feature_row, FEATURE_COLUMNS, top_k=5)
    ]
    advisory = build_resident_advisory(resolved_name, risk_tier, traffic_light, weather_summary)

    return PredictionResponse(
        pcode=pcode,
        tier=tier,  # type: ignore[arg-type]
        prediction_mode=prediction_mode,
        is_weather_only_estimate=is_weather_only_estimate,
        snapped_distance_km=snapped_distance_km,
        resolved_name=resolved_name,
        resolved_lat=round(float(lat), 6),
        resolved_lon=round(float(lon), 6),
        location_name=location_name,
        adm3_pcode=adm3_pcode,
        adm3_en=adm3_en,
        adm4_pcode=adm4_pcode,
        adm4_en=adm4_en,
        outbreak_probability_pct=outbreak_prob_pct,
        tree_alert=tree_alert,
        risk_tier=risk_tier,
        expected_cases_ridge=cases_ridge,
        expected_cases_tree=cases_tree,
        surge_ratio=surge_ratio,
        baseline_mean=round(baseline_mean, 2),
        decision_rules=rules,
        top_drivers=drivers,
        weather_summary=weather_summary,
        resident_advisory=advisory,
        what_if_applied=what_if_applied,
    )


async def predict_by_pcode(
    req: PredictionRequest,
    *,
    cities: dict[str, dict[str, Any]],
    barangays: dict[str, dict[str, Any]],
    models_adm3: dict[str, Any],
    models_adm4: dict[str, Any],
    http_client: httpx.AsyncClient,
    snapped_distance_km: float | None = None,
) -> PredictionResponse:
    """Run calibrated city or barangay prediction for a known PSGC pcode."""
    pcode = req.pcode.strip()
    if pcode in cities:
        loc = cities[pcode]
        location_name = str(loc["adm3_en"])
        return await _run_model_prediction(
            bundle=models_adm3,
            spatial_source=loc,
            baseline_mean=float(loc["baseline_mean"]),
            lat=float(loc["centroid_lat"]),
            lon=float(loc["centroid_lon"]),
            tier="adm3",
            prediction_mode="calibrated_city",
            is_weather_only_estimate=False,
            snapped_distance_km=snapped_distance_km,
            resolved_name=location_name,
            location_name=location_name,
            pcode=pcode,
            adm3_pcode=loc["adm3_pcode"],
            adm3_en=loc["adm3_en"],
            adm4_pcode=None,
            adm4_en=None,
            rainfall_delta_pct=req.rainfall_delta_pct,
            temp_delta_c=req.temp_delta_c,
            humidity_delta_pct=req.humidity_delta_pct,
            http_client=http_client,
        )

    if pcode in barangays:
        loc = barangays[pcode]
        location_name = f"{loc['adm4_en']}, {loc['adm3_en']}"
        return await _run_model_prediction(
            bundle=models_adm4,
            spatial_source=loc,
            baseline_mean=float(loc["baseline_mean"]),
            lat=float(loc["centroid_lat"]),
            lon=float(loc["centroid_lon"]),
            tier="adm4",
            prediction_mode="calibrated_barangay",
            is_weather_only_estimate=False,
            snapped_distance_km=snapped_distance_km,
            resolved_name=location_name,
            location_name=location_name,
            pcode=pcode,
            adm3_pcode=loc["adm3_pcode"],
            adm3_en=loc["adm3_en"],
            adm4_pcode=loc["adm4_pcode"],
            adm4_en=loc["adm4_en"],
            rainfall_delta_pct=req.rainfall_delta_pct,
            temp_delta_c=req.temp_delta_c,
            humidity_delta_pct=req.humidity_delta_pct,
            http_client=http_client,
        )

    raise LocationNotFoundError(f"Location pcode not found: {pcode}")


async def predict_by_coords(
    req: CoordPredictionRequest,
    *,
    cities: dict[str, dict[str, Any]],
    barangays: dict[str, dict[str, Any]],
    spatial_defaults: dict[str, float],
    models_adm3: dict[str, Any],
    models_adm4: dict[str, Any],
    http_client: httpx.AsyncClient,
    snap_radius_km: float = 3.0,
) -> PredictionResponse:
    """Predict risk for arbitrary coordinates with <= 3.0 km barangay proximity snapping."""
    nearest_pcode, dist_km = find_nearest_barangay(req.lat, req.lon, barangays)
    rounded_dist = round(dist_km, 2)

    if nearest_pcode and dist_km <= snap_radius_km:
        pcode_req = PredictionRequest(
            pcode=nearest_pcode,
            rainfall_delta_pct=req.rainfall_delta_pct,
            temp_delta_c=req.temp_delta_c,
            humidity_delta_pct=req.humidity_delta_pct,
        )
        return await predict_by_pcode(
            pcode_req,
            cities=cities,
            barangays=barangays,
            models_adm3=models_adm3,
            models_adm4=models_adm4,
            http_client=http_client,
            snapped_distance_km=rounded_dist,
        )

    resolved_name = (req.label or "").strip() or f"Pin ({req.lat:.4f}, {req.lon:.4f})"
    return await _run_model_prediction(
        bundle=models_adm3,
        spatial_source=spatial_defaults,
        baseline_mean=float(spatial_defaults["baseline_mean"]),
        lat=req.lat,
        lon=req.lon,
        tier="adm3",
        prediction_mode="weather_only_estimate",
        is_weather_only_estimate=True,
        snapped_distance_km=rounded_dist,
        resolved_name=resolved_name,
        location_name=resolved_name,
        pcode=None,
        adm3_pcode=None,
        adm3_en=None,
        adm4_pcode=None,
        adm4_en=None,
        rainfall_delta_pct=req.rainfall_delta_pct,
        temp_delta_c=req.temp_delta_c,
        humidity_delta_pct=req.humidity_delta_pct,
        http_client=http_client,
    )
