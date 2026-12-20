"""Historical hourly pollution pattern analysis (Feature 3)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import numpy as np

from clear_air.schemas import (
    GroundEstimate,
    HistoricalPatternSummary,
    HourlyHistoricalStat,
    Observation,
)

IST = timezone(timedelta(hours=5, minutes=30))


def _quantiles(vals: List[float]) -> tuple[Optional[float], Optional[float], Optional[float], Optional[float]]:
    if not vals:
        return None, None, None, None
    arr = np.array(vals, dtype=float)
    return (
        round(float(np.percentile(arr, 25)), 2),
        round(float(np.median(arr)), 2),
        round(float(np.percentile(arr, 75)), 2),
        round(float(np.mean(arr)), 2),
    )


def analyze_historical_patterns(
    estimate: GroundEstimate,
    historical_observations: List[Observation],
    *,
    reference_time: Optional[datetime] = None,
) -> HistoricalPatternSummary:
    """Analyze actual historical hourly PM2.5/PM10 distributions for nearby stations.

    Never fabricates observations. Compares current ground estimate against historical
    hourly expectations and flags contradictions.
    """
    ref_utc = (reference_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
    ref_ist = ref_utc.astimezone(IST)

    nearby_ids = {s.station_id for s in estimate.nearby_stations}
    relevant = [
        o
        for o in historical_observations
        if (not nearby_ids or o.station_id in nearby_ids)
        and not o.quality_flags.validation_errors
        and not o.is_mock
    ]

    if not relevant:
        return HistoricalPatternSummary(
            station_id=estimate.nearest_station.station_id if estimate.nearest_station else None,
            station_name=estimate.nearest_station.station_name if estimate.nearest_station else None,
            total_observations=0,
            notes=[
                "Insufficient historical observations in store to compute hourly distributions; "
                "relying on current observations and meteorological dispersion."
            ],
        )

    by_hour_pm25: Dict[int, List[float]] = defaultdict(list)
    by_hour_pm10: Dict[int, List[float]] = defaultdict(list)
    timestamps: List[datetime] = []

    for obs in relevant:
        dt_utc = obs.observed_at.astimezone(timezone.utc)
        timestamps.append(dt_utc)
        hr_ist = dt_utc.astimezone(IST).hour
        if obs.pollutants.pm25 is not None:
            by_hour_pm25[hr_ist].append(obs.pollutants.pm25)
        if obs.pollutants.pm10 is not None:
            by_hour_pm10[hr_ist].append(obs.pollutants.pm10)

    hourly_stats: List[HourlyHistoricalStat] = []
    for hr in range(6, 19):  # 6 AM to 6 PM local daylight hours
        v25 = by_hour_pm25.get(hr, [])
        v10 = by_hour_pm10.get(hr, [])
        p25_25, med_25, p75_25, mean_25 = _quantiles(v25)
        p25_10, med_10, p75_10, mean_10 = _quantiles(v10)
        hourly_stats.append(
            HourlyHistoricalStat(
                hour_local=hr,
                count=max(len(v25), len(v10)),
                pm25_p25=p25_25,
                pm25_median=med_25,
                pm25_p75=p75_25,
                pm25_mean=mean_25,
                pm10_p25=p25_10,
                pm10_median=med_10,
                pm10_p75=p75_10,
                pm10_mean=mean_10,
            )
        )

    notes: List[str] = []
    deviation_pct: Optional[float] = None
    contradicts = False

    curr_stat = next((h for h in hourly_stats if h.hour_local == ref_ist.hour), None)
    if estimate.pm25 is not None and curr_stat and curr_stat.pm25_median is not None and curr_stat.count >= 2:
        med = curr_stat.pm25_median
        deviation_pct = round(((estimate.pm25 - med) / max(med, 5.0)) * 100.0, 1)
        if abs(deviation_pct) >= 40.0 and abs(estimate.pm25 - med) >= 15.0:
            contradicts = True
            direction = "above" if deviation_pct > 0 else "below"
            notes.append(
                f"Current PM2.5 ({estimate.pm25:.1f} µg/m³) is {abs(deviation_pct):.0f}% {direction} "
                f"the historical median ({med:.1f} µg/m³) for {ref_ist.hour:02d}:00 IST; confidence reduced."
            )
        else:
            notes.append(
                f"Current PM2.5 ({estimate.pm25:.1f} µg/m³) aligns with historical median "
                f"({med:.1f} µg/m³) for {ref_ist.hour:02d}:00 IST."
            )
    elif len(relevant) < 12:
        notes.append(
            f"Only {len(relevant)} historical observation(s) available; hourly distributions will sharpen as EventBridge collects more data."
        )

    return HistoricalPatternSummary(
        station_id=estimate.nearest_station.station_id if estimate.nearest_station else None,
        station_name=estimate.nearest_station.station_name if estimate.nearest_station else None,
        date_range_start=min(timestamps) if timestamps else None,
        date_range_end=max(timestamps) if timestamps else None,
        total_observations=len(relevant),
        hourly_stats=hourly_stats,
        current_vs_historical_deviation_pct=deviation_pct,
        contradicts_history=contradicts,
        notes=notes,
    )
