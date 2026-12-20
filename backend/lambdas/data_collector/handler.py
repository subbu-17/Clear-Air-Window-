"""AWS Lambda handler: data_collector (triggered by Amazon EventBridge every 15 min)."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict

from clear_air.api_service import trigger_collection

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    city = (event or {}).get("city")
    result = trigger_collection(city=city)
    logger.info("data_collector completed: %s", json.dumps(result))
    return {"statusCode": 200, "body": json.dumps(result)}
