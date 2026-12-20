"""AWS Lambda handler: dashboard_api (exposed via Lambda Function URL with CORS)."""

from __future__ import annotations

import json
from typing import Any, Dict

from clear_air.api_service import (
    add_ground,
    discover_osm_grounds,
    get_dashboard_overview,
    trigger_collection,
)
from clear_air.config import get_settings
from clear_air.schemas import GroundCreateRequest


def _response(status: int, body: Any) -> Dict[str, Any]:
    settings = get_settings()
    origin = settings.cors_origins_list[0] if settings.cors_origins_list else "*"
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
        },
        "body": json.dumps(body),
    }


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    http = (event or {}).get("requestContext", {}).get("http", {})
    method = http.get("method", "GET").upper()
    path = http.get("path", "/")
    query = (event or {}).get("queryStringParameters") or {}

    if method == "OPTIONS":
        return _response(200, {"ok": True})

    settings = get_settings()
    if settings.api_auth_token:
        headers = {k.lower(): v for k, v in ((event or {}).get("headers") or {}).items()}
        auth = headers.get("authorization", "")
        if auth != f"Bearer {settings.api_auth_token}":
            return _response(401, {"error": "Unauthorized"})

    try:
        if method == "GET" and path in ("/", "/api/health"):
            return _response(200, {"status": "ok", "service": "clear-air-window"})
        if method == "GET" and path == "/api/dashboard":
            dur = int(query.get("duration_hours", 2))
            interval = int(query.get("interval_minutes", 30))
            return _response(200, get_dashboard_overview(city=query.get("city"), duration_hours=dur, interval_minutes=interval))
        if method == "GET" and path == "/api/grounds/discover":
            return _response(200, {"candidates": discover_osm_grounds()})
        if method == "POST" and path == "/api/grounds":
            payload = json.loads((event or {}).get("body") or "{}")
            created = add_ground(GroundCreateRequest(**payload))
            return _response(201, created.model_dump(mode="json"))
        if method == "POST" and path == "/api/collect":
            return _response(200, trigger_collection(city=query.get("city")))
        return _response(404, {"error": f"Route not found: {method} {path}"})
    except Exception as exc:
        return _response(400, {"error": str(exc)})
