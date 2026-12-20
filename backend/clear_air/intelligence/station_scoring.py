"""Station-to-ground intelligence: freshness, reliability, agreement, completeness, and quality scoring.

Note: The weighting strategy is an explicit, configurable engineering heuristic
designed for sports practice decision support. It is NOT claimed to be a
clinically or epidemiologically validated environmental index.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Dict, List, Optional

from clear_air.config import Settings, get_settings
from clear_air.intelligence.aqi import compute_cpcb_aqi
from clear_air.intelligence.distance import haversine_km
from clear_air.schemas import (
    DataClassification,
    FreshnessStatus,
    Ground,
    Observation,
    StationAssessment,
)


def classify_freshness(age_minutes: Optional[float], settings: Optional[Settings] = None) -> FreshnessStatus:
    """Classify observation freshness into Fresh, Aging, Stale, or Unavailable."""
    if age_minutes is None or age_minutes < 0:
        return FreshnessStatus.UNAVAILABLE
    cfg = settings or get_settings()
    if age_minutes <= cfg.fresh_threshold_minutes:
        return FreshnessStatus.FRESH
    if age_minutes <= cfg.aging_threshold_minutes:
        return FreshnessStatus.AGING
    if age_minutes <= cfg.stale_threshold_minutes:
        return FreshnessStatus.STALE
    return FreshnessStatus.STALE


def score_distance(distance_km: float, max_radius_km: float) -> float:
    """Exponentially decay score with distance; 0 km -> 1.0, beyond radius -> ~0.05."""
    if distance_km <= 0:
        return 1.0
    scale = max(max_radius_km / 2.5, 2.0)
    return round(max(0.0, min(1.0, math.exp(-distance_km / scale))), 4)


def score_freshness(age_minutes: Optional[float], settings: Optional[Settings] = None) -> float:
    """Score observation freshness in [0, 1]."""
    if age_minutes is None or age_minutes < 0:
        return 0.0
    cfg = settings or get_settings()
    if age_minutes <= cfg.fresh_threshold_minutes:
        return round(1.0 - 0.15 * (age_minutes / max(cfg.fresh_threshold_minutes, 1)), 4)
    if age_minutes <= cfg.aging_threshold_minutes:
        span = max(cfg.aging_threshold_minutes - cfg.fresh_threshold_minutes, 1)
        frac = (age_minutes - cfg.fresh_threshold_minutes) / span
        return round(0.85 - 0.40 * frac, 4)
    if age_minutes <= cfg.stale_threshold_minutes:
        span = max(cfg.stale_threshold_minutes - cfg.aging_threshold_minutes, 1)
        frac = (age_minutes - cfg.aging_threshold_minutes) / span
        return round(0.45 - 0.35 * frac, 4)
    # Very stale (> stale_threshold_minutes): decays toward 0.02
    excess = age_minutes - cfg.stale_threshold_minutes
    return round(max(0.02, 0.10 * math.exp(-excess / 240.0)), 4)


def score_completeness(obs: Observation) -> float:
    """Score completeness of key pollutants (PM2.5, PM10, NO2, SO2, O3)."""
    weights = {"pm25": 0.40, "pm10": 0.30, "no2": 0.15, "so2": 0.075, "o3": 0.075}
    total = 0.0
    for pol, w in weights.items():
        if getattr(obs.pollutants, pol, None) is not None:
            total += w
    return round(min(1.0, total), 4)


def estimate_historical_reliability(
    station_history: Optional[List[Observation]],
    reference_time: datetime,
) -> float:
    """Estimate station reporting reliability from historical observations when available.

    Returns 0.5 (neutral prior) if insufficient historical observations (< 4) exist.
    """
    if not station_history or len(station_history) < 4:
        return 0.5

    valid_count = sum(
        1
        for o in station_history
        if not o.quality_flags.validation_errors
        and (o.pollutants.pm25 is not None or o.pollutants.pm10 is not None)
    )
    validity_ratio = valid_count / len(station_history)

    # Penalize if many observations are anomaly-flagged
    anomaly_count = sum(1 for o in station_history if o.quality_flags.anomaly_flagged)
    anomaly_penalty = 0.25 * (anomaly_count / len(station_history))

    # Recency coverage in last 24h
    recent_24h = sum(
        1
        for o in station_history
        if (reference_time - o.observed_at.astimezone(timezone.utc)).total_seconds() <= 86400
    )
    cadence_score = min(1.0, recent_24h / 12.0)  # >= 12 obs/day (~2h cadence) -> 1.0

    score = 0.5 * validity_ratio + 0.5 * cadence_score - anomaly_penalty
    return round(max(0.1, min(1.0, score)), 4)


def assess_stations_for_ground(
    ground: Ground,
    observations: List[Observation],
    *,
    history_by_station: Optional[Dict[str, List[Observation]]] = None,
    reference_time: Optional[datetime] = None,
    radius_km: Optional[float] = None,
    settings: Optional[Settings] = None,
) -> List[StationAssessment]:
    """Discover nearby stations within radius and compute explicit quality scores."""
    cfg = settings or get_settings()
    ref_time = (reference_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
    max_radius = radius_km if radius_km is not None else cfg.search_radius_km

    # Keep latest valid observation per station
    latest_by_station: Dict[str, Observation] = {}
    for obs in observations:
        if obs.quality_flags.validation_errors:
            continue
        prev = latest_by_station.get(obs.station_id)
        if prev is None or obs.observed_at > prev.observed_at:
            latest_by_station[obs.station_id] = obs

    # Filter by Haversine distance
    candidates: List[tuple[float, Observation]] = []
    for obs in latest_by_station.values():
        dist = haversine_km(ground.latitude, ground.longitude, obs.latitude, obs.longitude)
        if dist <= max_radius:
            candidates.append((dist, obs))

    # Compute peer median PM2.5 / PM10 for inter-station agreement scoring
    peer_pm25 = [o.pollutants.pm25 for _, o in candidates if o.pollutants.pm25 is not None]
    peer_pm10 = [o.pollutants.pm10 for _, o in candidates if o.pollutants.pm10 is not None]
    med_pm25 = sorted(peer_pm25)[len(peer_pm25) // 2] if len(peer_pm25) >= 2 else None
    med_pm10 = sorted(peer_pm10)[len(peer_pm10) // 2] if len(peer_pm10) >= 2 else None

    assessments: List[StationAssessment] = []
    for dist, obs in candidates:
        obs_dt = obs.observed_at.astimezone(timezone.utc)
        age_min = round(max(0.0, (ref_time - obs_dt).total_seconds() / 60.0), 1)
        freshness = classify_freshness(age_min, cfg)

        s_dist = score_distance(dist, max_radius)
        s_fresh = score_freshness(age_min, cfg)
        s_comp = score_completeness(obs)
        s_rel = estimate_historical_reliability(
            (history_by_station or {}).get(obs.station_id), ref_time
        )

        # Agreement score against peer median
        s_agree = 0.7  # neutral when only 1 station
        if len(candidates) >= 2:
            diffs: List[float] = []
            if med_pm25 and med_pm25 > 0 and obs.pollutants.pm25 is not None:
                diffs.append(abs(obs.pollutants.pm25 - med_pm25) / max(med_pm25, 10.0))
            if med_pm10 and med_pm10 > 0 and obs.pollutants.pm10 is not None:
                diffs.append(abs(obs.pollutants.pm10 - med_pm10) / max(med_pm10, 15.0))
            if diffs:
                rel_diff = sum(diffs) / len(diffs)
                s_agree = round(max(0.1, min(1.0, math.exp(-rel_diff))), 4)

        raw_quality = (
            cfg.weight_distance * s_dist
            + cfg.weight_freshness * s_fresh
            + cfg.weight_reliability * s_rel
            + cfg.weight_agreement * s_agree
            + cfg.weight_completeness * s_comp
        )
        if obs.quality_flags.anomaly_flagged:
            raw_quality *= 0.65

        quality_score = round(max(0.0, min(1.0, raw_quality)), 4)
        computed_aqi, _, _ = compute_cpcb_aqi(obs.pollutants)

        assessments.append(
            StationAssessment(
                station_id=obs.station_id,
                station_name=obs.station_name,
                latitude=obs.latitude,
                longitude=obs.longitude,
                source=obs.source,
                distance_km=dist,
                age_minutes=age_min,
                freshness=freshness,
                observed_at=obs_dt,
                pollutants=obs.pollutants,
                source_aqi=obs.source_aqi,
                computed_aqi=computed_aqi,
                quality_score=quality_score,
                score_breakdown={
                    "distance": s_dist,
                    "freshness": s_fresh,
                    "reliability": s_rel,
                    "agreement": s_agree,
                    "completeness": s_comp,
                },
                anomaly_flagged=obs.quality_flags.anomaly_flagged,
                is_mock=obs.is_mock,
                classification=DataClassification.DIRECT_OBSERVATION,
            )
        )

    assessments.sort(key=lambda a: (-a.quality_score, a.distance_km))
    return assessments
