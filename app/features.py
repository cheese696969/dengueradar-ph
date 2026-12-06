"""Shared weather and seasonality feature engineering for DengueRadar PH.

Used identically by offline training (`training/scripts/build_features.py`) and
live Open-Meteo inference (`app/`) to prevent training-serving skew.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

WEATHER_FEATURE_COLUMNS: list[str] = [
    # Trailing rainfall & wetness windows (14d, 30d, 60d)
    "pr_sum_14d",
    "pr_sum_30d",
    "pr_sum_60d",
    "pr_max_14d",
    "pr_max_30d",
    "rainy_days_14d",
    "rainy_days_30d",
    "rainy_days_60d",
    "pr_lag_31_60d",
    # Trailing warmth & incubation windows (14d, 30d, 60d)
    "tave_mean_14d",
    "tave_mean_30d",
    "tave_mean_60d",
    "tmin_mean_30d",
    "tmax_mean_30d",
    "warm_days_30d",
    # Humidity & breeding-comfort windows (14d, 30d, 60d)
    "rh_mean_14d",
    "rh_mean_30d",
    "rh_mean_60d",
    "humid_warm_days_30d",
    # Cyclical & monsoon seasonality (from anchor_date)
    "month",
    "month_sin",
    "month_cos",
    "is_habagat",
    "is_amihan",
]

SPATIAL_FEATURE_COLUMNS: list[str] = [
    "pop_density",
    "brgy_total_area",
    "brgy_distance_to_coast",
    "brgy_is_coastal",
    "google_bldgs_density",
    "google_bldgs_pct_built_up_area",
]

# Explicit ordered feature list shared between offline training and FastAPI inference
FEATURE_COLUMNS: list[str] = WEATHER_FEATURE_COLUMNS + SPATIAL_FEATURE_COLUMNS

REQUIRED_DAILY_COLUMNS: tuple[str, ...] = ("date", "tave", "tmin", "tmax", "pr", "rh")


def compute_weather_features(
    daily_df: pd.DataFrame,
    anchor_dates: pd.Series,
) -> pd.DataFrame:
    """Compute strictly trailing weather and seasonality features per anchor_date.

    For each date in ``anchor_dates``, all rolling weather aggregations are
    computed strictly over calendar days prior to ``anchor_date`` (``[t - W, t - 1]``);
    observations on or after ``anchor_date`` are never used.

    Parameters
    ----------
    daily_df:
        Daily weather DataFrame for a single location containing columns
        ``date``, ``tave``, ``tmin``, ``tmax``, ``pr``, and ``rh``.
    anchor_dates:
        Series of anchor dates (datetime-like or ISO strings) at which to
        evaluate features.

    Returns
    -------
    pd.DataFrame
        DataFrame aligned to ``anchor_dates.index`` with columns in
        ``WEATHER_FEATURE_COLUMNS``.
    """
    missing_cols = [c for c in REQUIRED_DAILY_COLUMNS if c not in daily_df.columns]
    if missing_cols:
        raise ValueError(f"daily_df missing required columns: {missing_cols}")

    anchors = pd.to_datetime(anchor_dates).dt.normalize()
    if anchors.empty:
        return pd.DataFrame(columns=WEATHER_FEATURE_COLUMNS, index=anchor_dates.index, dtype=float)

    if daily_df.empty:
        raise ValueError("daily_df must contain at least one row")

    work = daily_df[list(REQUIRED_DAILY_COLUMNS)].copy()
    work["date"] = pd.to_datetime(work["date"]).dt.normalize()
    for col in ("tave", "tmin", "tmax", "pr", "rh"):
        work[col] = pd.to_numeric(work[col], errors="coerce")

    work = work.sort_values("date").drop_duplicates(subset=["date"], keep="last")

    start_date = min(work["date"].min(), anchors.min())
    end_date = max(work["date"].max(), anchors.max())
    full_index = pd.date_range(start=start_date, end=end_date, freq="D")

    daily = work.set_index("date").reindex(full_index)

    # Pre-shift by 1 day so index `t` only sees `[t - W, t - 1]` (strictly < anchor_date)
    pr_prev = daily["pr"].shift(1)
    tave_prev = daily["tave"].shift(1)
    tmin_prev = daily["tmin"].shift(1)
    tmax_prev = daily["tmax"].shift(1)
    rh_prev = daily["rh"].shift(1)

    is_rainy = pr_prev.gt(1.0).astype(float).where(pr_prev.notna())
    is_warm = tave_prev.between(25.0, 32.0, inclusive="both").astype(float).where(tave_prev.notna())
    is_humid_warm = (rh_prev.ge(75.0) & tave_prev.ge(25.0)).astype(float).where(
        rh_prev.notna() & tave_prev.notna()
    )

    pr_sum_14d = pr_prev.rolling(14, min_periods=1).sum()
    pr_sum_30d = pr_prev.rolling(30, min_periods=1).sum()
    pr_sum_60d = pr_prev.rolling(60, min_periods=1).sum()

    rolled = pd.DataFrame(
        {
            "pr_sum_14d": pr_sum_14d,
            "pr_sum_30d": pr_sum_30d,
            "pr_sum_60d": pr_sum_60d,
            "pr_max_14d": pr_prev.rolling(14, min_periods=1).max(),
            "pr_max_30d": pr_prev.rolling(30, min_periods=1).max(),
            "rainy_days_14d": is_rainy.rolling(14, min_periods=1).sum(),
            "rainy_days_30d": is_rainy.rolling(30, min_periods=1).sum(),
            "rainy_days_60d": is_rainy.rolling(60, min_periods=1).sum(),
            "pr_lag_31_60d": pr_sum_60d - pr_sum_30d,
            "tave_mean_14d": tave_prev.rolling(14, min_periods=1).mean(),
            "tave_mean_30d": tave_prev.rolling(30, min_periods=1).mean(),
            "tave_mean_60d": tave_prev.rolling(60, min_periods=1).mean(),
            "tmin_mean_30d": tmin_prev.rolling(30, min_periods=1).mean(),
            "tmax_mean_30d": tmax_prev.rolling(30, min_periods=1).mean(),
            "warm_days_30d": is_warm.rolling(30, min_periods=1).sum(),
            "rh_mean_14d": rh_prev.rolling(14, min_periods=1).mean(),
            "rh_mean_30d": rh_prev.rolling(30, min_periods=1).mean(),
            "rh_mean_60d": rh_prev.rolling(60, min_periods=1).mean(),
            "humid_warm_days_30d": is_humid_warm.rolling(30, min_periods=1).sum(),
        },
        index=full_index,
    )

    out = rolled.reindex(anchors.to_numpy()).reset_index(drop=True)
    out.index = anchor_dates.index

    months = anchors.dt.month
    out["month"] = months.astype(int)
    out["month_sin"] = np.sin(2.0 * np.pi * out["month"] / 12.0)
    out["month_cos"] = np.cos(2.0 * np.pi * out["month"] / 12.0)
    out["is_habagat"] = out["month"].isin([6, 7, 8, 9, 10]).astype(int)
    out["is_amihan"] = out["month"].isin([11, 12, 1, 2]).astype(int)

    return out[WEATHER_FEATURE_COLUMNS]
