"""FastAPI application entry point for DengueRadar PH."""

from __future__ import annotations

import json
import os
from collections import Counter, defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.explainer import explain_decision_tree, explain_linear_drivers
from app.features import FEATURE_COLUMNS, SPATIAL_FEATURE_COLUMNS, compute_weather_features
from app.schemas import (
    BarangayDeckResponse,
    BarangayRiskItem,
    DiagnosticsResponse,
    DispatchOptimizationRequest,
    DispatchOptimizationResponse,
    DispatchPriorityItem,
    DriverAttribution,
    HealthResponse,
    LocationDetail,
    LocationsResponse,
    LocationSummary,
    PredictionRequest,
    PredictionResponse,
    ResidentAdvisory,
    RiskTier,
    TrafficLight,
    WeatherSummary,
)
from app.weather import (
    apply_what_if_deltas,
    fetch_open_meteo_daily,
    get_manila_today,
    summarize_forecast_outlook,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = REPO_ROOT / "artifacts"

RISK_TIERS_ORDER: tuple[RiskTier, ...] = (
    "Normal",
    "Breeding Watch",
    "Pre-Outbreak Alert",
    "Active Outbreak / Dispatch 4S",
)


def _prepare_spatial_state(
    locations: dict[str, Any],
    diagnostics: dict[str, Any],
) -> tuple[
    dict[str, dict[str, Any]],
    dict[str, dict[str, Any]],
    dict[str, list[dict[str, Any]]],
]:
    """Precompute fast city/barangay spatial & baseline lookups for startup."""
    raw_cities = locations["cities"]
    raw_barangays = locations["barangays"]

    adm3_baselines = diagnostics["tiers"]["adm3"]["location_baselines"]
    adm4_baselines = diagnostics["tiers"]["adm4"]["location_baselines"]

    # Compute median Tacloban density for PH083747043 (or any barangay with null pop)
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

    # Prepare barangay lookup with imputed pop_density & baseline_mean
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
        city_base = adm3_baselines.get(adm3, {"baseline_mean": 10.0, "baseline_std": 10.0, "baseline_q75": 12.0})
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

    # Precompute city-level spatial attributes matching build_features.py
    cities: dict[str, dict[str, Any]] = {}
    for adm3, c in raw_cities.items():
        items = barangays_by_city[adm3]
        areas = np.array([x["brgy_total_area"] for x in items], dtype=float)
        pops = np.array([x["pop_count_total"] for x in items], dtype=float)
        total_area = float(areas.sum())
        total_pop = float(pops.sum())

        bl = adm3_baselines.get(adm3, {"baseline_mean": 10.0, "baseline_std": 10.0, "baseline_q75": 12.0})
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

    return cities, barangays, dict(barangays_by_city)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load spatial lookup, joblib model bundles, and diagnostics once at startup."""
    with open(ARTIFACTS_DIR / "locations.json", "r", encoding="utf-8") as f:
        locations = json.load(f)
    with open(ARTIFACTS_DIR / "model_diagnostics.json", "r", encoding="utf-8") as f:
        diagnostics = json.load(f)

    models_adm3 = joblib.load(ARTIFACTS_DIR / "models_adm3.joblib")
    models_adm4 = joblib.load(ARTIFACTS_DIR / "models_adm4.joblib")
    cities, barangays, barangays_by_city = _prepare_spatial_state(locations, diagnostics)

    app.state.locations = locations
    app.state.diagnostics = diagnostics
    app.state.models_adm3 = models_adm3
    app.state.models_adm4 = models_adm4
    app.state.cities = cities
    app.state.barangays = barangays
    app.state.barangays_by_city = barangays_by_city
    app.state.http_client = httpx.AsyncClient(timeout=15.0)

    try:
        yield
    finally:
        await app.state.http_client.aclose()


app = FastAPI(
    title="DengueRadar PH API",
    description="White-box dengue outbreak forecasting and 4S dispatch optimizer for Philippine cities and barangays.",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins_env = os.getenv("CORS_ORIGINS", "*")
allow_origins = [o.strip() for o in cors_origins_env.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _classify_risk_tier(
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


def _build_resident_advisory(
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


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        models_loaded=bool(app.state.models_adm3 and app.state.models_adm4),
        cities_count=len(app.state.cities),
        barangays_count=len(app.state.barangays),
        feature_count=len(FEATURE_COLUMNS),
    )


@app.get("/api/locations", response_model=LocationsResponse)
async def get_locations(
    adm3_pcode: str | None = Query(default=None, description="Optional city adm3_pcode to include its barangays."),
) -> LocationsResponse:
    cities_out = [
        LocationSummary(
            adm3_pcode=c["adm3_pcode"],
            adm1_en=c["adm1_en"],
            adm2_en=c["adm2_en"],
            adm3_en=c["adm3_en"],
            centroid_lat=c["centroid_lat"],
            centroid_lon=c["centroid_lon"],
            pop_count_total=c["pop_count_total"],
            brgy_total_area=c["brgy_total_area"],
            barangay_count=c["barangay_count"],
            has_barangay_zoom=c["has_barangay_zoom"],
        )
        for c in sorted(app.state.cities.values(), key=lambda x: x["adm3_en"])
    ]

    barangays_out: list[LocationDetail] = []
    if adm3_pcode is not None:
        if adm3_pcode not in app.state.cities:
            raise HTTPException(status_code=404, detail=f"Unknown adm3_pcode: {adm3_pcode}")
        for b in sorted(app.state.barangays_by_city[adm3_pcode], key=lambda x: x["adm4_en"]):
            barangays_out.append(
                LocationDetail(
                    adm3_pcode=b["adm3_pcode"],
                    adm4_pcode=b["adm4_pcode"],
                    adm1_en=b["adm1_en"],
                    adm2_en=b["adm2_en"],
                    adm3_en=b["adm3_en"],
                    adm4_en=b["adm4_en"],
                    centroid_lat=b["centroid_lat"],
                    centroid_lon=b["centroid_lon"],
                    pop_count_total=b["pop_count_total"],
                    brgy_total_area=b["brgy_total_area"],
                    has_barangay_zoom=False,
                    pop_density=round(b["pop_density"], 4),
                    brgy_distance_to_coast=b["brgy_distance_to_coast"],
                    brgy_is_coastal=b["brgy_is_coastal"],
                    google_bldgs_density=b["google_bldgs_density"],
                    google_bldgs_pct_built_up_area=b["google_bldgs_pct_built_up_area"],
                    google_bldgs_count=b.get("google_bldgs_count"),
                    baseline_mean=b["baseline_mean"],
                    baseline_std=b["baseline_std"],
                    baseline_q75=b["baseline_q75"],
                )
            )

    return LocationsResponse(
        cities=cities_out,
        selected_adm3_pcode=adm3_pcode,
        barangays=barangays_out,
    )


@app.post("/api/predict", response_model=PredictionResponse)
async def predict(req: PredictionRequest) -> PredictionResponse:
    pcode = req.pcode.strip()
    if pcode in app.state.cities:
        tier = "adm3"
        loc = app.state.cities[pcode]
        bundle = app.state.models_adm3
        location_name = loc["adm3_en"]
    elif pcode in app.state.barangays:
        tier = "adm4"
        loc = app.state.barangays[pcode]
        bundle = app.state.models_adm4
        location_name = f"{loc['adm4_en']}, {loc['adm3_en']}"
    else:
        raise HTTPException(status_code=404, detail=f"Location pcode not found: {pcode}")

    try:
        daily_df = await fetch_open_meteo_daily(
            lat=loc["centroid_lat"],
            lon=loc["centroid_lon"],
            client=app.state.http_client,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Open-Meteo telemetry error: {exc}") from exc

    what_if_applied = any(
        d != 0.0 for d in (req.rainfall_delta_pct, req.temp_delta_c, req.humidity_delta_pct)
    )
    if what_if_applied:
        daily_df = apply_what_if_deltas(
            daily_df,
            rainfall_delta_pct=req.rainfall_delta_pct,
            temp_delta_c=req.temp_delta_c,
            humidity_delta_pct=req.humidity_delta_pct,
        )

    anchor_date = get_manila_today()
    weather_feats = compute_weather_features(daily_df, pd.Series([anchor_date]))

    feature_row = weather_feats.copy()
    for col in SPATIAL_FEATURE_COLUMNS:
        feature_row[col] = float(loc[col])
    feature_row = feature_row[FEATURE_COLUMNS]

    lr_model = bundle["logistic_regression"]
    dt_clf = bundle["decision_tree_classifier"]
    ridge_model = bundle["ridge_regressor"]
    dt_reg = bundle["decision_tree_regressor"]

    outbreak_prob_pct = round(float(lr_model.predict_proba(feature_row)[0, 1]) * 100.0, 2)
    tree_alert = int(dt_clf.predict(feature_row)[0])
    cases_ridge = round(float(max(0.0, np.expm1(ridge_model.predict(feature_row)[0]))), 2)
    cases_tree = round(float(max(0.0, np.expm1(dt_reg.predict(feature_row)[0]))), 2)

    baseline_mean = float(loc["baseline_mean"])
    avg_pred_cases = 0.5 * (cases_ridge + cases_tree)
    surge_ratio = round((avg_pred_cases + 1.0) / (baseline_mean + 1.0), 2)

    fc_pr_sum, fc_heavy_days, fc_outlook = summarize_forecast_outlook(daily_df, anchor_date)
    rainy_days_30d = int(round(float(feature_row["rainy_days_30d"].iloc[0])))

    risk_tier, traffic_light = _classify_risk_tier(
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
    advisory = _build_resident_advisory(location_name, risk_tier, traffic_light, weather_summary)

    return PredictionResponse(
        pcode=pcode,
        tier=tier,
        location_name=location_name,
        adm3_pcode=loc["adm3_pcode"],
        adm3_en=loc["adm3_en"],
        adm4_pcode=loc.get("adm4_pcode") if tier == "adm4" else None,
        adm4_en=loc.get("adm4_en") if tier == "adm4" else None,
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


async def _evaluate_city_barangays(adm3_pcode: str) -> tuple[pd.Timestamp, list[dict[str, Any]]]:
    """Fetch city Open-Meteo telemetry once and score all barangays in batch."""
    if adm3_pcode not in app.state.cities:
        raise HTTPException(status_code=404, detail=f"Unknown adm3_pcode: {adm3_pcode}")

    city = app.state.cities[adm3_pcode]
    brgys = app.state.barangays_by_city[adm3_pcode]

    try:
        daily_df = await fetch_open_meteo_daily(
            lat=city["centroid_lat"],
            lon=city["centroid_lon"],
            client=app.state.http_client,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Open-Meteo telemetry error: {exc}") from exc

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
    bundle = app.state.models_adm4

    probs_pct = np.round(bundle["logistic_regression"].predict_proba(X_batch)[:, 1] * 100.0, 2)
    tree_alerts = bundle["decision_tree_classifier"].predict(X_batch).astype(int)
    cases_ridge = np.round(np.maximum(0.0, np.expm1(bundle["ridge_regressor"].predict(X_batch))), 2)
    cases_tree = np.round(np.maximum(0.0, np.expm1(bundle["decision_tree_regressor"].predict(X_batch))), 2)

    scored: list[dict[str, Any]] = []
    for idx, b in enumerate(brgys):
        prob_pct = float(probs_pct[idx])
        alert = int(tree_alerts[idx])
        c_ridge = float(cases_ridge[idx])
        c_tree = float(cases_tree[idx])
        avg_cases = 0.5 * (c_ridge + c_tree)
        surge = round((avg_cases + 1.0) / (float(b["baseline_mean"]) + 1.0), 2)
        risk_tier, _ = _classify_risk_tier(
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


@app.get("/api/cities/{adm3_pcode}/barangay-deck", response_model=BarangayDeckResponse)
async def get_barangay_deck(adm3_pcode: str) -> BarangayDeckResponse:
    anchor_date, scored = await _evaluate_city_barangays(adm3_pcode)
    scored.sort(key=lambda x: (x["outbreak_probability_pct"], x["surge_ratio"]), reverse=True)

    counts = Counter(x["risk_tier"] for x in scored)
    tier_counts = {tier: int(counts.get(tier, 0)) for tier in RISK_TIERS_ORDER}

    return BarangayDeckResponse(
        adm3_pcode=adm3_pcode,
        adm3_en=app.state.cities[adm3_pcode]["adm3_en"],
        anchor_date=anchor_date.strftime("%Y-%m-%d"),
        tier_counts=tier_counts,
        barangays=[BarangayRiskItem(**item) for item in scored],
    )


@app.post("/api/cities/{adm3_pcode}/optimize-dispatch", response_model=DispatchOptimizationResponse)
async def optimize_dispatch(
    adm3_pcode: str,
    req: DispatchOptimizationRequest,
) -> DispatchOptimizationResponse:
    if req.adm3_pcode is not None and req.adm3_pcode != adm3_pcode:
        raise HTTPException(
            status_code=400,
            detail=f"Path adm3_pcode ({adm3_pcode}) does not match body adm3_pcode ({req.adm3_pcode}).",
        )

    anchor_date, scored = await _evaluate_city_barangays(adm3_pcode)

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
    top_n = scored[: req.available_teams]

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
        adm3_en=app.state.cities[adm3_pcode]["adm3_en"],
        anchor_date=anchor_date.strftime("%Y-%m-%d"),
        available_teams=req.available_teams,
        total_barangays_evaluated=len(scored),
        dispatches=dispatches,
    )


@app.get("/api/diagnostics", response_model=DiagnosticsResponse)
async def get_diagnostics() -> DiagnosticsResponse:
    diag = app.state.diagnostics
    return DiagnosticsResponse(
        feature_columns=diag["feature_columns"],
        split_cutoff=diag["split_cutoff"],
        tiers=diag["tiers"],
    )
