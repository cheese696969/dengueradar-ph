"""Chronological model training, seasonal benchmarking, and artifact export.

Trains four white-box classical ML models per spatial tier (`adm3` cities and
`adm4` barangays) using strictly trailing weather, seasonality, and static
spatial features (`FEATURE_COLUMNS`) with a strict chronological split
(`< 2020-01-01` train, `2020-2022` holdout).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.explainer import explain_decision_tree, explain_linear_drivers
from app.features import FEATURE_COLUMNS

DATA_DIR = REPO_ROOT / "data_local"
ARTIFACTS_DIR = REPO_ROOT / "artifacts"
SPLIT_DATE = pd.Timestamp("2020-01-01")

FORBIDDEN_FEATURE_COLS = {
    "adm1_en",
    "adm1_pcode",
    "adm2_en",
    "adm2_pcode",
    "adm3_en",
    "adm3_pcode",
    "adm4_en",
    "adm4_pcode",
    "month_start",
    "date",
    "year",
    "cases",
    "population",
    "incidence_per_10k",
    "log_cases",
    "baseline_mean",
    "baseline_std",
    "baseline_q75",
    "surge_ratio",
    "is_outbreak",
}


def evaluate_classifier(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: np.ndarray,
) -> dict[str, float]:
    return {
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
    }


def evaluate_regressor(
    y_log_true: np.ndarray,
    y_log_pred: np.ndarray,
    y_cases_true: np.ndarray,
    baseline_mean: np.ndarray,
) -> dict[str, float]:
    cases_pred = np.maximum(0.0, np.expm1(y_log_pred))
    surge_pred = (cases_pred + 1.0) / (baseline_mean + 1.0)
    surge_true = (y_cases_true + 1.0) / (baseline_mean + 1.0)
    return {
        "rmse_log": round(float(root_mean_squared_error(y_log_true, y_log_pred)), 4),
        "mae_log": round(float(mean_absolute_error(y_log_true, y_log_pred)), 4),
        "r2_log": round(float(r2_score(y_log_true, y_log_pred)), 4),
        "mae_cases": round(float(mean_absolute_error(y_cases_true, cases_pred)), 4),
        "mae_surge_ratio": round(float(mean_absolute_error(surge_true, surge_pred)), 4),
    }


def evaluate_naive_seasonal_baseline(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    pcode_col: str,
    min_cases_for_outbreak: int,
) -> tuple[dict[str, float], dict[str, float]]:
    """Evaluate historical (location, calendar month) baseline on the holdout set."""
    loc_month = (
        train_df.groupby([pcode_col, "month"], as_index=False)
        .agg(
            seasonal_cases_mean=("cases", "mean"),
            seasonal_outbreak_rate=("is_outbreak", "mean"),
            loc_q75=("baseline_q75", "first"),
        )
    )
    month_fallback = (
        train_df.groupby("month", as_index=False)
        .agg(
            fb_cases_mean=("cases", "mean"),
            fb_outbreak_rate=("is_outbreak", "mean"),
            fb_q75=("baseline_q75", "mean"),
        )
    )

    merged = test_df[[pcode_col, "month", "cases", "log_cases", "is_outbreak", "baseline_mean"]].merge(
        loc_month,
        on=[pcode_col, "month"],
        how="left",
    ).merge(
        month_fallback,
        on="month",
        how="left",
    )

    pred_cases = merged["seasonal_cases_mean"].fillna(merged["fb_cases_mean"]).to_numpy(dtype=float)
    pred_prob = merged["seasonal_outbreak_rate"].fillna(merged["fb_outbreak_rate"]).to_numpy(dtype=float)
    q75_thresh = merged["loc_q75"].fillna(merged["fb_q75"]).to_numpy(dtype=float)

    pred_outbreak = ((pred_cases > q75_thresh) & (pred_cases >= min_cases_for_outbreak)).astype(int)
    pred_log_cases = np.log1p(np.maximum(0.0, pred_cases))

    clf_metrics = evaluate_classifier(
        merged["is_outbreak"].to_numpy(dtype=int),
        pred_outbreak,
        pred_prob,
    )
    reg_metrics = evaluate_regressor(
        merged["log_cases"].to_numpy(dtype=float),
        pred_log_cases,
        merged["cases"].to_numpy(dtype=float),
        merged["baseline_mean"].to_numpy(dtype=float),
    )
    return clf_metrics, reg_metrics


def train_tier(
    tier_name: str,
    csv_path: Path,
    pcode_col: str,
    min_cases_for_outbreak: int,
    joblib_path: Path,
) -> dict[str, Any]:
    """Load, split, train, benchmark, and export models for one spatial tier."""
    overlap = set(FEATURE_COLUMNS) & FORBIDDEN_FEATURE_COLS
    if overlap:
        raise RuntimeError(f"Leakage detected in FEATURE_COLUMNS: {overlap}")

    df = pd.read_csv(csv_path)
    date_col = "month_start" if "month_start" in df.columns else "date"
    df[date_col] = pd.to_datetime(df[date_col])
    df = df.sort_values([date_col, pcode_col]).reset_index(drop=True)

    train_df = df[df[date_col] < SPLIT_DATE].copy()
    test_df = df[df[date_col] >= SPLIT_DATE].copy()

    print("=" * 80)
    print(f"TIER: {tier_name} ({csv_path.name})")
    print(
        f"  Train (< 2020-01-01): {len(train_df):,} rows | "
        f"outbreak rate: {train_df['is_outbreak'].mean():.4%} ({int(train_df['is_outbreak'].sum()):,})"
    )
    print(
        f"  Test  (>= 2020-01-01): {len(test_df):,} rows | "
        f"outbreak rate: {test_df['is_outbreak'].mean():.4%} ({int(test_df['is_outbreak'].sum()):,})"
    )

    X_train = train_df[FEATURE_COLUMNS]
    y_train_cls = train_df["is_outbreak"].to_numpy(dtype=int)
    y_train_reg = train_df["log_cases"].to_numpy(dtype=float)

    X_test = test_df[FEATURE_COLUMNS]
    y_test_cls = test_df["is_outbreak"].to_numpy(dtype=int)
    y_test_reg = test_df["log_cases"].to_numpy(dtype=float)
    y_test_cases = test_df["cases"].to_numpy(dtype=float)
    test_baseline_mean = test_df["baseline_mean"].to_numpy(dtype=float)

    tscv = TimeSeriesSplit(n_splits=4)

    # 1. Naive seasonal baseline
    naive_clf_metrics, naive_reg_metrics = evaluate_naive_seasonal_baseline(
        train_df,
        test_df,
        pcode_col=pcode_col,
        min_cases_for_outbreak=min_cases_for_outbreak,
    )

    # 2. DecisionTreeClassifier
    dt_clf_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("clf", DecisionTreeClassifier(class_weight="balanced", random_state=42)),
        ]
    )
    dt_clf_grid = GridSearchCV(
        dt_clf_pipe,
        param_grid={
            "clf__max_depth": [3, 4, 5, 6],
            "clf__min_samples_leaf": [10, 20, 40],
            "clf__ccp_alpha": [0.0, 0.002, 0.005],
        },
        scoring="average_precision",
        cv=tscv,
        n_jobs=-1,
    )
    dt_clf_grid.fit(X_train, y_train_cls)
    dt_clf_best = dt_clf_grid.best_estimator_
    dt_clf_metrics = evaluate_classifier(
        y_test_cls,
        dt_clf_best.predict(X_test),
        dt_clf_best.predict_proba(X_test)[:, 1],
    )

    # 3. LogisticRegression
    lr_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42)),
        ]
    )
    lr_grid = GridSearchCV(
        lr_pipe,
        param_grid={"clf__C": [0.01, 0.1, 1.0, 10.0]},
        scoring="average_precision",
        cv=tscv,
        n_jobs=-1,
    )
    lr_grid.fit(X_train, y_train_cls)
    lr_best = lr_grid.best_estimator_
    lr_metrics = evaluate_classifier(
        y_test_cls,
        lr_best.predict(X_test),
        lr_best.predict_proba(X_test)[:, 1],
    )

    # 4. Ridge Regressor
    ridge_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("reg", Ridge(random_state=42)),
        ]
    )
    ridge_grid = GridSearchCV(
        ridge_pipe,
        param_grid={"reg__alpha": [0.1, 1.0, 10.0, 50.0, 100.0]},
        scoring="neg_root_mean_squared_error",
        cv=tscv,
        n_jobs=-1,
    )
    ridge_grid.fit(X_train, y_train_reg)
    ridge_best = ridge_grid.best_estimator_
    ridge_metrics = evaluate_regressor(
        y_test_reg,
        ridge_best.predict(X_test),
        y_test_cases,
        test_baseline_mean,
    )

    # 5. DecisionTreeRegressor
    dt_reg_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("reg", DecisionTreeRegressor(random_state=42)),
        ]
    )
    dt_reg_grid = GridSearchCV(
        dt_reg_pipe,
        param_grid={
            "reg__max_depth": [3, 4, 5, 6],
            "reg__min_samples_leaf": [10, 20, 40],
            "reg__ccp_alpha": [0.0, 0.002, 0.005],
        },
        scoring="neg_root_mean_squared_error",
        cv=tscv,
        n_jobs=-1,
    )
    dt_reg_grid.fit(X_train, y_train_reg)
    dt_reg_best = dt_reg_grid.best_estimator_
    dt_reg_metrics = evaluate_regressor(
        y_test_reg,
        dt_reg_best.predict(X_test),
        y_test_cases,
        test_baseline_mean,
    )

    # Save compressed joblib bundle
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {
        "tier": tier_name,
        "pcode_col": pcode_col,
        "feature_columns": FEATURE_COLUMNS,
        "decision_tree_classifier": dt_clf_best,
        "logistic_regression": lr_best,
        "ridge_regressor": ridge_best,
        "decision_tree_regressor": dt_reg_best,
    }
    joblib.dump(bundle, joblib_path, compress=3)

    # Per-location training baselines
    loc_baselines_df = (
        df.groupby(pcode_col)[["baseline_mean", "baseline_std", "baseline_q75"]]
        .first()
        .reset_index()
    )
    location_baselines = {
        row[pcode_col]: {
            "baseline_mean": round(float(row["baseline_mean"]), 4),
            "baseline_std": round(float(row["baseline_std"]), 4),
            "baseline_q75": round(float(row["baseline_q75"]), 4),
        }
        for _, row in loc_baselines_df.iterrows()
    }

    # Sample white-box explanation on the highest-probability holdout row
    lr_probs = lr_best.predict_proba(X_test)[:, 1]
    sample_pos = int(np.argmax(lr_probs))
    sample_row_X = X_test.iloc[[sample_pos]]
    sample_meta = test_df.iloc[sample_pos]

    sample_explanation = {
        "location_pcode": str(sample_meta[pcode_col]),
        "month_start": sample_meta[date_col].strftime("%Y-%m-%d"),
        "actual_cases": float(sample_meta["cases"]),
        "actual_is_outbreak": int(sample_meta["is_outbreak"]),
        "lr_predicted_prob": round(float(lr_probs[sample_pos]), 4),
        "decision_tree_rules": explain_decision_tree(dt_clf_best, sample_row_X, FEATURE_COLUMNS),
        "linear_top_drivers": explain_linear_drivers(lr_best, sample_row_X, FEATURE_COLUMNS, top_k=5),
    }

    return {
        "tier": tier_name,
        "split_summary": {
            "train_rows": int(len(train_df)),
            "test_rows": int(len(test_df)),
            "train_outbreak_rate": round(float(train_df["is_outbreak"].mean()), 4),
            "test_outbreak_rate": round(float(test_df["is_outbreak"].mean()), 4),
            "train_date_min": train_df[date_col].min().strftime("%Y-%m-%d"),
            "train_date_max": train_df[date_col].max().strftime("%Y-%m-%d"),
            "test_date_min": test_df[date_col].min().strftime("%Y-%m-%d"),
            "test_date_max": test_df[date_col].max().strftime("%Y-%m-%d"),
        },
        "best_params": {
            "decision_tree_classifier": {
                "params": dt_clf_grid.best_params_,
                "cv_pr_auc": round(float(dt_clf_grid.best_score_), 4),
            },
            "logistic_regression": {
                "params": lr_grid.best_params_,
                "cv_pr_auc": round(float(lr_grid.best_score_), 4),
            },
            "ridge_regressor": {
                "params": ridge_grid.best_params_,
                "cv_rmse_log": round(float(-ridge_grid.best_score_), 4),
            },
            "decision_tree_regressor": {
                "params": dt_reg_grid.best_params_,
                "cv_rmse_log": round(float(-dt_reg_grid.best_score_), 4),
            },
        },
        "classifier_benchmarks": {
            "naive_seasonal": naive_clf_metrics,
            "decision_tree": dt_clf_metrics,
            "logistic_regression": lr_metrics,
        },
        "regressor_benchmarks": {
            "naive_seasonal": naive_reg_metrics,
            "ridge": ridge_metrics,
            "decision_tree_regressor": dt_reg_metrics,
        },
        "location_baselines": location_baselines,
        "sample_explanation": sample_explanation,
    }


def print_benchmark_tables(tier_result: dict[str, Any]) -> None:
    tier = tier_result["tier"]
    clf_df = pd.DataFrame(tier_result["classifier_benchmarks"]).T
    reg_df = pd.DataFrame(tier_result["regressor_benchmarks"]).T
    print(f"\n--- {tier.upper()} Classification Holdout Benchmarks (2020-2022) ---")
    print(clf_df.to_string())
    print(f"\n--- {tier.upper()} Regression Holdout Benchmarks (2020-2022) ---")
    print(reg_df.to_string())


def main() -> None:
    adm3_res = train_tier(
        tier_name="adm3",
        csv_path=DATA_DIR / "features_adm3.csv",
        pcode_col="adm3_pcode",
        min_cases_for_outbreak=5,
        joblib_path=ARTIFACTS_DIR / "models_adm3.joblib",
    )
    adm4_res = train_tier(
        tier_name="adm4",
        csv_path=DATA_DIR / "features_adm4.csv",
        pcode_col="adm4_pcode",
        min_cases_for_outbreak=2,
        joblib_path=ARTIFACTS_DIR / "models_adm4.joblib",
    )

    diagnostics = {
        "feature_columns": FEATURE_COLUMNS,
        "split_cutoff": SPLIT_DATE.strftime("%Y-%m-%d"),
        "tiers": {
            "adm3": adm3_res,
            "adm4": adm4_res,
        },
    }
    diag_path = ARTIFACTS_DIR / "model_diagnostics.json"
    with open(diag_path, "w", encoding="utf-8") as f:
        json.dump(diagnostics, f, indent=2)

    print_benchmark_tables(adm3_res)
    print_benchmark_tables(adm4_res)

    print("\n" + "=" * 80)
    print("Saved artifacts:")
    for p in (
        ARTIFACTS_DIR / "models_adm3.joblib",
        ARTIFACTS_DIR / "models_adm4.joblib",
        diag_path,
    ):
        size_kb = p.stat().st_size / 1024.0
        print(f"  {p} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
