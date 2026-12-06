"""Offline dataset merger and feature builder for DengueRadar PH.

Reads raw datasets from `data_local/` and spatial lookup metadata from
`artifacts/locations.json`, then produces two clean monthly (`MS`) modeling
tables:
  - `data_local/features_adm3.csv` (Tier 1: cities/municipalities)
  - `data_local/features_adm4.csv` (Tier 2: barangays)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.features import FEATURE_COLUMNS, WEATHER_FEATURE_COLUMNS, compute_weather_features

DATA_DIR = REPO_ROOT / "data_local"
LOCATIONS_JSON = REPO_ROOT / "artifacts" / "locations.json"
TRAIN_CUTOFF = pd.Timestamp("2020-01-01")


def load_locations_metadata(locations_path: Path) -> pd.DataFrame:
    """Load barangay spatial attributes from `artifacts/locations.json`."""
    with open(locations_path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    records = []
    for adm4_pcode, info in payload["barangays"].items():
        records.append(
            {
                "adm1_en": info["adm1_en"],
                "adm1_pcode": info["adm1_pcode"],
                "adm2_en": info["adm2_en"],
                "adm2_pcode": info["adm2_pcode"],
                "adm3_en": info["adm3_en"],
                "adm3_pcode": info["adm3_pcode"],
                "adm4_en": info["adm4_en"],
                "adm4_pcode": adm4_pcode,
                "brgy_total_area": float(info["brgy_total_area"]),
                "brgy_distance_to_coast": float(info["brgy_distance_to_coast"]),
                "brgy_is_coastal": int(bool(info["brgy_is_coastal"])),
                "google_bldgs_density": float(info["google_bldgs_density"]),
                "google_bldgs_pct_built_up_area": float(info["google_bldgs_pct_built_up_area"]),
            }
        )
    return pd.DataFrame(records)


def build_population_tables(
    worldpop_path: Path,
    adm4_static: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build annual (2000-2022) population & density tables at adm4 and adm3 levels."""
    wp = pd.read_csv(
        worldpop_path,
        usecols=["adm4_pcode", "date", "pop_count_total"],
    )
    wp["year"] = pd.to_datetime(wp["date"]).dt.year
    wp = wp[["adm4_pcode", "year", "pop_count_total"]].copy()

    # Forward-fill 2020 population to 2021 and 2022
    wp_2020 = wp[wp["year"] == 2020].copy()
    ffill_frames = [wp]
    for yr in (2021, 2022):
        tmp = wp_2020.copy()
        tmp["year"] = yr
        ffill_frames.append(tmp)
    pop_adm4 = pd.concat(ffill_frames, ignore_index=True)

    pop_adm4 = pop_adm4.merge(
        adm4_static[["adm4_pcode", "adm3_pcode", "brgy_total_area"]],
        on="adm4_pcode",
        how="left",
        validate="many_to_one",
    )

    # Impute PH083747043 (Barangay 21-A, Tacloban City) using Tacloban's median
    # barangay population density for each year * brgy_total_area.
    pop_adm4["pop_density"] = pop_adm4["pop_count_total"] / pop_adm4["brgy_total_area"]
    tacloban_mask = (pop_adm4["adm3_pcode"] == "PH083747000") & pop_adm4["pop_density"].notna()
    tacloban_median_density = (
        pop_adm4.loc[tacloban_mask].groupby("year")["pop_density"].median()
    )

    missing_mask = pop_adm4["pop_count_total"].isna()
    if missing_mask.any():
        missing_pcodes = sorted(pop_adm4.loc[missing_mask, "adm4_pcode"].unique().tolist())
        print(f"Imputing missing pop_count_total for {missing_pcodes} using city median density.")
        for idx in pop_adm4.index[missing_mask]:
            yr = pop_adm4.at[idx, "year"]
            adm3 = pop_adm4.at[idx, "adm3_pcode"]
            area = pop_adm4.at[idx, "brgy_total_area"]
            if adm3 == "PH083747000" and yr in tacloban_median_density.index:
                med_dens = float(tacloban_median_density.loc[yr])
            else:
                city_dens = pop_adm4.loc[
                    (pop_adm4["adm3_pcode"] == adm3)
                    & (pop_adm4["year"] == yr)
                    & pop_adm4["pop_density"].notna(),
                    "pop_density",
                ]
                med_dens = float(city_dens.median())
            pop_adm4.at[idx, "pop_density"] = med_dens
            pop_adm4.at[idx, "pop_count_total"] = med_dens * area

    pop_adm3 = (
        pop_adm4.groupby(["adm3_pcode", "year"], as_index=False)[
            ["pop_count_total", "brgy_total_area"]
        ]
        .sum()
    )
    pop_adm3["pop_density"] = pop_adm3["pop_count_total"] / pop_adm3["brgy_total_area"]
    pop_adm3 = pop_adm3.rename(columns={"pop_count_total": "population"})
    pop_adm4 = pop_adm4.rename(columns={"pop_count_total": "population"})

    return (
        pop_adm4[["adm4_pcode", "year", "population", "pop_density"]],
        pop_adm3[["adm3_pcode", "year", "population", "pop_density"]],
    )


def build_adm3_targets(pidsr_path: Path) -> pd.DataFrame:
    """Aggregate weekly PIDSR-DOH dengue totals to complete monthly (2008-2022) city series."""
    df = pd.read_csv(
        pidsr_path,
        usecols=["freq", "date", "source_name", "adm3_pcode", "disease_common_name", "case_total"],
    )
    sub = df[
        (df["source_name"] == "PIDSR-DOH")
        & (df["disease_common_name"] == "DENGUE FEVER")
        & (df["freq"] == "W")
    ].copy()

    sub["month_start"] = pd.to_datetime(sub["date"]).dt.to_period("M").dt.to_timestamp()
    monthly = (
        sub.groupby(["adm3_pcode", "month_start"], as_index=False)["case_total"]
        .sum()
        .rename(columns={"case_total": "cases"})
    )

    all_cities = sorted(monthly["adm3_pcode"].unique())
    all_months = pd.date_range("2008-01-01", "2022-12-01", freq="MS")
    full_idx = pd.MultiIndex.from_product(
        [all_cities, all_months],
        names=["adm3_pcode", "month_start"],
    )
    monthly = (
        monthly.set_index(["adm3_pcode", "month_start"])
        .reindex(full_idx, fill_value=0)
        .reset_index()
    )
    monthly["cases"] = monthly["cases"].astype(float)
    monthly["year"] = monthly["month_start"].dt.year
    return monthly


def build_adm4_targets(
    lgu_disagg_path: Path,
    valid_adm4_pcodes: set[str],
) -> pd.DataFrame:
    """Aggregate disaggregated PIDSR-LGU dengue rows to zero-filled weekly then monthly barangay totals."""
    df = pd.read_csv(
        lgu_disagg_path,
        usecols=[
            "freq",
            "date",
            "source_name",
            "adm3_pcode",
            "adm4_pcode",
            "disease_common_name",
            "case_total",
        ],
    )
    sub = df[
        (df["source_name"] == "PIDSR-LGU")
        & (df["disease_common_name"] == "DENGUE FEVER")
        & (df["freq"] == "W")
        & (df["adm4_pcode"].notna())
    ].copy()

    unmapped = ~sub["adm4_pcode"].isin(valid_adm4_pcodes)
    if unmapped.any():
        dropped_codes = sorted(sub.loc[unmapped, "adm4_pcode"].unique().tolist())
        print(
            f"Dropping {int(unmapped.sum())} unmapped Tier 2 rows with unknown adm4_pcode(s): "
            f"{dropped_codes}"
        )
        sub = sub.loc[~unmapped].copy()

    # Step 1: sum across sex & age_group per (adm3_pcode, adm4_pcode, date)
    daily_cases = (
        sub.groupby(["adm3_pcode", "adm4_pcode", "date"], as_index=False)["case_total"]
        .sum()
    )
    daily_cases["date"] = pd.to_datetime(daily_cases["date"])
    daily_cases["year"] = daily_cases["date"].dt.year
    # Snap each report date to Monday week-start (`W-MON`), clamping to Jan 1 of its
    # calendar year so early-January dates stay in their true calendar month & year.
    week_mon = daily_cases["date"].dt.to_period("W-SUN").dt.start_time
    year_start = pd.to_datetime(daily_cases["year"].astype(str) + "-01-01")
    daily_cases["week_start"] = week_mon.where(week_mon >= year_start, year_start)

    weekly = (
        daily_cases.groupby(
            ["adm3_pcode", "adm4_pcode", "year", "week_start"],
            as_index=False,
        )["case_total"]
        .sum()
    )

    # Step 2: reindex missing weeks within each active (adm4_pcode, year) to 0
    year_weeks_cache: dict[int, pd.DatetimeIndex] = {}
    expanded_parts = []
    for (adm3, adm4, yr), grp in weekly.groupby(["adm3_pcode", "adm4_pcode", "year"], sort=False):
        if yr not in year_weeks_cache:
            year_weeks_cache[yr] = pd.date_range(f"{yr}-01-01", f"{yr}-12-31", freq="W-MON")
        weeks_idx = year_weeks_cache[yr].union(pd.DatetimeIndex(grp["week_start"])).sort_values()
        s = grp.set_index("week_start")["case_total"].reindex(weeks_idx, fill_value=0)
        expanded_parts.append(
            pd.DataFrame(
                {
                    "adm3_pcode": adm3,
                    "adm4_pcode": adm4,
                    "week_start": weeks_idx,
                    "cases": s.to_numpy(dtype=float),
                }
            )
        )

    weekly_full = pd.concat(expanded_parts, ignore_index=True)
    weekly_full["month_start"] = (
        weekly_full["week_start"].dt.to_period("M").dt.to_timestamp()
    )

    monthly = (
        weekly_full.groupby(["adm3_pcode", "adm4_pcode", "month_start"], as_index=False)["cases"]
        .sum()
    )
    assert np.isclose(monthly["cases"].sum(), daily_cases["case_total"].sum()), (
        f"Tier 2 case total mismatch: {monthly['cases'].sum()} vs {daily_cases['case_total'].sum()}"
    )
    monthly["year"] = monthly["month_start"].dt.year
    return monthly


def load_and_prepare_climate(
    climate_path: Path,
    adm4_to_adm3: pd.Series,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load daily climate variables and build city-level daily means."""
    clim = pd.read_csv(
        climate_path,
        usecols=["adm4_pcode", "date", "tave", "tmin", "tmax", "pr", "rh"],
        dtype={
            "adm4_pcode": "string",
            "date": "string",
            "tave": "float32",
            "tmin": "float32",
            "tmax": "float32",
            "pr": "float32",
            "rh": "float32",
        },
    )
    clim["adm3_pcode"] = clim["adm4_pcode"].map(adm4_to_adm3)

    # City-level daily mean weather across barangays
    clim_adm3 = (
        clim.groupby(["adm3_pcode", "date"], as_index=False)[
            ["tave", "tmin", "tmax", "pr", "rh"]
        ]
        .mean()
    )

    # Impute any missing barangay daily precipitation (e.g. PH097332095) with same-day city mean
    if clim["pr"].isna().any():
        city_pr = clim_adm3[["adm3_pcode", "date", "pr"]].rename(columns={"pr": "city_pr"})
        clim = clim.merge(city_pr, on=["adm3_pcode", "date"], how="left")
        clim["pr"] = clim["pr"].fillna(clim["city_pr"])
        clim = clim.drop(columns=["city_pr"])

    return clim, clim_adm3


def attach_weather_features(
    target_df: pd.DataFrame,
    climate_df: pd.DataFrame,
    key_col: str,
) -> pd.DataFrame:
    """Compute trailing weather features per location key using `app.features.compute_weather_features`."""
    clim_groups = {k: grp for k, grp in climate_df.groupby(key_col, sort=False)}
    feature_blocks = []

    for key_val, grp in target_df.groupby(key_col, sort=False):
        daily_loc = clim_groups.get(key_val)
        if daily_loc is None:
            raise KeyError(f"Missing climate history for {key_col}={key_val}")
        feats = compute_weather_features(daily_loc, grp["month_start"])
        feature_blocks.append(feats)

    all_feats = pd.concat(feature_blocks, axis=0).reindex(target_df.index)
    return pd.concat([target_df, all_feats], axis=1)


def build_adm3_spatial(
    adm4_static: pd.DataFrame,
    pop_adm4: pd.DataFrame,
) -> pd.DataFrame:
    """Compute population/area-weighted city-level static spatial features."""
    pop_2020 = pop_adm4[pop_adm4["year"] == 2020][["adm4_pcode", "population"]]
    df = adm4_static.merge(pop_2020, on="adm4_pcode", how="left", validate="one_to_one")

    rows = []
    for adm3, grp in df.groupby("adm3_pcode", sort=True):
        areas = grp["brgy_total_area"].to_numpy(dtype=float)
        pops = grp["population"].to_numpy(dtype=float)
        total_area = float(areas.sum())
        total_pop = float(pops.sum())

        rows.append(
            {
                "adm1_en": grp["adm1_en"].iloc[0],
                "adm1_pcode": grp["adm1_pcode"].iloc[0],
                "adm2_en": grp["adm2_en"].iloc[0],
                "adm2_pcode": grp["adm2_pcode"].iloc[0],
                "adm3_en": grp["adm3_en"].iloc[0],
                "adm3_pcode": adm3,
                "brgy_total_area": total_area,
                "brgy_distance_to_coast": float(
                    np.average(grp["brgy_distance_to_coast"], weights=pops)
                ),
                "brgy_is_coastal": float(
                    np.average(grp["brgy_is_coastal"], weights=pops)
                ),
                "google_bldgs_density": float(
                    np.average(grp["google_bldgs_density"], weights=areas)
                ),
                "google_bldgs_pct_built_up_area": float(
                    np.average(grp["google_bldgs_pct_built_up_area"], weights=areas)
                ),
            }
        )
    return pd.DataFrame(rows)


def add_targets_and_baselines(
    df: pd.DataFrame,
    group_col: str,
    min_cases_for_outbreak: int,
    fallback_group_col: str | None = None,
) -> pd.DataFrame:
    """Compute incidence, log_cases, strictly pre-2020 baselines, surge_ratio, and is_outbreak."""
    out = df.copy()
    out["incidence_per_10k"] = (out["cases"] / out["population"]) * 10000.0
    out["log_cases"] = np.log1p(out["cases"])

    pre_cutoff = out[out["month_start"] < TRAIN_CUTOFF]

    stats = (
        pre_cutoff.groupby(group_col)["cases"]
        .agg(
            baseline_mean="mean",
            baseline_std="std",
            baseline_q75=lambda s: float(np.quantile(s, 0.75)),
        )
        .reset_index()
    )
    stats["baseline_std"] = stats["baseline_std"].fillna(0.0)
    out = out.merge(stats, on=group_col, how="left")

    # Fallback strictly using pre-2020 rows for locations with no history before 2020
    # (e.g., Tacloban barangays only observed in 2022)
    if out["baseline_mean"].isna().any():
        if fallback_group_col is not None and fallback_group_col in out.columns:
            city_stats = (
                pre_cutoff.groupby(fallback_group_col)["cases"]
                .agg(
                    _fb_mean="mean",
                    _fb_std="std",
                    _fb_q75=lambda s: float(np.quantile(s, 0.75)),
                )
                .reset_index()
            )
            city_stats["_fb_std"] = city_stats["_fb_std"].fillna(0.0)
            out = out.merge(city_stats, on=fallback_group_col, how="left")
            for bcol, fbcol in (
                ("baseline_mean", "_fb_mean"),
                ("baseline_std", "_fb_std"),
                ("baseline_q75", "_fb_q75"),
            ):
                out[bcol] = out[bcol].fillna(out[fbcol])
            out = out.drop(columns=["_fb_mean", "_fb_std", "_fb_q75"])

        if out["baseline_mean"].isna().any():
            global_mean = float(pre_cutoff["cases"].mean())
            global_std = float(pre_cutoff["cases"].std())
            global_q75 = float(np.quantile(pre_cutoff["cases"], 0.75))
            n_fb = int(out["baseline_mean"].isna().sum())
            print(
                f"Applied global pre-2020 baseline fallback to {n_fb} rows in {group_col} "
                f"(mean={global_mean:.3f}, std={global_std:.3f}, q75={global_q75:.3f})."
            )
            out["baseline_mean"] = out["baseline_mean"].fillna(global_mean)
            out["baseline_std"] = out["baseline_std"].fillna(global_std)
            out["baseline_q75"] = out["baseline_q75"].fillna(global_q75)

    out["surge_ratio"] = (out["cases"] + 1.0) / (out["baseline_mean"] + 1.0)
    out["is_outbreak"] = (
        (out["cases"] > (out["baseline_mean"] + 1.0 * out["baseline_std"]))
        & (out["cases"] >= min_cases_for_outbreak)
    ).astype(int)
    return out


def print_verification_summary(name: str, df: pd.DataFrame) -> None:
    """Print shape, date range, outbreak rate, and null counts for a dataset."""
    null_counts = df.isna().sum()
    non_zero_nulls = null_counts[null_counts > 0].to_dict()
    total_nulls = int(null_counts.sum())
    print("=" * 72)
    print(f"{name}")
    print(f"  Shape: {df.shape}")
    print(f"  Date range: {df['month_start'].min().strftime('%Y-%m-%d')} .. {df['month_start'].max().strftime('%Y-%m-%d')}")
    print(f"  Outbreak positive class rate: {df['is_outbreak'].mean():.4%} ({int(df['is_outbreak'].sum()):,} / {len(df):,})")
    print(f"  Total null values: {total_nulls}")
    if non_zero_nulls:
        print(f"  Columns with nulls: {non_zero_nulls}")


def main() -> None:
    print("Loading spatial metadata and population tables...")
    adm4_static = load_locations_metadata(LOCATIONS_JSON)
    pop_adm4, pop_adm3 = build_population_tables(
        DATA_DIR / "worldpop_population.csv",
        adm4_static,
    )
    adm3_static = build_adm3_spatial(adm4_static, pop_adm4)

    print("Aggregating Tier 1 (adm3) and Tier 2 (adm4) dengue targets...")
    adm3_targets = build_adm3_targets(DATA_DIR / "disease_pidsr_totals.csv")
    adm4_targets = build_adm4_targets(
        DATA_DIR / "disease_lgu_disaggregated_totals.csv",
        valid_adm4_pcodes=set(adm4_static["adm4_pcode"]),
    )

    print("Loading climate_atmosphere.csv and computing daily city averages...")
    adm4_to_adm3 = adm4_static.set_index("adm4_pcode")["adm3_pcode"]
    clim_adm4, clim_adm3 = load_and_prepare_climate(
        DATA_DIR / "climate_atmosphere.csv",
        adm4_to_adm3,
    )

    # --- Build Tier 1: features_adm3.csv ---
    print("Building Tier 1 (adm3) weather & spatial features...")
    adm3_df = attach_weather_features(adm3_targets, clim_adm3, key_col="adm3_pcode")
    adm3_df = adm3_df.merge(
        pop_adm3,
        on=["adm3_pcode", "year"],
        how="left",
        validate="many_to_one",
    )
    adm3_df = adm3_df.merge(
        adm3_static,
        on="adm3_pcode",
        how="left",
        validate="many_to_one",
    )
    adm3_df = add_targets_and_baselines(
        adm3_df,
        group_col="adm3_pcode",
        min_cases_for_outbreak=5,
    )

    adm3_id_cols = [
        "adm1_en",
        "adm1_pcode",
        "adm2_en",
        "adm2_pcode",
        "adm3_en",
        "adm3_pcode",
        "month_start",
        "year",
    ]
    target_cols = [
        "cases",
        "population",
        "incidence_per_10k",
        "log_cases",
        "baseline_mean",
        "baseline_std",
        "baseline_q75",
        "surge_ratio",
        "is_outbreak",
    ]
    adm3_df = adm3_df.sort_values(["adm3_pcode", "month_start"]).reset_index(drop=True)
    adm3_df = adm3_df[adm3_id_cols + FEATURE_COLUMNS + target_cols]

    # --- Build Tier 2: features_adm4.csv ---
    print("Building Tier 2 (adm4) weather & spatial features...")
    # Restrict climate dataframe to Tier 2 barangays before grouping for speed
    tier2_pcodes = set(adm4_targets["adm4_pcode"].unique())
    clim_adm4_sub = clim_adm4[clim_adm4["adm4_pcode"].isin(tier2_pcodes)]
    adm4_df = attach_weather_features(adm4_targets, clim_adm4_sub, key_col="adm4_pcode")
    adm4_df = adm4_df.merge(
        pop_adm4,
        on=["adm4_pcode", "year"],
        how="left",
        validate="many_to_one",
    )
    adm4_df = adm4_df.merge(
        adm4_static.drop(columns=["adm3_pcode"]),
        on="adm4_pcode",
        how="left",
        validate="many_to_one",
    )
    adm4_df = add_targets_and_baselines(
        adm4_df,
        group_col="adm4_pcode",
        min_cases_for_outbreak=2,
        fallback_group_col="adm3_pcode",
    )

    adm4_id_cols = [
        "adm1_en",
        "adm1_pcode",
        "adm2_en",
        "adm2_pcode",
        "adm3_en",
        "adm3_pcode",
        "adm4_en",
        "adm4_pcode",
        "month_start",
        "year",
    ]
    adm4_df = adm4_df.sort_values(["adm4_pcode", "month_start"]).reset_index(drop=True)
    adm4_df = adm4_df[adm4_id_cols + FEATURE_COLUMNS + target_cols]

    # Save outputs
    out_adm3 = DATA_DIR / "features_adm3.csv"
    out_adm4 = DATA_DIR / "features_adm4.csv"
    adm3_df.to_csv(out_adm3, index=False)
    adm4_df.to_csv(out_adm4, index=False)

    print_verification_summary(f"Tier 1 ({out_adm3.name})", adm3_df)
    print_verification_summary(f"Tier 2 ({out_adm4.name})", adm4_df)
    print("=" * 72)
    print(f"Saved: {out_adm3}")
    print(f"Saved: {out_adm4}")


if __name__ == "__main__":
    main()
