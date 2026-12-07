# DengueRadar PH 🇵🇭

**Live Web App:** [https://dengueradarph.azurewebsites.net/](https://dengueradarph-a0ejhuc8auejb4ea.indonesiacentral-01.azurewebsites.net/)

**DengueRadar PH** is an early-warning dengue risk forecasting and health surveillance platform built for the Philippines. It helps local health officials, LGU response teams, and everyday residents anticipate dengue risks weeks ahead of potential surges.

By combining real-time weather telemetry, lagged temperature and rainfall signals, and neighborhood spatial data, DengueRadar PH estimates mosquito breeding conditions and dengue outbreak risk at both the **city/municipality (`ADM3`)** and **barangay (`ADM4`)** levels—falling back smoothly to nationwide weather-driven inference anywhere outside calibrated surveillance zones.

---

## Tech Stack

### **Frontend**

- **React 19 & Vite**: Fast, responsive Single-Page Application (SPA) built for desktop and mobile browsers.
- **Tailwind CSS (v4)**: Utility-first styling for risk dashboards, benchmark drawers, and action cards.
- **Leaflet & React-Leaflet**: Interactive map for clicking coordinates, inspecting localities, and viewing geographic risk tiers.
- **Lucide React**: Clean iconography for weather drivers, alert states, and advisories.

### **Backend & Cloud**

- **FastAPI (Python 3.12)**: Asynchronous REST API (`/api/v1`) handling spatial snapping, feature assembly, ML inference, and response dispatch optimization.
- **Uvicorn & Gunicorn**: Production ASGI server running on Azure App Service (Linux) with automated CI/CD via GitHub Actions.
- **Pydantic**: Request/response schema validation and configuration management.
- **HTTPX & Cachetools**: Async client for live Open-Meteo weather queries paired with in-memory TTL caching to keep repeat lookups fast.

### **Machine Learning & Data Sources**

- **Scikit-Learn**: Interpretable ("white-box") models (`LogisticRegression`, `DecisionTreeClassifier`, `Ridge`, and `DecisionTreeRegressor`) evaluated against a naive seasonal baseline on a chronological 2020–2022 holdout split.
- **Pandas & NumPy**: Temporal lag aggregation, log-space target transformation (`log1p` / `expm1`), and spatial preprocessing.
- **Joblib**: Lightweight serialization for fast model loading at server startup.
- **Datasets & Telemetry**:
  - **Project CCHAIN / PIDSR-DOH & LGU Surveillance**: Historical Philippine dengue case totals (2008–2022) and local spatial baselines.
  - **WorldPop**: High-resolution population counts and density estimates.
  - **Google Open Buildings**: Building footprint density and urban built-up area metrics.
  - **ERA5 & Open-Meteo**: Historical reanalysis and live daily temperature, precipitation, and humidity feeds.

---

## Repository Structure

- `app/` — FastAPI backend (v1 routes, Open-Meteo client, feature builder, ML inference, and dispatch optimizer).
- `frontend/` — React 19 + Vite + Tailwind SPA source code.
- `artifacts/` — Pre-trained `.joblib` pipelines, spatial lookup tables, and holdout benchmarks.
- `tests/` — Pytest suite verifying API endpoints, spatial fallback, and inference contracts.
- `training/notebooks/` — Exploratory data analysis (EDA) and model prototyping.
- `training/scripts/` — Offline feature engineering (`build_features.py`) and training (`train_models.py`).
- `data_samples/` — Sample fixtures and schema definitions tracked in Git.
- `data_local/` — Local raw and processed datasets (git-ignored).
- `.github/workflows/` — GitHub Actions pipeline for automated testing, frontend build, and Azure deploy.

---

## How the System & ML Models Work

When you click a point on the map, DengueRadar PH checks whether the coordinates fall within **3 km** of a calibrated **Project CCHAIN** locality. If so, it snaps to that barangay or municipality and pairs local spatial priors with live **Open-Meteo** weather history; anywhere else in the Philippines, it automatically runs in **Weather-Only Fallback** mode so every coordinate returns a valid assessment.

Instead of opaque "black-box" deep learning, DengueRadar PH relies on **interpretable tabular models** across two administrative tiers:

1. **Tier 1 (`ADM3`)**: City & Municipality Level (e.g., Manila, Quezon City, Tacloban).
2. **Tier 2 (`ADM4`)**: Barangay Level (individual neighborhoods).

For each tier, **four lightweight models** (benchmarked alongside a Naive Seasonal Baseline) generate complementary signals:

| Model                        | Task           | Output                               | Role in Assessment                                                                                                                |
| :--------------------------- | :------------- | :----------------------------------- | :-------------------------------------------------------------------------------------------------------------------------------- |
| **Logistic Regression**      | Classification | **Outbreak Probability (`0%–100%`)** | Estimates the probability that dengue cases will exceed normal seasonal levels based on standardized weather and spatial drivers. |
| **Decision Tree Classifier** | Classification | **Risk Flag (`0` or `1`)**           | Applies transparent threshold rules across rainfall, temperature, and seasonality to flag elevated risk.                          |
| **Ridge Regression**         | Regression     | **Expected Case Burden**             | Predicts $\log(1 + \text{cases})$ using a regularized linear model, then converts back to case counts via $e^{\hat{y}} - 1$.      |
| **Decision Tree Regressor**  | Regression     | **Expected Case Burden**             | Captures non-linear interactions in log-case space to estimate expected monthly cases.                                            |

_(Note: Full 2020–2022 chronological holdout metrics—including `PR-AUC`, `ROC-AUC`, `F1`, `MAE`, and `RMSE`—are built directly into the web app's benchmark drawer so users can inspect model performance and limitations transparently.)_

---

## What Drives the Predictions

Dengue is transmitted by _Aedes aegypti_ mosquitoes, whose breeding and virus-incubation cycles respond predictably to weather and urban density:

### 1. Rainfall & Standing Water (14-, 30-, and 60-Day Lags)

- **What is measured**: Cumulative rainfall (mm), peak single-day precipitation, and rainy-day counts over trailing 14-, 30-, and 60-day windows.
- **Why it is lagged**: Rain today does not cause an outbreak tomorrow. _Aedes_ eggs take roughly 7–10 days to develop into biting adults, followed by another 1–2 weeks for the dengue virus to incubate inside the mosquito and reach human symptom onset. Trailing 30- and 60-day windows capture that biological lag.

### 2. Temperature ("The Mosquito Sweet Spot")

- **What is measured**: Trailing 14- and 30-day average, minimum, and maximum temperatures, plus days spent inside the **25°C–32°C** range.
- **Why it matters**: Within **25°C–32°C**, mosquitoes digest blood meals faster, lay eggs more frequently, and incubate the virus more rapidly. Extreme heat (>35°C) or cooler temperatures (<18°C) suppress mosquito survival and activity.

### 3. Relative Humidity

- **What is measured**: Daily relative humidity (%) and warm-humid day counts (humidity ≥ 75% and temperature ≥ 25°C).
- **Why it matters**: Higher humidity reduces desiccation, helping adult mosquitoes survive long enough to bite multiple hosts.

### 4. Philippine Monsoon Seasonality (_Habagat_ vs. _Amihan_)

- **What is measured**: Calendar month and seasonal cycles covering the **Habagat** southwest monsoon (June–October) and **Amihan** northeast monsoon (November–February).
- **Why it matters**: Dengue incidence in the Philippines historically rises during _Habagat_ rains, giving the models an essential seasonal baseline.

### 5. Neighborhood Density & Urban Environment

- **What is measured**: Population density (people/km²), land area, building footprint density, and distance to the coast.
- **Why it matters**: _Aedes aegypti_ typically stays within ~100 meters of its breeding site. Dense residential areas with closely packed buildings provide abundant hosts and artificial water containers.

---

## Risk States & DOH 4S Action Plans

Each assessment maps predicted risk to one of four operational states paired with **Department of Health (DOH) 4S** guidance:

- 🟢 **Normal Watch**: Routine weekly household cleanup and roof gutter checks.
- 🟡 **Breeding Watch**: Weather favors larval growth; tightly cover water drums and scrub container walls.
- 🟠 **Pre-Outbreak Alert**: Elevated transmission risk detected; organize barangay-wide clean-up drives and clear stagnant water.
- 🔴 **Active Outbreak / Dispatch 4S**: High outbreak probability; prioritize LGU vector control, targeted misting/fogging, and early clinical consultation for fevers.

---

## Local Development

### 1. Backend (FastAPI)

1. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Start the FastAPI server:
   ```bash
   uvicorn app.main:app --reload
   ```
3. Open `http://localhost:8000/docs` in your browser for the interactive Swagger API explorer, or run the test suite with:
   ```bash
   python -m pytest -v
   ```

### 2. Frontend (React + Vite)

1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```
2. Install Node dependencies:
   ```bash
   npm install
   ```
3. Start the development server:
   ```bash
   npm run dev
   ```
