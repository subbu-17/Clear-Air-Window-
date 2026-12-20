"""Feature 2 & 5: Daylight Best Practice Time prediction with overlapping windows & full-session ranking."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from clear_air.config import Settings, get_settings
from clear_air.intelligence.aqi import categorize_cpcb_aqi, compute_cpcb_aqi
from clear_air.ml.forecaster import _load_bundle
from clear_air.ml.features import make_inference_feature_row
from clear_air.schemas import (
    BestPracticeTimePlan,
    CandidatePracticeWindow,
    ConfidenceLevel,
    DataClassification,
    DaylightWindow,
    FreshnessStatus,
    GroundDecisionEnum,
    GroundEstimate,
    HistoricalPatternSummary,
    HourlyDaylightPoint,
    Pollutants,
    WeatherSnapshot,
)

IST = timezone(timedelta(hours=5, minutes=30))


def _classify_slot(
    aqi: Optional[float],
    pm25: Optional[float],
    confidence_score: float,
    cfg: Settings,
) -> GroundDecisionEnum:
    if aqi is None or confidence_score < cfg.min_confidence_for_caution:
        return GroundDecisionEnum.INSUFFICIENT_DATA
    if aqi > cfg.postpone_aqi_threshold or (pm25 is not None and pm25 > cfg.postpone_pm25_threshold):
        return GroundDecisionEnum.POSTPONE
    if aqi > cfg.caution_aqi_threshold or confidence_score < cfg.min_confidence_for_recommend:
        return GroundDecisionEnum.CAUTION
    return GroundDecisionEnum.SUITABLE


def build_best_practice_plan(
    estimate: GroundEstimate,
    daylight: DaylightWindow,
    hourly_weather: List[WeatherSnapshot],
    historical_pattern: Optional[HistoricalPatternSummary] = None,
    *,
    duration_hours: int = 2,
    interval_minutes: int = 30,
    settings: Optional[Settings] = None,
) -> BestPracticeTimePlan:
    """Evaluate daylight hours and rank overlapping candidate practice windows."""
    cfg = settings or get_settings()
    dur_h = max(1, min(3, int(duration_hours)))
    step_min = 30 if interval_minutes <= 30 else 60

    sr_ist = daylight.sunrise.astimezone(IST)
    ss_ist = daylight.sunset.astimezone(IST)

    # Check if we have usable current evidence (never use stale readings as current)
    nearest = estimate.nearest_station
    is_stale_only = bool(
        estimate.fresh_stations == 0
        and nearest is not None
        and nearest.freshness == FreshnessStatus.STALE
    )
    has_usable_evidence = (
        estimate.supporting_stations > 0
        and estimate.pm25 is not None
        and not is_stale_only
        and estimate.confidence_score >= cfg.min_confidence_for_caution
    )

    # Adjust confidence if current observations contradict historical hourly patterns
    effective_conf = estimate.confidence_score
    if historical_pattern and historical_pattern.contradicts_history:
        effective_conf = round(max(0.15, effective_conf - 0.15), 3)

    conf_level = (
        ConfidenceLevel.HIGH
        if effective_conf >= 0.70 and estimate.fresh_stations >= 1
        else ConfidenceLevel.MEDIUM
        if effective_conf >= 0.45
        else ConfidenceLevel.LOW
    )

    # Check if a trained ML bundle exists
    bundle = _load_bundle(str(cfg.resolve_path(cfg.model_path)))
    ml_trained = bool(bundle and bundle.get("targets"))

    # Index hourly weather by local IST hour
    wx_by_hour: Dict[int, WeatherSnapshot] = {}
    for w in hourly_weather:
        wx_by_hour[w.observed_at.astimezone(IST).hour] = w

    # Index historical hourly medians by local IST hour
    hist_by_hour = {}
    if historical_pattern:
        for hs in historical_pattern.hourly_stats:
            hist_by_hour[hs.hour_local] = hs

    # Build hourly timeline covering daylight hours (e.g., 6..18 IST)
    start_hr = max(0, sr_ist.hour)
    end_hr = min(23, ss_ist.hour)
    hourly_timeline: List[HourlyDaylightPoint] = []
    pm25_by_hour: Dict[int, float] = {}
    pm10_by_hour: Dict[int, float] = {}
    aqi_by_hour: Dict[int, float] = {}
    cls_by_hour: Dict[int, DataClassification] = {}

    base_pm25 = estimate.pm25
    base_pm10 = estimate.pm10
    curr_ist_hr = datetime.now(IST).hour
    curr_hist = hist_by_hour.get(curr_ist_hr)

    pm25_seq = [base_pm25] if base_pm25 is not None else []
    pm10_seq = [base_pm10] if base_pm10 is not None else []

    for hr in range(start_hr, end_hr + 1):
        slot_dt_utc = sr_ist.replace(hour=hr, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        if not has_usable_evidence:
            hourly_timeline.append(
                HourlyDaylightPoint(
                    time=slot_dt_utc,
                    hour_local=hr,
                    decision=GroundDecisionEnum.INSUFFICIENT_DATA,
                    classification=DataClassification.UNAVAILABLE,
                )
            )
            continue

        wx = wx_by_hour.get(hr) or estimate.weather
        temp = wx.temperature_c if wx and wx.temperature_c is not None else 25.0
        rh = wx.relative_humidity_pct if wx and wx.relative_humidity_pct is not None else 60.0
        wind = wx.wind_speed_kmh if wx and wx.wind_speed_kmh is not None else 8.0

        pred_pm25: Optional[float] = None
        pred_pm10: Optional[float] = None
        classification = DataClassification.ESTIMATED_CONDITION

        if ml_trained and pm25_seq and "pm25" in bundle["targets"]:
            X = make_inference_feature_row(pm25_seq, slot_dt_utc.hour, slot_dt_utc.weekday(), temp, rh, wind)
            pred_pm25 = max(0.0, round(float(bundle["targets"]["pm25"]["model"].predict(X)[0]), 2))
            classification = DataClassification.MODEL_PREDICTION
        elif base_pm25 is not None:
            hs = hist_by_hour.get(hr)
            if hs and hs.pm25_median is not None and curr_hist and curr_hist.pm25_median and curr_hist.pm25_median > 0:
                # Adapt recent observation using historical diurnal ratio
                ratio = max(0.6, min(1.6, hs.pm25_median / curr_hist.pm25_median))
                wind_adj = max(0.88, min(1.10, 1.0 - (wind - 8.0) * 0.01))
                pred_pm25 = round(base_pm25 * ratio * wind_adj, 2)
                classification = DataClassification.HISTORICAL_PATTERN_ESTIMATE
            else:
                wind_adj = max(0.85, min(1.12, 1.0 - (wind - 8.0) * 0.012))
                pred_pm25 = round(base_pm25 * wind_adj, 2)

        if ml_trained and pm10_seq and "pm10" in bundle["targets"]:
            X10 = make_inference_feature_row(pm10_seq, slot_dt_utc.hour, slot_dt_utc.weekday(), temp, rh, wind)
            pred_pm10 = max(0.0, round(float(bundle["targets"]["pm10"]["model"].predict(X10)[0]), 2))
        elif base_pm10 is not None:
            hs = hist_by_hour.get(hr)
            if hs and hs.pm10_median is not None and curr_hist and curr_hist.pm10_median and curr_hist.pm10_median > 0:
                ratio10 = max(0.6, min(1.6, hs.pm10_median / curr_hist.pm10_median))
                wind_adj = max(0.88, min(1.10, 1.0 - (wind - 8.0) * 0.01))
                pred_pm10 = round(base_pm10 * ratio10 * wind_adj, 2)
            else:
                wind_adj = max(0.85, min(1.12, 1.0 - (wind - 8.0) * 0.012))
                pred_pm10 = round(base_pm10 * wind_adj, 2)

        if pred_pm25 is not None:
            pm25_seq.append(pred_pm25)
            pm25_by_hour[hr] = pred_pm25
        if pred_pm10 is not None:
            pm10_seq.append(pred_pm10)
            pm10_by_hour[hr] = pred_pm10

        pred_aqi, _, _ = compute_cpcb_aqi(Pollutants(pm25=pred_pm25, pm10=pred_pm10))
        if pred_aqi is not None:
            aqi_by_hour[hr] = pred_aqi
        cls_by_hour[hr] = classification

        hourly_timeline.append(
            HourlyDaylightPoint(
                time=slot_dt_utc,
                hour_local=hr,
                predicted_pm25=pred_pm25,
                predicted_pm10=pred_pm10,
                predicted_aqi=pred_aqi,
                aqi_category=categorize_cpcb_aqi(pred_aqi),
                decision=_classify_slot(pred_aqi, pred_pm25, effective_conf, cfg),
                classification=classification,
            )
        )

    # Generate overlapping candidate windows within [sunrise, sunset]
    candidates: List[CandidatePracticeWindow] = []
    # Align first start to sunrise (rounded up to nearest interval if needed)
    cursor = sr_ist.replace(second=0, microsecond=0)
    if cursor.minute not in (0, 30):
        if cursor.minute < 30:
            cursor = cursor.replace(minute=30)
        else:
            cursor = (cursor + timedelta(hours=1)).replace(minute=0)

    dur_delta = timedelta(hours=dur_h)
    step_delta = timedelta(minutes=step_min)

    while cursor + dur_delta <= ss_ist:
        win_end = cursor + dur_delta
        if not has_usable_evidence:
            candidates.append(
                CandidatePracticeWindow(
                    start=cursor.astimezone(timezone.utc),
                    end=win_end.astimezone(timezone.utc),
                    duration_hours=dur_h,
                    confidence_score=effective_conf,
                    confidence_level=ConfidenceLevel.LOW,
                    data_availability="Insufficient or stale station evidence",
                    decision=GroundDecisionEnum.INSUFFICIENT_DATA,
                    classification=DataClassification.UNAVAILABLE,
                    ranking_score=0.0,
                    explanation="Insufficient fresh station evidence to evaluate this daylight window.",
                )
            )
            cursor += step_delta
            continue

        # Aggregate across ALL hours spanned by [cursor, win_end)
        spanned_hours = sorted({h for h in range(cursor.hour, min(24, (win_end - timedelta(minutes=1)).hour + 1))})
        aqis = [aqi_by_hour[h] for h in spanned_hours if h in aqi_by_hour]
        p25s = [pm25_by_hour[h] for h in spanned_hours if h in pm25_by_hour]
        p10s = [pm10_by_hour[h] for h in spanned_hours if h in pm10_by_hour]

        if not aqis:
            cursor += step_delta
            continue

        mean_aqi = round(sum(aqis) / len(aqis), 1)
        peak_aqi = max(aqis)
        mean_pm25 = round(sum(p25s) / len(p25s), 2) if p25s else None
        peak_pm25 = max(p25s) if p25s else None
        mean_pm10 = round(sum(p10s) / len(p10s), 2) if p10s else None

        # Trend over session
        if len(p25s) >= 2:
            delta = p25s[-1] - p25s[0]
            trend = "Rising" if delta > 4.0 else ("Improving" if delta < -4.0 else "Stable")
        else:
            trend = "Stable"

        # Entire-session decision uses PEAK as well as MEAN so a bad 2nd hour downgrades the window
        slot_dec = _classify_slot(
            max(mean_aqi, peak_aqi * 0.95),
            max(mean_pm25 or 0.0, (peak_pm25 or 0.0) * 0.95) if mean_pm25 is not None else None,
            effective_conf,
            cfg,
        )

        # Rank by full-session mean AQI, peak AQI penalty, and confidence
        effective_aqi = 0.65 * mean_aqi + 0.35 * peak_aqi
        aqi_component = max(0.0, min(100.0, 100.0 - (effective_aqi / 3.0)))
        rank_score = round(0.70 * aqi_component + 0.30 * (effective_conf * 100.0), 2)
        if slot_dec == GroundDecisionEnum.POSTPONE:
            rank_score = min(rank_score, 25.0)

        cls_used = cls_by_hour.get(spanned_hours[0], DataClassification.ESTIMATED_CONDITION)
        explanation = (
            f"Session mean AQI {mean_aqi:.0f} (peak {peak_aqi:.0f}, {categorize_cpcb_aqi(mean_aqi)}), "
            f"PM2.5 {mean_pm25 or '—'} µg/m³, trend {trend.lower()}, confidence {round(effective_conf * 100)}%."
        )

        candidates.append(
            CandidatePracticeWindow(
                start=cursor.astimezone(timezone.utc),
                end=win_end.astimezone(timezone.utc),
                duration_hours=dur_h,
                predicted_aqi=mean_aqi,
                aqi_category=categorize_cpcb_aqi(mean_aqi),
                predicted_pm25=mean_pm25,
                predicted_pm10=mean_pm10,
                expected_trend=trend,
                confidence_score=effective_conf,
                confidence_level=conf_level,
                data_availability=f"{estimate.fresh_stations} fresh / {estimate.supporting_stations} total station(s)",
                decision=slot_dec,
                classification=cls_used,
                ranking_score=rank_score,
                explanation=explanation,
            )
        )
        cursor += step_delta

    viable = [c for c in candidates if c.decision in (GroundDecisionEnum.SUITABLE, GroundDecisionEnum.CAUTION)]
    viable.sort(key=lambda c: (0 if c.decision == GroundDecisionEnum.SUITABLE else 1, -c.ranking_score))

    unsuitable = [c for c in candidates if c.decision in (GroundDecisionEnum.POSTPONE, GroundDecisionEnum.INSUFFICIENT_DATA)]
    best_win = viable[0] if len(viable) >= 1 else None
    second_win = viable[1] if len(viable) >= 2 else None
    no_reliable = best_win is None

    overall = (
        best_win.decision.value
        if best_win is not None
        else (GroundDecisionEnum.INSUFFICIENT_DATA.value if not has_usable_evidence else GroundDecisionEnum.POSTPONE.value)
    )

    explanation_details = {
        "contributing_stations": [
            {
                "station_name": s.station_name,
                "distance_km": s.distance_km,
                "freshness": s.freshness.value,
                "age_minutes": s.age_minutes,
                "source": s.source,
            }
            for s in estimate.nearby_stations
        ],
        "weather_influence": (
            f"Temp {estimate.weather.temperature_c}°C, RH {estimate.weather.relative_humidity_pct}%, "
            f"Wind {estimate.weather.wind_speed_kmh} km/h ({estimate.weather.source})"
            if estimate.weather
            else "Weather forecast unavailable"
        ),
        "historical_support": historical_pattern.notes if historical_pattern else [],
        "uncertainty_notes": estimate.limitations,
        "ml_model_trained": ml_trained,
    }

    return BestPracticeTimePlan(
        ground_id=estimate.ground_id,
        ground_name=estimate.ground_name,
        daylight=daylight,
        duration_hours=dur_h,
        interval_minutes=step_min,
        hourly_timeline=hourly_timeline,
        best_window=best_win,
        second_best_window=second_win,
        unsuitable_windows=unsuitable,
        no_reliable_window=no_reliable,
        overall_recommendation=overall,
        historical_pattern=historical_pattern,
        explanation_details=explanation_details,
    )
