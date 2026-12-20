"""Shared API service logic used by both AWS Lambda (dashboard_api) and local FastAPI server."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from clear_air.config import get_settings
from clear_air.db import LocalRepository, get_repository
from clear_air.intelligence.estimator import estimate_ground_conditions
from clear_air.intelligence.historical_patterns import analyze_historical_patterns
from clear_air.ml.anomaly import flag_statistical_anomalies
from clear_air.ml.forecaster import generate_ground_forecast
from clear_air.pipeline.collector import DataCollectionPipeline
from clear_air.providers.open_meteo import OpenMeteoProvider
from clear_air.providers.overpass import OverpassGroundProvider
from clear_air.recommendation.engine import rank_recommendations
from clear_air.recommendation.ground_decision import evaluate_ground_suitability
from clear_air.recommendation.practice_time import build_best_practice_plan
from clear_air.schemas import Ground, GroundCreateRequest, GroundEstimate, GroundForecast


def get_dashboard_overview(
    city: Optional[str] = None,
    duration_hours: int = 2,
    interval_minutes: int = 30,
) -> Dict[str, Any]:
    """Return full dashboard payload: ground decisions, practice-time plans, forecasts, provider health."""
    settings = get_settings()
    repo = get_repository()
    target_city = city or settings.default_city
    grounds = repo.list_grounds(city=target_city)
    observations = repo.get_recent_observations(limit_per_station=200)
    observations = flag_statistical_anomalies(observations)
    provider_health = repo.get_provider_health()

    meteo = OpenMeteoProvider()
    estimates: List[GroundEstimate] = []
    forecasts: Dict[str, GroundForecast] = {}
    ground_decisions = []
    practice_plans: Dict[str, Any] = {}
    pairs = []

    for g in grounds:
        curr_wx, hourly_wx, _ = meteo.fetch_weather(g.latitude, g.longitude, forecast_hours=18)
        daylight = meteo.fetch_daylight_bounds(g.latitude, g.longitude)
        est = estimate_ground_conditions(g, observations, weather=curr_wx)
        fc = generate_ground_forecast(est, hourly_weather=hourly_wx, horizon_hours=6)
        hist = analyze_historical_patterns(est, observations)
        gd = evaluate_ground_suitability(est, settings=settings)
        plan = build_best_practice_plan(
            est,
            daylight,
            hourly_wx,
            historical_pattern=hist,
            duration_hours=duration_hours,
            interval_minutes=interval_minutes,
            settings=settings,
        )
        estimates.append(est)
        forecasts[g.ground_id] = fc
        ground_decisions.append(gd.model_dump(mode="json"))
        practice_plans[g.ground_id] = plan.model_dump(mode="json")
        pairs.append((est, fc))

    recommendations = rank_recommendations(pairs)

    # Aggregate station freshness counts across unique stations
    unique_stations = {}
    for est in estimates:
        for st in est.nearby_stations:
            unique_stations[st.station_id] = st
    fresh_count = sum(1 for s in unique_stations.values() if s.freshness.value == "Fresh")
    aging_count = sum(1 for s in unique_stations.values() if s.freshness.value == "Aging")
    stale_count = sum(1 for s in unique_stations.values() if s.freshness.value == "Stale")
    anomaly_count = sum(1 for s in unique_stations.values() if s.anomaly_flagged)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "city": target_city,
        "thresholds": {
            "search_radius_km": settings.search_radius_km,
            "fresh_minutes": settings.fresh_threshold_minutes,
            "aging_minutes": settings.aging_threshold_minutes,
            "stale_minutes": settings.stale_threshold_minutes,
            "caution_aqi": settings.caution_aqi_threshold,
            "postpone_aqi": settings.postpone_aqi_threshold,
        },
        "summary": {
            "monitored_grounds": len(grounds),
            "unique_stations": len(unique_stations),
            "fresh_stations": fresh_count,
            "aging_stations": aging_count,
            "stale_stations": stale_count,
            "anomalies_flagged": anomaly_count,
            "contains_mock_data": any(e.contains_mock_data for e in estimates),
        },
        "grounds": [g.model_dump(mode="json") for g in grounds],
        "estimates": [e.model_dump(mode="json") for e in estimates],
        "ground_decisions": ground_decisions,
        "practice_plans": practice_plans,
        "forecasts": {gid: fc.model_dump(mode="json") for gid, fc in forecasts.items()},
        "recommendations": [r.model_dump(mode="json") for r in recommendations],
        "provider_health": [h.model_dump(mode="json") for h in provider_health],
        "stations": [s.model_dump(mode="json") for s in unique_stations.values()],
    }


def add_ground(req: GroundCreateRequest) -> Ground:
    repo = get_repository()
    ground = Ground(
        ground_id=f"G-{uuid.uuid4().hex[:6].upper()}",
        name=req.name.strip(),
        latitude=req.latitude,
        longitude=req.longitude,
        city=req.city.strip(),
        state=req.state.strip(),
        sport_verified=req.sport_verified,
        created_at=datetime.now(timezone.utc),
        source=req.source,
    )
    return repo.save_ground(ground)


def discover_osm_grounds(south: float = 10.95, west: float = 76.90, north: float = 11.10, east: float = 77.08) -> List[Dict[str, Any]]:
    provider = OverpassGroundProvider()
    return provider.discover_cricket_grounds(south=south, west=west, north=north, east=east)


def trigger_collection(city: Optional[str] = None) -> Dict[str, Any]:
    settings = get_settings()
    repo = get_repository()
    grounds = repo.list_grounds(city=city or settings.default_city)
    lat = grounds[0].latitude if grounds else 11.0277
    lon = grounds[0].longitude if grounds else 77.0274

    pipeline = DataCollectionPipeline(settings=settings)
    stations, obs, health, dup_count = pipeline.collect(lat, lon, city=city or settings.default_city)
    obs = flag_statistical_anomalies(obs)

    # Preserve last_success_at for providers that timed out or were temporarily unavailable
    prev_health = {h.provider: h for h in repo.get_provider_health()}
    merged_health = []
    for h in health:
        if h.last_success_at is None and h.provider in prev_health:
            h = h.model_copy(update={"last_success_at": prev_health[h.provider].last_success_at})
        merged_health.append(h)

    repo.save_stations(stations)
    repo.save_observations(obs)
    repo.save_provider_health(merged_health)

    return {
        "stations_collected": len(stations),
        "observations_saved": len(obs),
        "duplicates_dropped": dup_count,
        "provider_health": [h.model_dump(mode="json") for h in merged_health],
    }


def toggle_mock_data(enable: bool) -> Dict[str, Any]:
    """Local development helper to load or clear clearly labeled mock observations."""
    repo = get_repository()
    if not isinstance(repo, LocalRepository):
        return {"error": "Mock data toggle is only available in local storage mode."}
    if enable:
        count = repo.load_mock_dev_data()
        return {"mock_enabled": True, "observations_loaded": count}
    repo.clear_mock_data()
    return {"mock_enabled": False, "observations_loaded": 0}
