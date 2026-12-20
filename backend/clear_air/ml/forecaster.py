"""Pollution forecasting inference module with transparent persistence fallback."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import joblib
except ImportError:  # Slim Lambda runtime without joblib
    joblib = None  # type: ignore[assignment]

from clear_air.config import Settings, get_settings
from clear_air.intelligence.aqi import categorize_cpcb_aqi, compute_cpcb_aqi
try:
    from clear_air.ml.features import make_inference_feature_row
except ImportError:
    make_inference_feature_row = None  # type: ignore[assignment]
from clear_air.schemas import (
    DataClassification,
    ForecastPoint,
    GroundEstimate,
    GroundForecast,
    Pollutants,
    WeatherSnapshot,
)

logger = logging.getLogger(__name__)


@lru_cache(maxsize=2)
def _load_bundle(model_path_str: str) -> Optional[Dict[str, Any]]:
    if joblib is None:
        return None
    path = Path(model_path_str)
    if not path.exists():
        return None
    try:
        return joblib.load(path)
    except Exception as exc:
        logger.warning("Failed to load ML bundle at %s: %s", path, exc)
        return None


def generate_ground_forecast(
    estimate: GroundEstimate,
    hourly_weather: Optional[List[WeatherSnapshot]] = None,
    *,
    historical_pm25: Optional[List[float]] = None,
    historical_pm10: Optional[List[float]] = None,
    horizon_hours: int = 6,
    settings: Optional[Settings] = None,
) -> GroundForecast:
    """Generate 1..horizon_hours pollution predictions with uncertainty intervals.

    Uses trained Joblib ML models when available; otherwise uses a transparent
    persistence + wind-dispersion baseline and marks ml_model_trained=False.
    """
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    model_path = str(cfg.resolve_path(cfg.model_path))
    bundle = _load_bundle(model_path)

    ml_trained = bool(bundle and bundle.get("targets"))
    model_version = bundle.get("model_version", "persistence-v1") if bundle else "persistence-v1"
    model_metrics = bundle.get("metrics", {}) if bundle else {}

    if estimate.pm25 is None and estimate.pm10 is None:
        return GroundForecast(
            ground_id=estimate.ground_id,
            generated_at=now,
            ml_model_trained=ml_trained,
            model_version=model_version,
            model_metrics=model_metrics,
            notice="Forecasting unavailable: no baseline PM2.5 or PM10 estimate for this ground.",
            points=[],
        )

    pm25_history = list(historical_pm25 or [])
    if estimate.pm25 is not None and (not pm25_history or pm25_history[-1] != estimate.pm25):
        pm25_history.append(estimate.pm25)

    pm10_history = list(historical_pm10 or [])
    if estimate.pm10 is not None and (not pm10_history or pm10_history[-1] != estimate.pm10):
        pm10_history.append(estimate.pm10)

    points: List[ForecastPoint] = []
    notice = (
        f"Using trained ML forecaster ({model_version})."
        if ml_trained
        else "ML model not yet trained (insufficient historical data); using transparent persistence baseline."
    )

    for h in range(1, max(1, min(horizon_hours, 12)) + 1):
        target_dt = (now + timedelta(hours=h)).replace(minute=0, second=0, microsecond=0)
        wx = hourly_weather[h - 1] if hourly_weather and (h - 1) < len(hourly_weather) else estimate.weather
        temp = wx.temperature_c if wx and wx.temperature_c is not None else 25.0
        rh = wx.relative_humidity_pct if wx and wx.relative_humidity_pct is not None else 60.0
        wind = wx.wind_speed_kmh if wx and wx.wind_speed_kmh is not None else 8.0

        pred_pm25: Optional[float] = None
        pred_pm10: Optional[float] = None
        used_name = "persistence_baseline"

        # Predict PM2.5
        if pm25_history:
            if ml_trained and "pm25" in bundle["targets"]:
                t_info = bundle["targets"]["pm25"]
                X = make_inference_feature_row(
                    pm25_history, target_dt.hour, target_dt.weekday(), temp, rh, wind
                )
                pred_pm25 = max(0.0, round(float(t_info["model"].predict(X)[0]), 2))
                used_name = t_info.get("model_name", "ml_model")
            else:
                # Transparent persistence with gentle wind-dispersion adjustment
                wind_factor = max(0.85, min(1.12, 1.0 - (wind - 8.0) * 0.012))
                pred_pm25 = max(0.0, round(pm25_history[-1] * wind_factor, 2))
            pm25_history.append(pred_pm25)

        # Predict PM10
        if pm10_history:
            if ml_trained and "pm10" in bundle["targets"]:
                t_info = bundle["targets"]["pm10"]
                X = make_inference_feature_row(
                    pm10_history, target_dt.hour, target_dt.weekday(), temp, rh, wind
                )
                pred_pm10 = max(0.0, round(float(t_info["model"].predict(X)[0]), 2))
                used_name = t_info.get("model_name", "ml_model")
            else:
                wind_factor = max(0.85, min(1.12, 1.0 - (wind - 8.0) * 0.012))
                pred_pm10 = max(0.0, round(pm10_history[-1] * wind_factor, 2))
            pm10_history.append(pred_pm10)

        # Uncertainty grows with horizon and base station uncertainty
        horizon_scale = 0.08 * h
        base_u25 = estimate.uncertainty_pm25 or (pred_pm25 * 0.12 if pred_pm25 is not None else 0.0)
        u25 = round(base_u25 + (pred_pm25 * horizon_scale if pred_pm25 is not None else 0.0), 2)
        base_u10 = estimate.uncertainty_pm10 or (pred_pm10 * 0.12 if pred_pm10 is not None else 0.0)
        u10 = round(base_u10 + (pred_pm10 * horizon_scale if pred_pm10 is not None else 0.0), 2)

        pred_aqi, _, _ = compute_cpcb_aqi(Pollutants(pm25=pred_pm25, pm10=pred_pm10))

        points.append(
            ForecastPoint(
                target_time=target_dt,
                horizon_hours=h,
                predicted_pm25=pred_pm25,
                predicted_pm10=pred_pm10,
                predicted_aqi=pred_aqi,
                aqi_category=categorize_cpcb_aqi(pred_aqi),
                lower_pm25=round(max(0.0, pred_pm25 - u25), 2) if pred_pm25 is not None else None,
                upper_pm25=round(pred_pm25 + u25, 2) if pred_pm25 is not None else None,
                lower_pm10=round(max(0.0, pred_pm10 - u10), 2) if pred_pm10 is not None else None,
                upper_pm10=round(pred_pm10 + u10, 2) if pred_pm10 is not None else None,
                classification=DataClassification.MODEL_PREDICTION,
                model_used=used_name,
                weather=wx,
            )
        )

    return GroundForecast(
        ground_id=estimate.ground_id,
        generated_at=now,
        ml_model_trained=ml_trained,
        model_version=model_version,
        model_metrics=model_metrics,
        notice=notice,
        points=points,
    )
