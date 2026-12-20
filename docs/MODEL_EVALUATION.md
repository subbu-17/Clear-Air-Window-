# ML Model Evaluation & Forecasting Report

## 1. Pipeline Design
- **Targets**: `PM2.5` and `PM10` concentrations (µg/m³). CPCB AQI is derived downstream using official breakpoints rather than predicted directly as a black box.
- **Features** (`backend/clear_air/ml/features.py`):
  - Strictly causal lags: `lag_1`, `lag_2`, `lag_3`
  - Rolling averages: `roll_mean_3`, `roll_mean_6` (shifted by 1 to prevent leakage)
  - Cyclical time: `hour_sin`, `hour_cos`, `day_of_week`
  - Meteorology (Open-Meteo): `temperature_c`, `relative_humidity_pct`, `wind_speed_kmh`
- **Candidate Models** (`backend/clear_air/ml/train.py`):
  1. `LinearRegression` (baseline)
  2. `RandomForestRegressor` (`n_estimators=80, max_depth=8`)
  3. `GradientBoostingRegressor` (`n_estimators=80, max_depth=4, learning_rate=0.08`)
- **Validation**: Chronological 80/20 train/test split (no random shuffling) evaluated on **MAE** and **RMSE**.
- **Anomaly Detection** (`backend/clear_air/ml/anomaly.py`): `IsolationForest` + spatial peer-median disagreement flagging, kept separate from schema/range validation.

## 2. Current Data Availability Status
- **ML Model Trained**: `False` (0 real historical CPCB/OpenAQ observations stored locally because `OPENAQ_API_KEY` and `CPCB_API_KEY` are not configured in this workspace).
- Per Clear Air Window's strict data-integrity policy, the training pipeline **refuses to train on fabricated or mock data**.
- In inference (`backend/clear_air/ml/forecaster.py`), when no trained `forecaster_bundle.joblib` exists, the system transparently uses a **persistence + wind-dispersion baseline**, displays `ml_model_trained: false` in the UI, and widens uncertainty bounds with forecast horizon.

## 3. Activating ML Training
Once `data_collector` (EventBridge) has accumulated at least `48` real chronological observations in DynamoDB or local store:
```bash
cd backend
python clear_air/ml/train.py --out data/models/forecaster_bundle.joblib
```
The script will evaluate all 3 models, print MAE/RMSE metrics, and serialize the winning model bundle for `aqi_forecaster` Lambda.
