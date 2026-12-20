"""Open-Meteo Air Quality (Copernicus CAMS) live adapter — requires no API key."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from clear_air.config import get_settings
from clear_air.providers.base import AirQualityProvider, DiskCache, request_with_retry, utc_now
from clear_air.schemas import Observation, Pollutants, ProviderHealth, ProviderStatus, QualityFlags, Station

logger = logging.getLogger(__name__)

OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

# Real CPCB / Coimbatore reference coordinates queried against Open-Meteo CAMS when no physical API key is set
COIMBATORE_AQ_POINTS = [
    {
        "station_id": "cams-sidco-kurichi",
        "station_name": "SIDCO Kurichi Area (Open-Meteo CAMS)",
        "latitude": 10.9197,
        "longitude": 76.9597,
        "city": "Coimbatore",
    },
    {
        "station_id": "cams-peelamedu",
        "station_name": "Peelamedu / CIT Area (Open-Meteo CAMS)",
        "latitude": 11.0277,
        "longitude": 77.0274,
        "city": "Coimbatore",
    },
    {
        "station_id": "cams-central-coimbatore",
        "station_name": "Central Coimbatore (Open-Meteo CAMS)",
        "latitude": 11.0060,
        "longitude": 76.9701,
        "city": "Coimbatore",
    },
]


class OpenMeteoAQProvider(AirQualityProvider):
    """Fetches real-time hourly PM2.5, PM10, NO2, SO2, O3 from Open-Meteo Air Quality API."""

    name = "open-meteo-cams"

    def __init__(self, cache: Optional[DiskCache] = None):
        settings = get_settings()
        self.cache = cache or DiskCache(default_ttl_seconds=settings.cache_ttl_seconds)

    def fetch_observations(
        self,
        latitude: float,
        longitude: float,
        radius_km: float = 25.0,
        city: Optional[str] = "Coimbatore",
    ) -> Tuple[List[Station], List[Observation], ProviderHealth]:
        cache_key = f"open_meteo_aq:{latitude:.2f},{longitude:.2f}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            stations = [Station(**s) for s in cached.get("stations", [])]
            observations = [Observation(**o) for o in cached.get("observations", [])]
            health = ProviderHealth(**cached["health"])
            return stations, observations, health

        now = utc_now()
        stations: List[Station] = []
        observations: List[Observation] = []
        last_err: Optional[str] = None

        for pt in COIMBATORE_AQ_POINTS:
            stations.append(
                Station(
                    station_id=pt["station_id"],
                    station_name=pt["station_name"],
                    latitude=pt["latitude"],
                    longitude=pt["longitude"],
                    city=pt["city"],
                    source=self.name,
                    is_mock=False,
                )
            )
            try:
                resp = request_with_retry(
                    OPEN_METEO_AQ_URL,
                    params={
                        "latitude": pt["latitude"],
                        "longitude": pt["longitude"],
                        "current": "pm10,pm2_5,nitrogen_dioxide,sulphur_dioxide,ozone",
                        "timezone": "UTC",
                    },
                    timeout=12.0,
                    max_retries=2,
                )
                data = resp.json()
                curr = data.get("current") or {}
                t_str = curr.get("time")
                if not t_str:
                    continue
                if t_str.endswith("Z"):
                    t_str = t_str[:-1] + "+00:00"
                obs_dt = datetime.fromisoformat(t_str)
                if obs_dt.tzinfo is None:
                    obs_dt = obs_dt.replace(tzinfo=timezone.utc)

                pollutants = Pollutants(
                    pm25=curr.get("pm2_5"),
                    pm10=curr.get("pm10"),
                    no2=curr.get("nitrogen_dioxide"),
                    so2=curr.get("sulphur_dioxide"),
                    o3=curr.get("ozone"),
                )
                observations.append(
                    Observation(
                        station_id=pt["station_id"],
                        station_name=pt["station_name"],
                        latitude=pt["latitude"],
                        longitude=pt["longitude"],
                        pollutants=pollutants,
                        source_aqi=None,
                        observed_at=obs_dt.astimezone(timezone.utc),
                        source=self.name,
                        ingested_at=now,
                        quality_flags=QualityFlags(has_missing_pollutants=False),
                        is_mock=False,
                    )
                )
            except Exception as exc:
                last_err = str(exc)
                logger.warning("Open-Meteo AQ fetch failed for %s: %s", pt["station_id"], exc)

        status = ProviderStatus.SUCCESS if observations else ProviderStatus.SERVICE_UNAVAILABLE
        health = ProviderHealth(
            provider=self.name,
            status=status,
            http_status=200 if observations else None,
            last_success_at=now if observations else None,
            last_error=last_err if not observations else None,
            records_returned=len(observations),
            stations_returned=len(stations),
            observations_returned=len(observations),
        )
        if observations:
            self.cache.set(
                cache_key,
                {
                    "stations": [s.model_dump(mode="json") for s in stations],
                    "observations": [o.model_dump(mode="json") for o in observations],
                    "health": health.model_dump(mode="json"),
                },
            )
        return stations, observations, health
