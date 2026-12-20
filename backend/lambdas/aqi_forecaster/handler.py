"""AWS Lambda handler: aqi_forecaster."""

from __future__ import annotations

import json
from typing import Any, Dict

from clear_air.db import get_repository
from clear_air.intelligence.estimator import estimate_ground_conditions
from clear_air.ml.forecaster import generate_ground_forecast
from clear_air.providers.open_meteo import OpenMeteoProvider


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    repo = get_repository()
    ground_id = (event or {}).get("ground_id")
    grounds = [repo.get_ground(ground_id)] if ground_id else repo.list_grounds()
    grounds = [g for g in grounds if g is not None]

    observations = repo.get_recent_observations()
    meteo = OpenMeteoProvider()
    forecasts = {}
    for g in grounds:
        curr_wx, hourly_wx, _ = meteo.fetch_weather(g.latitude, g.longitude, forecast_hours=8)
        est = estimate_ground_conditions(g, observations, weather=curr_wx)
        fc = generate_ground_forecast(est, hourly_weather=hourly_wx, horizon_hours=6)
        repo.save_predictions(g.ground_id, fc.points, fc.model_version)
        forecasts[g.ground_id] = fc.model_dump(mode="json")

    return {"statusCode": 200, "body": json.dumps({"forecasts": forecasts})}
