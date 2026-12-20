"""Air-quality data collection, normalization, validation, and deduplication pipeline."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from clear_air.config import Settings, get_settings
from clear_air.providers.base import AirQualityProvider, utc_now
from clear_air.providers.cpcb import CPCBProvider
from clear_air.providers.open_meteo_aq import OpenMeteoAQProvider
from clear_air.providers.openaq import OpenAQProvider
from clear_air.schemas import Observation, ProviderHealth, ProviderStatus, QualityFlags, Station

logger = logging.getLogger(__name__)

# Physical plausibility upper bounds (ug/m3; CO in mg/m3)
PLAUSIBILITY_BOUNDS = {
    "pm25": (0.0, 1000.0),
    "pm10": (0.0, 1500.0),
    "no2": (0.0, 1000.0),
    "so2": (0.0, 2000.0),
    "o3": (0.0, 1000.0),
    "co": (0.0, 50.0),
}


def validate_and_normalize_observation(
    obs: Observation,
    reference_time: Optional[datetime] = None,
) -> Observation:
    """Validate timestamps, flag implausible outliers, and preserve missing values as None."""
    ref = (reference_time or utc_now()).astimezone(timezone.utc)
    errors: List[str] = list(obs.quality_flags.validation_errors)
    outliers: List[str] = list(obs.quality_flags.outlier_flags)

    obs_dt = obs.observed_at
    if obs_dt.tzinfo is None:
        obs_dt = obs_dt.replace(tzinfo=timezone.utc)
    else:
        obs_dt = obs_dt.astimezone(timezone.utc)

    # Reject timestamps > 15 minutes in the future or older than 30 days
    if obs_dt > ref + timedelta(minutes=15):
        errors.append(f"Future timestamp rejected: {obs_dt.isoformat()}")
    if obs_dt < ref - timedelta(days=30):
        errors.append(f"Observation older than 30 days: {obs_dt.isoformat()}")

    missing = False
    for pol, (low, high) in PLAUSIBILITY_BOUNDS.items():
        val = getattr(obs.pollutants, pol, None)
        if val is None:
            if pol in ("pm25", "pm10", "no2"):
                missing = True
            continue
        if val < low or val > high:
            outliers.append(f"{pol}={val} outside plausible range [{low}, {high}]")

    # Check if all pollutants are missing
    if all(getattr(obs.pollutants, p, None) is None for p in PLAUSIBILITY_BOUNDS) and obs.source_aqi is None:
        errors.append("No valid pollutant or AQI values present.")

    flags = QualityFlags(
        is_duplicate=obs.quality_flags.is_duplicate,
        has_missing_pollutants=missing,
        validation_errors=errors,
        outlier_flags=outliers,
        anomaly_flagged=obs.quality_flags.anomaly_flagged or bool(outliers),
        anomaly_score=obs.quality_flags.anomaly_score,
        anomaly_reasons=obs.quality_flags.anomaly_reasons,
    )

    return obs.model_copy(
        update={
            "observed_at": obs_dt,
            "quality_flags": flags,
        }
    )


def deduplicate_observations(observations: List[Observation]) -> Tuple[List[Observation], int]:
    """Deduplicate observations by (station_id, observed_at_iso, source)."""
    seen: Dict[Tuple[str, str, str], Observation] = {}
    dup_count = 0
    for obs in observations:
        key = (obs.station_id, obs.observed_at.astimezone(timezone.utc).isoformat(), obs.source)
        if key in seen:
            dup_count += 1
            continue
        seen[key] = obs
    return list(seen.values()), dup_count


class DataCollectionPipeline:
    """Orchestrates air-quality providers, normalization, validation, and deduplication."""

    def __init__(
        self,
        providers: Optional[List[AirQualityProvider]] = None,
        settings: Optional[Settings] = None,
    ):
        self.settings = settings or get_settings()
        self.providers = providers if providers is not None else [
            OpenAQProvider(),
            CPCBProvider(),
            OpenMeteoAQProvider(),
        ]

    def collect(
        self,
        latitude: float,
        longitude: float,
        radius_km: Optional[float] = None,
        city: Optional[str] = None,
    ) -> Tuple[List[Station], List[Observation], List[ProviderHealth], int]:
        """Run all configured providers and return (stations, valid_observations, health_list, dup_count)."""
        rad = radius_km or self.settings.search_radius_km
        target_city = city or self.settings.default_city

        all_stations: Dict[str, Station] = {}
        raw_observations: List[Observation] = []
        health_reports: List[ProviderHealth] = []

        for provider in self.providers:
            try:
                sts, obs_list, health = provider.fetch_observations(
                    latitude=latitude,
                    longitude=longitude,
                    radius_km=rad,
                    city=target_city,
                )
                for st in sts:
                    all_stations[st.station_id] = st
                raw_observations.extend(obs_list)
                health_reports.append(health)
            except Exception as exc:
                logger.exception("Provider %s crashed: %s", provider.name, exc)
                health_reports.append(
                    ProviderHealth(
                        provider=provider.name,
                        status=ProviderStatus.SERVICE_UNAVAILABLE,
                        last_error=str(exc),
                    )
                )

        normalized = [validate_and_normalize_observation(o) for o in raw_observations]
        deduped, dup_count = deduplicate_observations(normalized)
        return list(all_stations.values()), deduped, health_reports, dup_count
