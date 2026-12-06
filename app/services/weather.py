"""Async Open-Meteo weather telemetry fetcher, TTL cache, and What-If simulator."""

from __future__ import annotations

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import pandas as pd
from cachetools import TTLCache

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
MANILA_TZ = ZoneInfo("Asia/Manila")

# 3-hour TTL cache (10800s) to minimize outbound Open-Meteo calls on Azure App Service F1
WEATHER_CACHE: TTLCache[tuple[float, float], pd.DataFrame] = TTLCache(
    maxsize=256,
    ttl=10800,
)
_CACHE_LOCK = asyncio.Lock()


def get_manila_today() -> pd.Timestamp:
    """Return today's date normalized in Asia/Manila timezone."""
    now_mnl = datetime.now(MANILA_TZ)
    return pd.Timestamp(year=now_mnl.year, month=now_mnl.month, day=now_mnl.day)


def normalize_open_meteo_daily(payload: dict) -> pd.DataFrame:
    """Normalize Open-Meteo JSON `daily` object into `['date', 'tave', 'tmin', 'tmax', 'pr', 'rh']`."""
    daily = payload.get("daily")
    if not daily or "time" not in daily:
        raise ValueError("Open-Meteo response missing 'daily.time' payload.")

    df = pd.DataFrame(
        {
            "date": pd.to_datetime(daily["time"]).normalize(),
            "tave": pd.to_numeric(daily.get("temperature_2m_mean"), errors="coerce"),
            "tmin": pd.to_numeric(daily.get("temperature_2m_min"), errors="coerce"),
            "tmax": pd.to_numeric(daily.get("temperature_2m_max"), errors="coerce"),
            "pr": pd.to_numeric(daily.get("precipitation_sum"), errors="coerce"),
            "rh": pd.to_numeric(daily.get("relative_humidity_2m_mean"), errors="coerce"),
        }
    )
    df = df.sort_values("date").reset_index(drop=True)
    df["pr"] = df["pr"].fillna(0.0)
    for col in ("tave", "tmin", "tmax", "rh"):
        df[col] = df[col].ffill().bfill()
    return df[["date", "tave", "tmin", "tmax", "pr", "rh"]]


async def fetch_open_meteo_daily(
    lat: float,
    lon: float,
    client: httpx.AsyncClient | None = None,
) -> pd.DataFrame:
    """Fetch 61 past days + 14 forecast days of daily weather from Open-Meteo with TTL caching."""
    cache_key = (round(float(lat), 3), round(float(lon), 3))
    async with _CACHE_LOCK:
        cached = WEATHER_CACHE.get(cache_key)
        if cached is not None:
            return cached.copy()

    params = {
        "latitude": round(float(lat), 4),
        "longitude": round(float(lon), 4),
        "past_days": 61,
        "forecast_days": 14,
        "timezone": "Asia/Manila",
        "daily": (
            "temperature_2m_mean,temperature_2m_min,temperature_2m_max,"
            "precipitation_sum,relative_humidity_2m_mean"
        ),
    }

    if client is not None:
        resp = await client.get(OPEN_METEO_URL, params=params)
        resp.raise_for_status()
        payload = resp.json()
    else:
        async with httpx.AsyncClient(timeout=15.0) as tmp_client:
            resp = await tmp_client.get(OPEN_METEO_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()

    daily_df = normalize_open_meteo_daily(payload)
    async with _CACHE_LOCK:
        WEATHER_CACHE[cache_key] = daily_df
    return daily_df.copy()


def apply_what_if_deltas(
    daily_df: pd.DataFrame,
    rainfall_delta_pct: float = 0.0,
    temp_delta_c: float = 0.0,
    humidity_delta_pct: float = 0.0,
) -> pd.DataFrame:
    """Apply What-If climate stress-test perturbations to daily weather observations."""
    df = daily_df.copy()
    if rainfall_delta_pct != 0.0:
        df["pr"] = np.clip(df["pr"] * (1.0 + rainfall_delta_pct / 100.0), 0.0, None)
    if temp_delta_c != 0.0:
        df["tave"] = df["tave"] + temp_delta_c
        df["tmin"] = df["tmin"] + temp_delta_c
        df["tmax"] = df["tmax"] + temp_delta_c
    if humidity_delta_pct != 0.0:
        df["rh"] = np.clip(df["rh"] * (1.0 + humidity_delta_pct / 100.0), 0.0, 100.0)
    return df


def summarize_forecast_outlook(daily_df: pd.DataFrame, anchor_date: pd.Timestamp) -> tuple[float, int, str]:
    """Summarize the 14-day forward precipitation outlook from Open-Meteo forecast rows."""
    fc = daily_df[daily_df["date"] >= anchor_date].head(14)
    if fc.empty:
        return 0.0, 0, "No forward forecast window available."

    pr_sum = float(fc["pr"].sum())
    heavy_rain_days = int((fc["pr"] >= 10.0).sum())
    rainy_days = int((fc["pr"] > 1.0).sum())

    if heavy_rain_days >= 4 or pr_sum >= 150.0:
        outlook = (
            f"High mosquito-breeding outlook: {pr_sum:.1f} mm rain forecast over the next 14 days "
            f"({heavy_rain_days} heavy-rain days >= 10 mm), increasing stagnant water risk."
        )
    elif rainy_days >= 5 or pr_sum >= 60.0:
        outlook = (
            f"Moderate breeding outlook: {pr_sum:.1f} mm rain forecast across {rainy_days} rainy days "
            f"in the next 14 days; monitor outdoor containers."
        )
    else:
        outlook = (
            f"Low near-term rainfall outlook: {pr_sum:.1f} mm across {rainy_days} rainy days "
            f"in the next 14 days; focus on stored household water containers."
        )
    return round(pr_sum, 2), heavy_rain_days, outlook
