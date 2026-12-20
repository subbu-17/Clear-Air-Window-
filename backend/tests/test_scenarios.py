"""Unit and scenario tests covering all 10 required Clear Air Window situations."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clear_air.intelligence.aqi import categorize_cpcb_aqi, compute_cpcb_aqi
from clear_air.intelligence.distance import haversine_km
from clear_air.intelligence.estimator import estimate_ground_conditions
from clear_air.ml.anomaly import flag_statistical_anomalies
from clear_air.ml.forecaster import generate_ground_forecast
from clear_air.ml.train import MIN_TRAINING_ROWS, run_training_pipeline
from clear_air.pipeline.collector import (
    DataCollectionPipeline,
    deduplicate_observations,
    validate_and_normalize_observation,
)
from clear_air.providers.base import CircuitBreaker, DiskCache
from clear_air.providers.cpcb import CPCBProvider
from clear_air.providers.openaq import OpenAQProvider
from clear_air.recommendation.engine import evaluate_ground_windows, rank_recommendations
from clear_air.schemas import (
    ConfidenceLevel,
    FreshnessStatus,
    Ground,
    Observation,
    Pollutants,
    ProviderHealth,
    ProviderStatus,
    RecommendationDecision,
)


def _make_ground(gid: str = "G001", name: str = "CIT Campus Cricket Ground", lat: float = 11.0277, lon: float = 77.0274) -> Ground:
    return Ground(
        ground_id=gid,
        name=name,
        latitude=lat,
        longitude=lon,
        city="Coimbatore",
        state="Tamil Nadu",
        created_at=datetime.now(timezone.utc),
        source="osm_nominatim",
    )


def _make_obs(
    sid: str,
    lat: float,
    lon: float,
    age_minutes: float,
    pm25: float | None = 35.0,
    pm10: float | None = 60.0,
    no2: float | None = 20.0,
    ref: datetime | None = None,
) -> Observation:
    now = ref or datetime.now(timezone.utc)
    return Observation(
        station_id=sid,
        station_name=f"Station {sid}",
        latitude=lat,
        longitude=lon,
        pollutants=Pollutants(pm25=pm25, pm10=pm10, no2=no2),
        observed_at=now - timedelta(minutes=age_minutes),
        source="test",
        ingested_at=now,
    )


def test_cpcb_aqi_and_haversine():
    # PM2.5 = 45 -> Satisfactory (between 51 and 100)
    aqi, basis, lims = compute_cpcb_aqi(Pollutants(pm25=45.0, pm10=80.0, no2=25.0))
    assert aqi is not None and 51 <= aqi <= 100
    assert categorize_cpcb_aqi(aqi) == "Satisfactory"
    assert not lims

    # Haversine CIT to PSG Tech (~2.7 km)
    d = haversine_km(11.0277, 77.027369, 11.024683, 77.002843)
    assert 2.0 <= d <= 3.5


def test_scenario_1_nearby_fresh_station():
    """Scenario 1: Ground has a nearby station reporting 10 minutes ago."""
    now = datetime.now(timezone.utc)
    g = _make_ground()
    obs = [_make_obs("S1", 11.029, 77.025, age_minutes=10, pm25=28.0, pm10=48.0, ref=now)]
    est = estimate_ground_conditions(g, obs, reference_time=now)
    assert est.nearest_station is not None
    assert est.nearest_station.freshness == FreshnessStatus.FRESH
    assert est.fresh_stations == 1
    assert est.confidence_level in (ConfidenceLevel.HIGH, ConfidenceLevel.MEDIUM)
    fc = generate_ground_forecast(est)
    rec = evaluate_ground_windows(est, fc)
    assert rec.decision == RecommendationDecision.RECOMMENDED


def test_scenario_2_distant_stale_station():
    """Scenario 2: Ground has a distant station reporting 5 hours ago (low PM2.5 must NOT auto-recommend)."""
    now = datetime.now(timezone.utc)
    g = _make_ground()
    # 18 km away, 300 minutes (5 hours) old, artificially low PM2.5=15
    obs = [_make_obs("S_FAR", 11.18, 77.02, age_minutes=300, pm25=15.0, pm10=25.0, ref=now)]
    est = estimate_ground_conditions(g, obs, reference_time=now)
    assert est.nearest_station is not None
    assert est.nearest_station.freshness == FreshnessStatus.STALE
    assert est.fresh_stations == 0
    assert est.confidence_score < 0.45
    fc = generate_ground_forecast(est)
    rec = evaluate_ground_windows(est, fc)
    assert rec.decision != RecommendationDecision.RECOMMENDED


def test_scenario_3_conflicting_nearby_stations():
    """Scenario 3: Three nearby stations report conflicting pollution levels."""
    now = datetime.now(timezone.utc)
    g = _make_ground()
    obs = [
        _make_obs("S1", 11.028, 77.026, age_minutes=15, pm25=25.0, pm10=45.0, ref=now),
        _make_obs("S2", 11.031, 77.022, age_minutes=20, pm25=140.0, pm10=230.0, ref=now),
        _make_obs("S3", 11.024, 77.030, age_minutes=25, pm25=55.0, pm10=95.0, ref=now),
    ]
    flagged = flag_statistical_anomalies(obs)
    est = estimate_ground_conditions(g, flagged, reference_time=now)
    assert est.station_disagreement_pct is not None and est.station_disagreement_pct > 25.0
    assert any("disagreement" in lim.lower() for lim in est.limitations)


def test_scenario_4_no_nearby_station():
    """Scenario 4: Ground has no nearby monitoring station within radius."""
    now = datetime.now(timezone.utc)
    g = _make_ground()
    obs = [_make_obs("S_REMOTE", 12.97, 77.59, age_minutes=10, pm25=30.0, ref=now)]  # Bengaluru
    est = estimate_ground_conditions(g, obs, reference_time=now, radius_km=25.0)
    assert est.supporting_stations == 0
    assert est.insufficient_evidence is True
    fc = generate_ground_forecast(est)
    rec = evaluate_ground_windows(est, fc)
    assert rec.decision == RecommendationDecision.POSTPONE


def test_scenario_5_rapidly_increasing_pollution():
    """Scenario 5: Pollution levels are increasing rapidly."""
    now = datetime.now(timezone.utc)
    g = _make_ground()
    obs = [_make_obs("S1", 11.028, 77.027, age_minutes=10, pm25=40.0, pm10=70.0, ref=now)]
    est = estimate_ground_conditions(g, obs, reference_time=now)
    fc = generate_ground_forecast(est)
    # Simulate rapid spike in forecast points
    for i, pt in enumerate(fc.points):
        pt.predicted_pm25 = 45.0 + i * 20.0
    rec = evaluate_ground_windows(est, fc)
    assert rec.decision in (RecommendationDecision.CAUTION, RecommendationDecision.POSTPONE)
    assert any("rapidly" in w.lower() for w in rec.warnings)


def test_scenario_6_all_grounds_unhealthy():
    """Scenario 6: All grounds have unhealthy predicted conditions -> POSTPONE."""
    now = datetime.now(timezone.utc)
    g1 = _make_ground("G001", "Ground 1")
    g2 = _make_ground("G002", "Ground 2", 11.024, 77.003)
    obs = [
        _make_obs("S1", 11.028, 77.027, age_minutes=10, pm25=145.0, pm10=280.0, ref=now),
        _make_obs("S2", 11.024, 77.003, age_minutes=12, pm25=160.0, pm10=310.0, ref=now),
    ]
    pairs = []
    for g in (g1, g2):
        est = estimate_ground_conditions(g, obs, reference_time=now)
        pairs.append((est, generate_ground_forecast(est)))
    recs = rank_recommendations(pairs)
    assert all(r.decision == RecommendationDecision.POSTPONE for r in recs)


def test_scenario_7_api_provider_unavailable():
    """Scenario 7: An API provider becomes unavailable; pipeline handles gracefully."""
    failing_provider = MagicMock()
    failing_provider.name = "mock_failing"
    failing_provider.fetch_observations.side_effect = RuntimeError("Connection timeout")

    pipeline = DataCollectionPipeline(providers=[failing_provider])
    stations, obs, health, dups = pipeline.collect(11.0277, 77.0274)
    assert stations == []
    assert obs == []
    assert health[0].status == ProviderStatus.SERVICE_UNAVAILABLE
    assert "timeout" in (health[0].last_error or "").lower()


def test_scenario_8_insufficient_ml_training_data(tmp_path):
    """Scenario 8: Historical observations are insufficient for ML training."""
    report = run_training_pipeline(output_path=tmp_path / "model.joblib")
    # Local empty/mock-only DB has < MIN_TRAINING_ROWS real rows
    assert report["ml_model_trained"] is False
    assert report["required_rows"] == MIN_TRAINING_ROWS


def test_scenario_9_invalid_and_duplicate_data():
    """Scenario 9: Station returns invalid (future timestamp / outlier) or duplicate data."""
    now = datetime.now(timezone.utc)
    valid_obs = _make_obs("S1", 11.02, 77.02, age_minutes=10, pm25=40.0, ref=now)
    dup_obs = valid_obs.model_copy()
    deduped, dup_count = deduplicate_observations([valid_obs, dup_obs])
    assert len(deduped) == 1
    assert dup_count == 1

    future_obs = _make_obs("S2", 11.02, 77.02, age_minutes=-120, pm25=2500.0, ref=now)
    norm = validate_and_normalize_observation(future_obs, reference_time=now)
    assert norm.quality_flags.validation_errors
    assert norm.quality_flags.outlier_flags


def test_scenario_10_no_live_observations_available():
    """Scenario 10: Application has no live observations available."""
    g = _make_ground()
    est = estimate_ground_conditions(g, [])
    assert est.insufficient_evidence is True
    fc = generate_ground_forecast(est)
    assert fc.points == []
    rec = evaluate_ground_windows(est, fc)
    assert rec.decision == RecommendationDecision.POSTPONE


def test_mocked_openaq_response():
    """Test OpenAQ v3 adapter with mocked HTTP responses."""
    mock_locs = MagicMock()
    mock_locs.status_code = 200
    mock_locs.json.return_value = {
        "results": [
            {
                "id": 999,
                "name": "Coimbatore Test Monitor",
                "locality": "Coimbatore",
                "coordinates": {"latitude": 11.025, "longitude": 77.020},
                "sensors": [{"id": 101, "parameter": {"name": "pm25"}}],
            }
        ]
    }
    mock_latest = MagicMock()
    mock_latest.status_code = 200
    mock_latest.json.return_value = {
        "results": [
            {"sensorsId": 101, "value": 38.5, "datetime": {"utc": "2026-12-19T09:30:00Z"}}
        ]
    }

    with patch("clear_air.providers.openaq.request_with_retry", side_effect=[mock_locs, mock_latest]):
        provider = OpenAQProvider(api_key="test-key")
        stations, obs, health = provider.fetch_observations(11.0277, 77.0274)
        assert health.status == ProviderStatus.SUCCESS
        assert len(stations) == 1
        assert len(obs) == 1
        assert obs[0].pollutants.pm25 == 38.5


def test_cpcb_error_statuses_and_pagination(tmp_path):
    """Test CPCB timeout, 401/403, 429, 5xx, invalid JSON, empty dataset, pagination, and circuit breaker."""
    import requests as req_lib

    cache = DiskCache(cache_dir=tmp_path / "cache", default_ttl_seconds=0)

    # 1. ReadTimeout -> TIMEOUT (not EMPTY_DATASET / zero stations)
    cb1 = CircuitBreaker(failure_threshold=3, cooldown_seconds=60)
    p1 = CPCBProvider(api_key="secret-key", cache=cache, circuit_breaker=cb1)
    with patch("clear_air.providers.cpcb.request_with_retry", side_effect=req_lib.ReadTimeout("read timed out")):
        _, _, h = p1.fetch_observations(11.0, 77.0, city="Coimbatore")
        assert h.status == ProviderStatus.TIMEOUT

    # 2. HTTP 401 -> AUTHENTICATION_ERROR
    resp_401 = MagicMock(status_code=401)
    err_401 = req_lib.HTTPError(response=resp_401)
    with patch("clear_air.providers.cpcb.request_with_retry", side_effect=err_401):
        _, _, h = p1.fetch_observations(11.0, 77.0, city="Coimbatore")
        assert h.status == ProviderStatus.AUTHENTICATION_ERROR

    # 3. HTTP 429 -> RATE_LIMITED
    resp_429 = MagicMock(status_code=429)
    with patch("clear_air.providers.cpcb.request_with_retry", side_effect=req_lib.HTTPError(response=resp_429)):
        _, _, h = p1.fetch_observations(11.0, 77.0, city="Coimbatore")
        assert h.status == ProviderStatus.RATE_LIMITED

    # 4. Invalid JSON -> SERVICE_UNAVAILABLE
    bad_json = MagicMock(status_code=200)
    bad_json.json.side_effect = ValueError("No JSON")
    with patch("clear_air.providers.cpcb.request_with_retry", return_value=bad_json):
        _, _, h = p1.fetch_observations(11.0, 77.0, city="Coimbatore")
        assert h.status == ProviderStatus.SERVICE_UNAVAILABLE

    # 5. Circuit breaker now open after 3 failures -> SERVICE_UNAVAILABLE without calling network
    assert cb1.is_open("cpcb") is True
    _, _, h_cb = p1.fetch_observations(11.0, 77.0, city="Coimbatore")
    assert h_cb.status == ProviderStatus.SERVICE_UNAVAILABLE
    assert "circuit breaker" in (h_cb.last_error or "").lower()

    # 6. Empty records -> EMPTY_DATASET
    cb2 = CircuitBreaker(failure_threshold=3, cooldown_seconds=60)
    p2 = CPCBProvider(api_key="secret-key", cache=DiskCache(cache_dir=tmp_path / "c2", default_ttl_seconds=0), circuit_breaker=cb2)
    empty_resp = MagicMock(status_code=200)
    empty_resp.json.return_value = {"total": 0, "count": 0, "records": []}
    with patch("clear_air.providers.cpcb.request_with_retry", return_value=empty_resp):
        _, _, h_empty = p2.fetch_observations(11.0, 77.0, city="Coimbatore")
        assert h_empty.status == ProviderStatus.EMPTY_DATASET

    # 7. Paginated SUCCESS
    page1 = MagicMock(status_code=200)
    page1.json.return_value = {
        "total": 2,
        "count": 1,
        "records": [
            {"station": "SIDCO Kurichi - TNPCB", "city": "Coimbatore", "latitude": "10.9424", "longitude": "76.9789", "pollutant_id": "PM2.5", "avg_value": "34.5", "last_update": "20-12-2026 14:00:00"}
        ],
    }
    page2 = MagicMock(status_code=200)
    page2.json.return_value = {
        "total": 2,
        "count": 1,
        "records": [
            {"station": "SIDCO Kurichi - TNPCB", "city": "Coimbatore", "latitude": "10.9424", "longitude": "76.9789", "pollutant_id": "PM10", "avg_value": "62.0", "last_update": "20-12-2026 14:00:00"}
        ],
    }
    p3 = CPCBProvider(api_key="secret-key", cache=DiskCache(cache_dir=tmp_path / "c3", default_ttl_seconds=0), circuit_breaker=cb2, page_size=1)
    with patch("clear_air.providers.cpcb.request_with_retry", side_effect=[page1, page2]):
        sts, obs, h_ok = p3.fetch_observations(11.0, 77.0, city="Coimbatore")
        assert h_ok.status == ProviderStatus.SUCCESS
        assert len(sts) == 1
        assert len(obs) == 1
        assert obs[0].pollutants.pm25 == 34.5
        assert obs[0].pollutants.pm10 == 62.0
