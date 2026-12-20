"""Explainable, confidence-aware cricket practice recommendation engine."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from clear_air.config import Settings, get_settings
from clear_air.intelligence.aqi import categorize_cpcb_aqi
from clear_air.schemas import (
    ConfidenceLevel,
    ForecastPoint,
    GroundEstimate,
    GroundForecast,
    PracticeRecommendation,
    RecommendationDecision,
    TimeWindow,
)


def _detect_rapid_increase(points: List[ForecastPoint], current_pm25: Optional[float]) -> Optional[float]:
    """Return % increase over horizon if PM2.5 is rising rapidly (> 25% and > 15 ug/m3)."""
    if current_pm25 is None or current_pm25 <= 0 or not points:
        return None
    pm25_vals = [p.predicted_pm25 for p in points if p.predicted_pm25 is not None]
    if not pm25_vals:
        return None
    peak = max(pm25_vals)
    delta = peak - current_pm25
    pct = (delta / max(current_pm25, 10.0)) * 100.0
    if pct >= 25.0 and delta >= 15.0:
        return round(pct, 1)
    return None


def evaluate_ground_windows(
    estimate: GroundEstimate,
    forecast: GroundForecast,
    *,
    settings: Optional[Settings] = None,
) -> PracticeRecommendation:
    """Select and score the best practice window for a ground with safety & confidence guardrails."""
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    reasons: List[str] = []
    warnings: List[str] = list(estimate.limitations)

    # Default window if no forecast points exist
    default_start = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    default_end = default_start + timedelta(hours=2)

    if estimate.insufficient_evidence or estimate.estimated_aqi is None:
        reasons.append(
            "Insufficient or unreliable air-quality evidence near this ground; conservative fallback requires postponement."
        )
        return PracticeRecommendation(
            recommendation_id=f"rec-{uuid.uuid4().hex[:10]}",
            ground_id=estimate.ground_id,
            ground_name=estimate.ground_name,
            recommended_window=TimeWindow(start=default_start, end=default_end),
            estimated_conditions={
                "pm25": estimate.pm25,
                "pm10": estimate.pm10,
                "estimated_aqi": estimate.estimated_aqi,
                "aqi_category": estimate.aqi_category,
                "supporting_stations": estimate.supporting_stations,
            },
            confidence=estimate.confidence_level,
            confidence_score=estimate.confidence_score,
            ranking_score=0.0,
            reasons=reasons,
            warnings=warnings,
            decision=RecommendationDecision.POSTPONE,
            created_at=now,
        )

    # Evaluate 2-hour sliding windows across forecast points (or single current window if empty)
    candidates: List[Tuple[float, TimeWindow, float, Optional[float], Optional[float]]] = []
    pts = forecast.points
    if len(pts) >= 2:
        for i in range(len(pts) - 1):
            p1, p2 = pts[i], pts[i + 1]
            aqis = [a for a in (p1.predicted_aqi, p2.predicted_aqi) if a is not None]
            pm25s = [p for p in (p1.predicted_pm25, p2.predicted_pm25) if p is not None]
            pm10s = [p for p in (p1.predicted_pm10, p2.predicted_pm10) if p is not None]
            avg_aqi = sum(aqis) / len(aqis) if aqis else estimate.estimated_aqi
            avg_pm25 = sum(pm25s) / len(pm25s) if pm25s else estimate.pm25
            avg_pm10 = sum(pm10s) / len(pm10s) if pm10s else estimate.pm10
            win = TimeWindow(
                start=p1.target_time,
                end=p2.target_time + timedelta(hours=1),
            )
            # Window score balances air quality (65%) and data confidence (35%)
            aqi_score = max(0.0, min(100.0, 100.0 - (avg_aqi / 3.0)))
            conf_score_100 = estimate.confidence_score * 100.0
            win_score = round(0.65 * aqi_score + 0.35 * conf_score_100, 2)
            candidates.append((win_score, win, avg_aqi, avg_pm25, avg_pm10))
    else:
        aqi_score = max(0.0, min(100.0, 100.0 - (estimate.estimated_aqi / 3.0)))
        win_score = round(0.65 * aqi_score + 0.35 * (estimate.confidence_score * 100.0), 2)
        candidates.append((win_score, TimeWindow(start=default_start, end=default_end), estimate.estimated_aqi, estimate.pm25, estimate.pm10))

    best_score, best_win, win_aqi, win_pm25, win_pm10 = max(candidates, key=lambda c: c[0])
    rapid_pct = _detect_rapid_increase(pts, estimate.pm25)

    # Safety & decision rules
    decision = RecommendationDecision.RECOMMENDED
    if (
        win_aqi > cfg.postpone_aqi_threshold
        or (win_pm25 is not None and win_pm25 > cfg.postpone_pm25_threshold)
        or estimate.confidence_score < cfg.min_confidence_for_caution
    ):
        decision = RecommendationDecision.POSTPONE
        if win_aqi > cfg.postpone_aqi_threshold or (win_pm25 is not None and win_pm25 > cfg.postpone_pm25_threshold):
            reasons.append(
                f"Predicted AQI ({win_aqi:.0f}, {categorize_cpcb_aqi(win_aqi)}) exceeds configured outdoor practice limit ({cfg.postpone_aqi_threshold:.0f})."
            )
        if estimate.confidence_score < cfg.min_confidence_for_caution:
            reasons.append(
                f"Data confidence ({estimate.confidence_score:.2f}) is below minimum threshold ({cfg.min_confidence_for_caution:.2f})."
            )
    elif (
        win_aqi > cfg.caution_aqi_threshold
        or estimate.confidence_score < cfg.min_confidence_for_recommend
        or estimate.fresh_stations == 0
        or rapid_pct is not None
    ):
        decision = RecommendationDecision.CAUTION
        if win_aqi > cfg.caution_aqi_threshold:
            reasons.append(
                f"Predicted AQI ({win_aqi:.0f}, {categorize_cpcb_aqi(win_aqi)}) is in CPCB Moderate range; limit high-exertion drills."
            )
        if estimate.confidence_score < cfg.min_confidence_for_recommend or estimate.fresh_stations == 0:
            reasons.append(
                f"Evidence confidence is {estimate.confidence_level.value} ({estimate.confidence_score:.2f}) with {estimate.fresh_stations} fresh station(s)."
            )
    else:
        reasons.append(
            f"Predicted AQI ({win_aqi:.0f}, {categorize_cpcb_aqi(win_aqi)}) is within Satisfactory/Good CPCB range with {estimate.confidence_level.value} confidence."
        )

    if rapid_pct is not None:
        warnings.append(
            f"Pollution is projected to rise rapidly (+{rapid_pct:.0f}% over the next few hours); monitor updates closely."
        )
        best_score = round(max(0.0, best_score - 10.0), 2)

    if estimate.weather and estimate.weather.wind_speed_kmh is not None and estimate.weather.wind_speed_kmh < 5.0:
        warnings.append(
            f"Low wind speed ({estimate.weather.wind_speed_kmh:.1f} km/h) may trap winter smog near ground level."
        )

    if estimate.nearest_station:
        reasons.append(
            f"Nearest station: {estimate.nearest_station.station_name} ({estimate.nearest_station.distance_km:.1f} km away, "
            f"{estimate.nearest_station.freshness.value}, {estimate.nearest_station.age_minutes:.0f} min old)."
        )

    if decision != RecommendationDecision.POSTPONE:
        warnings.append(
            "Outdoor aerobic exertion increases respiratory intake; no outdoor session during winter smog is guaranteed risk-free."
        )

    return PracticeRecommendation(
        recommendation_id=f"rec-{uuid.uuid4().hex[:10]}",
        ground_id=estimate.ground_id,
        ground_name=estimate.ground_name,
        recommended_window=best_win,
        estimated_conditions={
            "pm25": round(win_pm25, 2) if win_pm25 is not None else None,
            "pm10": round(win_pm10, 2) if win_pm10 is not None else None,
            "estimated_aqi": round(win_aqi, 1),
            "aqi_category": categorize_cpcb_aqi(win_aqi),
            "supporting_stations": estimate.supporting_stations,
            "fresh_stations": estimate.fresh_stations,
            "nearest_station_km": estimate.nearest_station.distance_km if estimate.nearest_station else None,
        },
        confidence=estimate.confidence_level,
        confidence_score=estimate.confidence_score,
        ranking_score=best_score if decision != RecommendationDecision.POSTPONE else min(best_score, 25.0),
        reasons=reasons,
        warnings=warnings,
        decision=decision,
        created_at=now,
    )


def rank_recommendations(
    pairs: List[Tuple[GroundEstimate, GroundForecast]],
    *,
    settings: Optional[Settings] = None,
) -> List[PracticeRecommendation]:
    """Evaluate and rank all grounds from best-supported to postpone."""
    recs = [evaluate_ground_windows(est, fc, settings=settings) for est, fc in pairs]
    order = {
        RecommendationDecision.RECOMMENDED: 0,
        RecommendationDecision.CAUTION: 1,
        RecommendationDecision.POSTPONE: 2,
    }
    recs.sort(key=lambda r: (order[r.decision], -r.ranking_score, -r.confidence_score))
    return recs
