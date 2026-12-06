"""White-box decision path and linear risk-driver attribution for DengueRadar PH.

Provides shared explanation utilities for both offline model diagnostics
(`training/scripts/train_models.py`) and live FastAPI predictions (`app/`).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

FEATURE_METADATA: dict[str, tuple[str, str]] = {
    "pr_sum_14d": ("14-day rainfall", "mm"),
    "pr_sum_30d": ("30-day rainfall", "mm"),
    "pr_sum_60d": ("60-day rainfall", "mm"),
    "pr_max_14d": ("14-day peak daily rainfall", "mm"),
    "pr_max_30d": ("30-day peak daily rainfall", "mm"),
    "rainy_days_14d": ("14-day rainy days", "days"),
    "rainy_days_30d": ("30-day rainy days", "days"),
    "rainy_days_60d": ("60-day rainy days", "days"),
    "pr_lag_31_60d": ("31-60d lagged rainfall", "mm"),
    "tave_mean_14d": ("14-day mean temperature", "°C"),
    "tave_mean_30d": ("30-day mean temperature", "°C"),
    "tave_mean_60d": ("60-day mean temperature", "°C"),
    "tmin_mean_30d": ("30-day mean min temperature", "°C"),
    "tmax_mean_30d": ("30-day mean max temperature", "°C"),
    "warm_days_30d": ("30-day warm days (25-32°C)", "days"),
    "rh_mean_14d": ("14-day mean relative humidity", "%"),
    "rh_mean_30d": ("30-day mean relative humidity", "%"),
    "rh_mean_60d": ("60-day mean relative humidity", "%"),
    "humid_warm_days_30d": ("30-day humid-warm days", "days"),
    "month": ("calendar month", ""),
    "month_sin": ("seasonal cycle (sin)", ""),
    "month_cos": ("seasonal cycle (cos)", ""),
    "is_habagat": ("Habagat monsoon season", ""),
    "is_amihan": ("Amihan monsoon season", ""),
    "pop_density": ("population density", "people/km²"),
    "brgy_total_area": ("land area", "km²"),
    "brgy_distance_to_coast": ("distance to coast", "m"),
    "brgy_is_coastal": ("coastal indicator", ""),
    "google_bldgs_density": ("building density", "bldgs/m²"),
    "google_bldgs_pct_built_up_area": ("built-up area share", "%"),
}


def _to_single_row_df(feature_row: pd.DataFrame | pd.Series, feature_names: list[str]) -> pd.DataFrame:
    if isinstance(feature_row, pd.Series):
        df = feature_row.to_frame().T
    else:
        df = feature_row
    if len(df) != 1:
        raise ValueError(f"Expected a single-row DataFrame, got {len(df)} rows.")
    return df[feature_names].copy()


def _format_value(val: float, unit: str) -> str:
    if abs(val) >= 100 or float(val).is_integer():
        num_str = f"{val:.1f}" if not float(val).is_integer() else f"{val:.0f}"
    elif abs(val) < 0.01 and val != 0:
        num_str = f"{val:.5f}"
    else:
        num_str = f"{val:.2f}"
    return f"{num_str} {unit}".strip()


def explain_decision_tree(
    tree_pipeline: Pipeline | DecisionTreeClassifier,
    feature_row: pd.DataFrame | pd.Series,
    feature_names: list[str],
) -> list[str]:
    """Trace the decision path of a fitted DecisionTreeClassifier for one row.

    Translates each split along the root-to-leaf path into plain-language rules
    and ends with the leaf node's predicted outbreak probability and sample count.
    """
    row_df = _to_single_row_df(feature_row, feature_names)

    if isinstance(tree_pipeline, Pipeline):
        tree_model = tree_pipeline.steps[-1][1]
        X_arr = tree_pipeline[:-1].transform(row_df) if len(tree_pipeline) > 1 else row_df.to_numpy(dtype=float)
    else:
        tree_model = tree_pipeline
        X_arr = row_df.to_numpy(dtype=float)

    if not isinstance(tree_model, DecisionTreeClassifier):
        raise TypeError(f"Expected DecisionTreeClassifier, got {type(tree_model).__name__}")

    tree_ = tree_model.tree_
    node_indicator = tree_model.decision_path(X_arr)
    node_ids = node_indicator.indices[node_indicator.indptr[0] : node_indicator.indptr[1]]

    rules: list[str] = []
    for node_id in node_ids:
        left_child = tree_.children_left[node_id]
        right_child = tree_.children_right[node_id]

        if left_child != right_child:
            feat_idx = int(tree_.feature[node_id])
            feat_name = feature_names[feat_idx]
            label, unit = FEATURE_METADATA.get(feat_name, (feat_name, ""))
            val = float(X_arr[0, feat_idx])
            threshold = float(tree_.threshold[node_id])
            op = "<=" if val <= threshold else ">"

            val_str = _format_value(val, unit)
            thresh_str = _format_value(threshold, unit)
            rules.append(f"{label} ({feat_name} = {val_str}) {op} {thresh_str}")
        else:
            counts = tree_.value[node_id][0]
            total_weight = float(counts.sum())
            classes = list(tree_model.classes_)
            pos_idx = classes.index(1) if 1 in classes else len(classes) - 1
            outbreak_prob = float(counts[pos_idx] / total_weight) if total_weight > 0 else 0.0
            n_samples = int(tree_.n_node_samples[node_id])
            rules.append(
                f"Leaf prediction: {outbreak_prob:.1%} outbreak probability (n={n_samples} training samples)"
            )

    return rules


def explain_linear_drivers(
    linear_pipeline: Pipeline,
    feature_row: pd.DataFrame | pd.Series,
    feature_names: list[str],
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Compute standardized feature contributions ``z_i * coef_i`` for a linear pipeline.

    Supports ``Pipeline`` instances containing a ``StandardScaler`` and a linear
    estimator (``LogisticRegression`` or ``Ridge``) and returns the top ``top_k``
    drivers sorted by absolute contribution.
    """
    row_df = _to_single_row_df(feature_row, feature_names)

    if not isinstance(linear_pipeline, Pipeline):
        raise TypeError(f"Expected sklearn Pipeline, got {type(linear_pipeline).__name__}")

    scaler_idx = None
    for idx, (_, step) in enumerate(linear_pipeline.steps):
        if isinstance(step, StandardScaler):
            scaler_idx = idx
            break

    if scaler_idx is None:
        raise ValueError("Pipeline must contain a fitted StandardScaler step.")

    model = linear_pipeline.steps[-1][1]
    if not hasattr(model, "coef_"):
        raise TypeError(f"Final pipeline step {type(model).__name__} has no coef_ attribute.")

    # Transform through preprocessing steps up to (and including) StandardScaler
    X_pre = linear_pipeline[: scaler_idx + 1].transform(row_df)
    z_vec = np.asarray(X_pre[0], dtype=float)

    # Also compute imputed raw values when an imputer precedes the scaler
    if scaler_idx > 0:
        X_raw = np.asarray(linear_pipeline[:scaler_idx].transform(row_df)[0], dtype=float)
    else:
        X_raw = row_df.to_numpy(dtype=float)[0]

    coefs = np.asarray(model.coef_, dtype=float).ravel()
    if len(coefs) != len(feature_names):
        raise ValueError(
            f"Coefficient length ({len(coefs)}) does not match feature_names ({len(feature_names)})."
        )

    contributions = z_vec * coefs
    drivers: list[dict[str, Any]] = []
    for feat_name, raw_val, z_val, contrib in zip(feature_names, X_raw, z_vec, contributions):
        label, unit = FEATURE_METADATA.get(feat_name, (feat_name, ""))
        c_float = float(contrib)
        drivers.append(
            {
                "feature": feat_name,
                "label": label,
                "value": round(float(raw_val), 4),
                "unit": unit,
                "z_score": round(float(z_val), 4),
                "contribution": round(c_float, 4),
                "direction": "increases_risk" if c_float >= 0 else "decreases_risk",
            }
        )

    drivers.sort(key=lambda d: abs(d["contribution"]), reverse=True)
    return drivers[:top_k]
