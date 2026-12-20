"""Feature 1: Dedicated Ground Suitability Decision (independent of future time-window predictions)."""

from __future__ import annotations

from typing import List, Optional

from clear_air.config import Settings, get_settings
from clear_air.schemas import (
    ConfidenceLevel,
    FreshnessStatus,
    GroundDecisionEnum,
    GroundEstimate,
    GroundSuitabilityDecision,
)


def evaluate_ground_suitability(
    estimate: GroundEstimate,
    *,
    settings: Optional[Settings] = None,
) -> GroundSuitabilityDecision:
    """Determine current Ground Suitability Decision: SUITABLE, CAUTION, POSTPONE, or INSUFFICIENT DATA.

    Never treats stale observations, timeouts, or missing values as reliable current conditions.
    """
    cfg = settings or get_settings()
    reasons: List[str] = []
    warnings: List[str] = list(estimate.limitations)
    nearest = estimate.nearest_station
    freshness = nearest.freshness if nearest else FreshnessStatus.UNAVAILABLE

    # 1. Insufficient Data Gate (no stations, all stale, or missing AQI)
    if (
        estimate.supporting_stations == 0
        or estimate.estimated_aqi is None
        or (estimate.fresh_stations == 0 and freshness == FreshnessStatus.STALE)
        or estimate.confidence_score < cfg.min_confidence_for_caution
    ):
        if estimate.supporting_stations == 0:
            reasons.append("No monitoring stations reported within the configured search radius.")
        elif estimate.fresh_stations == 0 and freshness == FreshnessStatus.STALE:
            reasons.append(
                f"Nearest station ({nearest.station_name if nearest else 'Unknown'}) is STALE "
                f"({nearest.age_minutes:.0f} min old); stale readings are never used as current ground conditions."
            )
        else:
            reasons.append(
                f"Confidence ({estimate.confidence_score:.2f}) is below the minimum threshold ({cfg.min_confidence_for_caution:.2f})."
            )

        return GroundSuitabilityDecision(
            ground_id=estimate.ground_id,
            ground_name=estimate.ground_name,
            decision=GroundDecisionEnum.INSUFFICIENT_DATA,
            estimated_aqi=None if (estimate.fresh_stations == 0 and freshness == FreshnessStatus.STALE) else estimate.estimated_aqi,
            aqi_category="Unavailable" if (estimate.fresh_stations == 0 and freshness == FreshnessStatus.STALE) else (estimate.aqi_category or "Unavailable"),
            pm25=None if (estimate.fresh_stations == 0 and freshness == FreshnessStatus.STALE) else estimate.pm25,
            pm10=None if (estimate.fresh_stations == 0 and freshness == FreshnessStatus.STALE) else estimate.pm10,
            nearest_station_name=nearest.station_name if nearest else None,
            nearest_station_distance_km=nearest.distance_km if nearest else None,
            last_observation_at=nearest.observed_at if nearest else None,
            stations_considered=estimate.supporting_stations,
            fresh_stations=estimate.fresh_stations,
            freshness=freshness,
            confidence_score=estimate.confidence_score,
            confidence_level=ConfidenceLevel.LOW,
            classification=estimate.classification,
            reasons=reasons,
            warnings=warnings,
        )

    # 2. Health & Confidence Decision
    aqi = estimate.estimated_aqi
    if aqi > cfg.postpone_aqi_threshold or (estimate.pm25 is not None and estimate.pm25 > cfg.postpone_pm25_threshold):
        decision = GroundDecisionEnum.POSTPONE
        reasons.append(
            f"Current estimated AQI ({aqi:.0f}, {estimate.aqi_category}) exceeds outdoor practice limit ({cfg.postpone_aqi_threshold:.0f})."
        )
    elif (
        aqi > cfg.caution_aqi_threshold
        or estimate.confidence_score < cfg.min_confidence_for_recommend
        or estimate.fresh_stations == 0
    ):
        decision = GroundDecisionEnum.CAUTION
        if aqi > cfg.caution_aqi_threshold:
            reasons.append(
                f"Current estimated AQI ({aqi:.0f}, {estimate.aqi_category}) is in CPCB Moderate range; limit high-exertion drills."
            )
        if estimate.confidence_score < cfg.min_confidence_for_recommend or estimate.fresh_stations == 0:
            reasons.append(
                f"Evidence confidence is {estimate.confidence_level.value} ({estimate.confidence_score:.2f}) with {estimate.fresh_stations} fresh station(s)."
            )
    else:
        decision = GroundDecisionEnum.SUITABLE
        reasons.append(
            f"Current estimated AQI ({aqi:.0f}, {estimate.aqi_category}) is within Satisfactory/Good CPCB limits with {estimate.confidence_level.value} confidence."
        )

    if nearest:
        reasons.append(
            f"Anchored by {nearest.station_name} ({nearest.distance_km:.1f} km away, {nearest.freshness.value}, {nearest.age_minutes:.0f} min old)."
        )

    return GroundSuitabilityDecision(
        ground_id=estimate.ground_id,
        ground_name=estimate.ground_name,
        decision=decision,
        estimated_aqi=estimate.estimated_aqi,
        aqi_category=estimate.aqi_category or "Unavailable",
        pm25=estimate.pm25,
        pm10=estimate.pm10,
        nearest_station_name=nearest.station_name if nearest else None,
        nearest_station_distance_km=nearest.distance_km if nearest else None,
        last_observation_at=nearest.observed_at if nearest else None,
        stations_considered=estimate.supporting_stations,
        fresh_stations=estimate.fresh_stations,
        freshness=freshness,
        confidence_score=estimate.confidence_score,
        confidence_level=estimate.confidence_level,
        classification=estimate.classification,
        reasons=reasons,
        warnings=warnings,
    )
