# Clear Air Window

**AI-Powered, Confidence-Aware Cricket Practice Planner During Winter Smog**

Clear Air Window helps campus cricket captains decide **where** (`Ground Suitability Decision`) and **when** (`Best Practice Time` within actual daylight hours) to practice during winter smog—combining real-time air-quality observations, station-to-ground distance, observation freshness, inter-station agreement, historical hourly distributions, weather forecasts, and explainable safety thresholds.

> **Core Principle**: A ground with a low but stale reading (e.g., 5 hours or 5 months old) must never be treated as equivalent to a ground with a fresh reading nearby. When evidence is insufficient, stale, or exceeds CPCB limits, the system outputs `INSUFFICIENT DATA` or `POSTPONE`.

---

## Verified Coimbatore Grounds (OpenStreetMap Nominatim)
1. **CIT Campus Cricket Ground** (`11.027700, 77.027369` — OSM `way/128979859`)
2. **PSG College of Technology Ground** (`11.024683, 77.002843` — OSM `way/128980433`)
3. **Nehru Stadium, Coimbatore** (`11.005989, 76.970134` — OSM `way/960623379`, multi-sport)
4. **SKCET Ground (Near SIDCO Kurichi)** (`10.937125, 76.956405` — OSM `node/1474928621`)
5. **Rathinam Campus Ground (Near SIDCO Kurichi)** (`10.932987, 76.976945` — OSM `node/13249353722`)
6. **Karpagam Academy Ground** (`10.917427, 76.988259` — OSM `way/640191051`)

---

## Key Features
- **Section A — Ground Suitability Decision**: Evaluates current ground conditions independently (`SUITABLE`, `CAUTION`, `POSTPONE`, `INSUFFICIENT DATA`), anchored by station distance, freshness, and confidence.
- **Section B — Best Practice Time (Daylight Window)**: Fetches actual sunrise/sunset via Open-Meteo (with a `6:00 AM–6:00 PM` fallback), generates overlapping `1h` / `2h` / `3h` windows at `30 min` or `60 min` intervals, and ranks by full-session mean + peak AQI and confidence.
- **Historical Pattern Analysis**: Computes hourly `P25`, `Median`, `P75`, and `Mean` distributions from real stored observations and reduces confidence when current readings contradict historical expectations.
- **Real Data Providers (Independent & Circuit-Broken)**:
  - **OpenAQ v3**: Live Coimbatore CPCB/TNPCB station (`SIDCO Kurichi`, ID `8914`)
  - **CPCB / `data.gov.in`**: Paginated adapter with explicit status classification (`SUCCESS`, `PARTIAL_DATA`, `TIMEOUT`, `AUTHENTICATION_ERROR`, `RATE_LIMITED`, `SERVICE_UNAVAILABLE`, `EMPTY_DATASET`, `CONFIGURATION_ERROR`)
  - **Open-Meteo Weather & CAMS**: Hourly meteorology, sunrise/sunset, and gridded atmospheric fallback
- **ML Forecasting & Anomaly Detection**: Chronological `LinearRegression`, `RandomForestRegressor`, and `GradientBoostingRegressor` training pipeline (`train.py`) with transparent persistence/historical baseline when `< 48` real rows exist, plus Isolation Forest + peer-median spike detection.

---

## Project Structure
- `backend/clear_air/` — Core Python package (providers, collector pipeline, CPCB AQI, station intelligence, historical patterns, ground decision, daylight practice-time planner, ML forecasting, DynamoDB/local repositories)
- `backend/lambdas/` — 5 AWS Lambda handlers (`data_collector`, `station_intelligence`, `aqi_forecaster`, `recommendation_engine`, `dashboard_api`)
- `backend/tests/` — 18 unit & scenario tests (`test_scenarios.py`, `test_redesign.py`)
- `frontend/` — React + TypeScript + Vite + Tailwind + Leaflet + Recharts dashboard
- `infra/` — AWS SAM template (`template.yaml`) + PowerShell deploy script (`deploy.ps1`)
- `docs/` — [ARCHITECTURE.md](docs/ARCHITECTURE.md), [AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md), [MODEL_EVALUATION.md](docs/MODEL_EVALUATION.md)
- `DATA_FEASIBILITY_REPORT.md` — Empirical Coimbatore data audit, API diagnostics, and methodology

---

## Quick Start (Local Development)

### 1. Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements-ml.txt
copy .env.example .env
# Add OPENAQ_API_KEY and CPCB_API_KEY in backend/.env if available
.\.venv\Scripts\python.exe local_server.py
```
Backend runs at `http://127.0.0.1:8000` (`http://127.0.0.1:8000/api/health`).

### 2. Frontend
```powershell
cd frontend
copy .env.example .env.local
npm install
npm run dev
```
Open `http://localhost:5173`. Use **"Load Mock Dev Data"** in the header if testing offline without API keys (mock stations are explicitly badged `MOCK`).

### 3. Run All Tests & Production Build
```powershell
.\backend\.venv\Scripts\pytest.exe backend\tests\ -v
npm --prefix frontend run build
```

### 4. AWS Deployment (DynamoDB + Lambda + EventBridge + Amplify)
See [docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md) for SAM deployment (`.\infra\deploy.ps1`) and AWS Amplify Git connection instructions.
