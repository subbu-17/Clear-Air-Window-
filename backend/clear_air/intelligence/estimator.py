"""Ground-specific air-quality estimation from multiple weighted station assessments."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import List, Optional

from clear_air.config import Settings, get_settings
from clear_air.intelligence.aqi import categorize_cpcb_aqi, compute_cpcb_aqi
from clear_air.intelligence.station_scoring import assess_stations_for_ground
from clear_air.schemas import (
    ConfidenceLevel,
    DataClassification,
    FreshnessStatus,
    Ground,
    GroundEstimate,
    Observation,
    Pollutants,
    StationAssessment,
    WeatherSnapshot,
)


def _weighted_mean_and_std(values: List[tuple[float, float]]) -> tuple[Optional[float], Optional[float]]:
    """Compute weighted mean and weighted standard deviation from (value, weight) pairs."""
    if not values:
        return None, None
    total_w = sum(w for _, w in values)
    if total_w <= 0:
        return None, None
    mean = sum(v * w for v, w in values) / total_w
    if len(values) == 1:
        return round(mean, 2), None
    variance = sum(w * ((v - mean) ** 2) for v, w in values) / total_w
    return round(mean, 2), round(math.sqrt(max(0.0, variance)), 2)


def estimate_ground_conditions(
    ground: Ground,
    observations: List[Observation],
    *,
    weather: Optional[WeatherSnapshot] = None,
    history_by_station: Optional[dict] = None,
    reference_time: Optional[datetime] = None,
    radius_km: Optional[float] = None,
    settings: Optional[Settings] = None,
) -> GroundEstimate:
    """Estimate ground-level pollution conditions, uncertainty, and confidence."""
    cfg = settings or get_settings()
    ref_time = (reference_time or datetime.now(timezone.utc)).astimezone(timezone.utc)

    assessments = assess_stations_for_ground(
        ground,
        observations,
        history_by_station=history_by_station,
        reference_time=ref_time,
        radius_km=radius_km,
        settings=cfg,
    )

    if not assessments:
        return GroundEstimate(
            ground_id=ground.ground_id,
            ground_name=ground.name,
            evaluated_at=ref_time,
            classification=DataClassification.UNAVAILABLE,
            confidence_score=0.0,
            confidence_level=ConfidenceLevel.LOW,
            supporting_stations=0,
            fresh_stations=0,
            stale_stations=0,
            weather=weather,
            limitations=[
                f"No monitoring stations found within {radius_km or cfg.search_radius_km:.0f} km of {ground.name}."
            ],
            insufficient_evidence=True,
        )

    fresh_count = sum(1 for a in assessments if a.freshness == FreshnessStatus.FRESH)
    stale_count = sum(1 for a in assessments if a.freshness == FreshnessStatus.STALE)
    nearest = min(assessments, key=lambda a: a.distance_km)

    # Combine comparable pollutant concentrations using quality_score weights
    pm25_pairs = [
        (a.pollutants.pm25, max(a.quality_score, 0.01))
        for a in assessments
        if a.pollutants and a.pollutants.pm25 is not None
    ]
    pm10_pairs = [
        (a.pollutants.pm10, max(a.quality_score, 0.01))
        for a in assessments
        if a.pollutants and a.pollutants.pm10 is not None
    ]
    no2_pairs = [
        (a.pollutants.no2, max(a.quality_score, 0.01))
        for a in assessments
        if a.pollutants and a.pollutants.no2 is not None
    ]

    est_pm25, std_pm25 = _weighted_mean_and_std(pm25_pairs)
    est_pm10, std_pm10 = _weighted_mean_and_std(pm10_pairs)
    est_no2, _ = _weighted_mean_and_std(no2_pairs)

    est_pollutants = Pollutants(pm25=est_pm25, pm10=est_pm10, no2=est_no2)
    est_aqi, aqi_basis, aqi_limitations = compute_cpcb_aqi(est_pollutants)

    limitations = list(aqi_limitations)

    # Fallback to source-provided AQI only if pollutant concentration calculation is unavailable
    if est_aqi is None:
        source_aqis = [
            (a.source_aqi, max(a.quality_score, 0.01))
            for a in assessments
            if a.source_aqi is not None
        ]
        if source_aqis:
            est_aqi, _ = _weighted_mean_and_std(source_aqis)
            aqi_basis = "source_aqi_weighted_fallback"
            limitations.append(
                "Pollutant concentrations were unavailable; using weighted source-provided AQI with reduced confidence."
            )

    # Inter-station disagreement (%)
    disagreement_pct: Optional[float] = None
    if est_pm25 and est_pm25 > 0 and std_pm25 is not None:
        disagreement_pct = round((std_pm25 / est_pm25) * 100.0, 1)
    elif est_pm10 and est_pm10 > 0 and std_pm10 is not None:
        disagreement_pct = round((std_pm10 / est_pm10) * 100.0, 1)

    if disagreement_pct is not None and disagreement_pct > 25.0:
        limitations.append(
            f"Nearby stations show {disagreement_pct:.0f}% disagreement in particulate readings."
        )

    if fresh_count == 0:
        limitations.append("No fresh (< 60 min) station observations are available near this ground.")
    if nearest.distance_km > 10.0:
        limitations.append(
            f"Nearest station ({nearest.station_name}) is {nearest.distance_km:.1f} km away."
        )
    if any(a.anomaly_flagged for a in assessments):
        limitations.append("One or more supporting stations have an anomaly flag.")

    # Compute overall ground confidence score in [0, 1]
    top_quality = assessments[0].quality_score
    coverage_bonus = min(0.15, 0.05 * max(0, len(assessments) - 1))
    disagreement_penalty = 0.0
    if disagreement_pct is not None and disagreement_pct > 20.0:
        disagreement_penalty = min(0.25, (disagreement_pct - 20.0) / 100.0)

    confidence_score = round(
        max(0.0, min(1.0, top_quality + coverage_bonus - disagreement_penalty)), 3
    )

    if confidence_score >= 0.70 and fresh_count >= 1:
        conf_level = ConfidenceLevel.HIGH
    elif confidence_score >= 0.45:
        conf_level = ConfidenceLevel.MEDIUM
    else:
        conf_level = ConfidenceLevel.LOW

    insufficient = (
        est_aqi is None
        or confidence_score < cfg.min_confidence_for_caution
        or (fresh_count == 0 and stale_count == len(assessments) and assessments[0].age_minutes is not None and assessments[0].age_minutes > cfg.stale_threshold_minutes)
    )

    return GroundEstimate(
        ground_id=ground.ground_id,
        ground_name=ground.name,
        evaluated_at=ref_time,
        pm25=est_pm25,
        pm10=est_pm10,
        no2=est_no2,
        estimated_aqi=est_aqi,
        aqi_category=categorize_cpcb_aqi(est_aqi),
        aqi_basis=aqi_basis,
        classification=DataClassification.ESTIMATED_CONDITION
        if est_aqi is not None
        else DataClassification.UNAVAILABLE,
        confidence_score=confidence_score,
        confidence_level=conf_level,
        uncertainty_pm25=std_pm25,
        uncertainty_pm10=std_pm10,
        station_disagreement_pct=disagreement_pct,
        supporting_stations=len(assessments),
        fresh_stations=fresh_count,
        stale_stations=stale_count,
        nearest_station=nearest,
        nearby_stations=assessments,
        weather=weather,
        limitations=limitations,
        insufficient_evidence=insufficient,
        contains_mock_data=any(a.is_mock for a in assessments),
    )
