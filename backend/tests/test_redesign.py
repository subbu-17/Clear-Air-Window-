"""Tests for separated Ground Decision, Best Practice Time, Historical Patterns, and Daylight Constraints."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clear_air.intelligence.estimator import estimate_ground_conditions
from clear_air.intelligence.historical_patterns import analyze_historical_patterns
from clear_air.recommendation.ground_decision import evaluate_ground_suitability
from clear_air.recommendation.practice_time import IST, build_best_practice_plan
from clear_air.schemas import (
    DaylightWindow,
    Ground,
    GroundDecisionEnum,
    Observation,
    Pollutants,
    WeatherSnapshot,
)


def _ground() -> Ground:
    return Ground(
        ground_id="G001",
        name="CIT Campus Cricket Ground",
        latitude=11.0277,
        longitude=77.0274,
        city="Coimbatore",
        state="Tamil Nadu",
        created_at=datetime.now(timezone.utc),
        source="osm_nominatim",
    )


def _obs(sid: str, lat: float, lon: float, age_min: float, pm25: float, pm10: float, ref: datetime) -> Observation:
    return Observation(
        station_id=sid,
        station_name=f"Station {sid}",
        latitude=lat,
        longitude=lon,
        pollutants=Pollutants(pm25=pm25, pm10=pm10, no2=20.0),
        observed_at=ref - timedelta(minutes=age_min),
        source="openaq",
        ingested_at=ref,
    )


def _daylight() -> DaylightWindow:
    sr = datetime(2026, 12, 20, 6, 30, tzinfo=IST).astimezone(timezone.utc)
    ss = datetime(2026, 12, 20, 17, 45, tzinfo=IST).astimezone(timezone.utc)
    return DaylightWindow(sunrise=sr, sunset=ss, source="open-meteo-sunrise-sunset", is_fallback=False)


def test_stale_observations_produce_insufficient_data():
    now = datetime.now(timezone.utc)
    g = _ground()
    # 6 hours old (> 360 min stale threshold)
    est = estimate_ground_conditions(g, [_obs("S1", 11.028, 77.027, 400, 20.0, 35.0, now)], reference_time=now)
    gd = evaluate_ground_suitability(est)
    assert gd.decision == GroundDecisionEnum.INSUFFICIENT_DATA
    assert gd.estimated_aqi is None  # Stale reading must NOT become a current AQI value

    plan = build_best_practice_plan(est, _daylight(), [], duration_hours=2, interval_minutes=30)
    assert plan.no_reliable_window is True
    assert plan.overall_recommendation == "INSUFFICIENT DATA"


def test_missing_historical_data_and_missing_weather():
    now = datetime.now(timezone.utc)
    g = _ground()
    est = estimate_ground_conditions(g, [_obs("S1", 11.028, 77.027, 15, 25.0, 45.0, now)], reference_time=now)
    hist = analyze_historical_patterns(est, [], reference_time=now)
    assert hist.total_observations == 0

    plan = build_best_practice_plan(est, _daylight(), [], historical_pattern=hist, duration_hours=2, interval_minutes=30)
    assert plan.best_window is not None
    assert plan.best_window.decision == GroundDecisionEnum.SUITABLE
    assert "unavailable" in plan.explanation_details["weather_influence"].lower()


def test_practice_durations_daylight_bounds_and_overlapping_windows():
    now = datetime.now(timezone.utc)
    g = _ground()
    dw = _daylight()
    est = estimate_ground_conditions(g, [_obs("S1", 11.028, 77.027, 10, 22.0, 40.0, now)], reference_time=now)

    for dur in (1, 2, 3):
        plan = build_best_practice_plan(est, dw, [], duration_hours=dur, interval_minutes=30)
        all_wins = [w for w in ([plan.best_window, plan.second_best_window] + plan.unsuitable_windows) if w is not None]
        assert len(all_wins) > 0
        for w in all_wins:
            assert w.duration_hours == dur
            assert w.start >= dw.sunrise
            assert w.end <= dw.sunset

    # Check overlapping 30-min intervals
    plan2 = build_best_practice_plan(est, dw, [], duration_hours=2, interval_minutes=30)
    assert plan2.best_window is not None and plan2.second_best_window is not None
    diff_min = abs((plan2.second_best_window.start - plan2.best_window.start).total_seconds()) / 60.0
    assert diff_min >= 30.0


def test_no_suitable_practice_window_recommends_postpone():
    now = datetime.now(timezone.utc)
    g = _ground()
    # Very unhealthy PM2.5 = 160 ug/m3
    est = estimate_ground_conditions(g, [_obs("S1", 11.028, 77.027, 10, 160.0, 280.0, now)], reference_time=now)
    gd = evaluate_ground_suitability(est)
    assert gd.decision == GroundDecisionEnum.POSTPONE

    plan = build_best_practice_plan(est, _daylight(), [], duration_hours=2, interval_minutes=30)
    assert plan.no_reliable_window is True
    assert plan.overall_recommendation == "POSTPONE"
    assert plan.best_window is None


def test_conflicting_stations_reduce_confidence():
    now = datetime.now(timezone.utc)
    g = _ground()
    obs = [
        _obs("S1", 11.028, 77.027, 10, 25.0, 45.0, now),
        _obs("S2", 11.031, 77.022, 12, 150.0, 240.0, now),
        _obs("S3", 11.024, 77.030, 15, 55.0, 95.0, now),
    ]
    est = estimate_ground_conditions(g, obs, reference_time=now)
    gd = evaluate_ground_suitability(est)
    assert est.station_disagreement_pct is not None and est.station_disagreement_pct > 25.0
    assert gd.decision in (GroundDecisionEnum.CAUTION, GroundDecisionEnum.POSTPONE)
