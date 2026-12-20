"""AWS Lambda handler: recommendation_engine."""

from __future__ import annotations

import json
from typing import Any, Dict

from clear_air.db import get_repository
from clear_air.intelligence.estimator import estimate_ground_conditions
from clear_air.ml.anomaly import flag_statistical_anomalies
from clear_air.ml.forecaster import generate_ground_forecast
from clear_air.providers.open_meteo import OpenMeteoProvider
from clear_air.recommendation.engine import rank_recommendations


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    repo = get_repository()
    grounds = repo.list_grounds()
    observations = flag_statistical_anomalies(repo.get_recent_observations())
    meteo = OpenMeteoProvider()

    pairs = []
    for g in grounds:
        curr_wx, hourly_wx, _ = meteo.fetch_weather(g.latitude, g.longitude, forecast_hours=8)
        est = estimate_ground_conditions(g, observations, weather=curr_wx)
        fc = generate_ground_forecast(est, hourly_weather=hourly_wx, horizon_hours=6)
        pairs.append((est, fc))

    recs = rank_recommendations(pairs)
    for r in recs:
        repo.save_recommendation(r)

    return {"statusCode": 200, "body": json.dumps({"recommendations": [r.model_dump(mode="json") for r in recs]})}
