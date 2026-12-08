import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import f1_score, mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

# 1. Load daily barangay weather (strictly weather columns, no population)
weather_cols = ["adm4_pcode", "date", "tave", "tmin", "tmax", "pr", "rh"]
w_df = pd.read_csv("data_local/climate_atmosphere.csv", usecols=weather_cols)
w_df["date"] = pd.to_datetime(w_df["date"])

# Optional quick plot of a single barangay's 30-day mean temperature
sample_pcode = w_df["adm4_pcode"].iloc[0]
sub_w = w_df[w_df["adm4_pcode"] == sample_pcode].sort_values("date")
plt.figure(figsize=(10, 3.5))
plt.plot(sub_w["date"], sub_w["tave"].rolling(30).mean(), linewidth=0.9)
plt.title(f"30-Day Mean Temperature — {sample_pcode}")
plt.xlabel("Date")
plt.ylabel("Temperature (°C)")
plt.tight_layout()
plt.show()

# 2. Aggregate daily weather to monthly weather features (city-wide mean per month)
w_df["month_start"] = w_df["date"].dt.to_period("M").dt.to_timestamp()
monthly_weather = (
    w_df.groupby("month_start", as_index=False)
    .agg(
        pr_sum=("pr", "sum"),
        rainy_days=("pr", lambda s: int((s > 1.0).sum())),
        tave_mean=("tave", "mean"),
        tmin_mean=("tmin", "mean"),
        tmax_mean=("tmax", "mean"),
        rh_mean=("rh", "mean"),
    )
    .sort_values("month_start")
)

# Strictly trailing lag features (no same-month leakage)
for col in ["pr_sum", "rainy_days", "tave_mean", "tmax_mean", "rh_mean"]:
    monthly_weather[f"{col}_lag1"] = monthly_weather[col].shift(1)
    monthly_weather[f"{col}_lag2"] = monthly_weather[col].shift(2)

# 3. Load PIDSR dengue cases and aggregate to monthly city totals
d_df = pd.read_csv(
    "data_local/disease_pidsr_totals.csv",
    usecols=["date", "adm3_pcode", "source_name", "disease_common_name", "freq", "case_total"],
)
d_df = d_df[
    (d_df["source_name"] == "PIDSR-DOH")
    & (d_df["disease_common_name"] == "DENGUE FEVER")
    & (d_df["freq"] == "W")
].copy()
d_df["month_start"] = pd.to_datetime(d_df["date"]).dt.to_period("M").dt.to_timestamp()

monthly_cases = (
    d_df.groupby(["adm3_pcode", "month_start"], as_index=False)["case_total"]
    .sum()
    .rename(columns={"case_total": "cases"})
)

# Complete monthly grid per city so missing/zero months are explicit
all_cities = sorted(monthly_cases["adm3_pcode"].unique())
all_months = sorted(monthly_weather["month_start"].unique())
grid = pd.MultiIndex.from_product([all_cities, all_months], names=["adm3_pcode", "month_start"]).to_frame(index=False)

data = (
    grid.merge(monthly_cases, on=["adm3_pcode", "month_start"], how="left")
    .fillna({"cases": 0.0})
    .merge(monthly_weather, on="month_start", how="left")
    .sort_values(["adm3_pcode", "month_start"])
    .reset_index(drop=True)
)

# 4. Chronological split (< 2020 train, >= 2020 holdout) & training-only outbreak label
feature_cols = [
    "pr_sum_lag1", "pr_sum_lag2",
    "rainy_days_lag1", "rainy_days_lag2",
    "tave_mean_lag1", "tave_mean_lag2",
    "tmax_mean_lag1", "tmax_mean_lag2",
    "rh_mean_lag1", "rh_mean_lag2",
]
data = data.dropna(subset=feature_cols).copy()
data["log_cases"] = np.log1p(data["cases"])

train_mask = data["month_start"] < "2020-01-01"
test_mask = data["month_start"] >= "2020-01-01"

# Define outbreak threshold per city strictly from training data
city_stats = (
    data[train_mask]
    .groupby("adm3_pcode")["cases"]
    .agg(base_mean="mean", base_std="std")
    .fillna({"base_std": 0.0})
)
data = data.merge(city_stats, on="adm3_pcode", how="left")
data["is_outbreak"] = (
    (data["cases"] > data["base_mean"] + 0.5 * data["base_std"]) & (data["cases"] >= 5)
).astype(int)

X_train, X_test = data.loc[train_mask, feature_cols], data.loc[test_mask, feature_cols]
y_reg_train, y_reg_test = data.loc[train_mask, "log_cases"], data.loc[test_mask, "log_cases"]
y_clf_train, y_clf_test = data.loc[train_mask, "is_outbreak"], data.loc[test_mask, "is_outbreak"]

# 5. Train simple weather-only Ridge (cases) and LogisticRegression (outbreak alert)
reg_model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=10.0))
reg_model.fit(X_train, y_reg_train)

clf_model = make_pipeline(
    SimpleImputer(strategy="median"),
    StandardScaler(),
    LogisticRegression(C=0.5, class_weight="balanced", max_iter=1000),
)
clf_model.fit(X_train, y_clf_train)

# 6. Evaluate on holdout (2020+)
pred_log = reg_model.predict(X_test)
pred_cases = np.expm1(np.clip(pred_log, 0, None))
actual_cases = np.expm1(y_reg_test)

pred_probs = clf_model.predict_proba(X_test)[:, 1]
pred_alert = (pred_probs >= 0.5).astype(int)

print(f"Holdout RMSE (log_cases): {root_mean_squared_error(y_reg_test, pred_log):.4f}")
print(f"Holdout MAE (actual cases): {mean_absolute_error(actual_cases, pred_cases):.2f}")
print(f"Holdout F1 (outbreak alert): {f1_score(y_clf_test, pred_alert, zero_division=0):.4f}")

# 7. Plot actual vs. weather-only predicted cases for one holdout city
plot_city = all_cities[0]
sub_test = data[test_mask & (data["adm3_pcode"] == plot_city)].copy()
sub_test["pred_cases"] = np.expm1(
    np.clip(reg_model.predict(sub_test[feature_cols]), 0, None)
)

plt.figure(figsize=(10, 4))
plt.plot(sub_test["month_start"], sub_test["cases"], label="Actual Cases", marker="o", markersize=3)
plt.plot(sub_test["month_start"], sub_test["pred_cases"], label="Weather-Only Ridge Forecast", marker="x", markersize=3)
plt.title(f"Weather-Only Monthly Dengue Forecast (2020+) — {plot_city}")
plt.xlabel("Month")
plt.ylabel("Monthly Cases")
plt.legend()
plt.tight_layout()
plt.show()