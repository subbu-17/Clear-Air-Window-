"""AWS Lambda handler: station_intelligence."""

from __future__ import annotations

import json
from typing import Any, Dict

from clear_air.db import get_repository
from clear_air.intelligence.estimator import estimate_ground_conditions
from clear_air.ml.anomaly import flag_statistical_anomalies
from clear_air.providers.open_meteo import OpenMeteoProvider


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    repo = get_repository()
    ground_id = (event or {}).get("ground_id")
    grounds = [repo.get_ground(ground_id)] if ground_id else repo.list_grounds()
    grounds = [g for g in grounds if g is not None]

    observations = flag_statistical_anomalies(repo.get_recent_observations())
    meteo = OpenMeteoProvider()
    estimates = []
    for g in grounds:
        curr_wx, _, _ = meteo.fetch_weather(g.latitude, g.longitude, forecast_hours=1)
        estimates.append(estimate_ground_conditions(g, observations, weather=curr_wx).model_dump(mode="json"))

    return {"statusCode": 200, "body": json.dumps({"estimates": estimates})}
