"""Local FastAPI development server mirroring dashboard_api Lambda Function URL."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent))

from clear_air.api_service import (
    add_ground,
    discover_osm_grounds,
    get_dashboard_overview,
    toggle_mock_data,
    trigger_collection,
)
from clear_air.config import get_settings
from clear_air.schemas import GroundCreateRequest

settings = get_settings()

app = FastAPI(title="Clear Air Window API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "clear-air-window", "storage": settings.storage_backend}


@app.get("/api/dashboard")
def dashboard(city: Optional[str] = None, duration_hours: int = 2, interval_minutes: int = 30):
    return get_dashboard_overview(city=city, duration_hours=duration_hours, interval_minutes=interval_minutes)


@app.get("/api/grounds/discover")
def discover_grounds():
    return {"candidates": discover_osm_grounds()}


@app.post("/api/grounds", status_code=201)
def create_ground(req: GroundCreateRequest):
    try:
        return add_ground(req).model_dump(mode="json")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/collect")
def collect(city: Optional[str] = None):
    return trigger_collection(city=city)


@app.post("/api/dev/mock")
def dev_mock(enable: bool = True):
    return toggle_mock_data(enable=enable)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
