"""OpenAQ v3 API adapter."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from clear_air.config import get_settings
from clear_air.providers.base import AirQualityProvider, DiskCache, request_with_retry, utc_now
from clear_air.schemas import Observation, Pollutants, ProviderHealth, ProviderStatus, QualityFlags, Station

logger = logging.getLogger(__name__)

OPENAQ_BASE_URL = "https://api.openaq.org/v3"

PARAM_MAP = {
    "pm25": "pm25",
    "pm2.5": "pm25",
    "pm10": "pm10",
    "no2": "no2",
    "so2": "so2",
    "o3": "o3",
    "co": "co",
}


class OpenAQProvider(AirQualityProvider):
    """Fetches station metadata and latest pollutant measurements from OpenAQ v3."""

    name = "openaq"

    def __init__(self, api_key: Optional[str] = None, cache: Optional[DiskCache] = None):
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.openaq_api_key
        self.cache = cache or DiskCache(default_ttl_seconds=settings.cache_ttl_seconds)

    def fetch_observations(
        self,
        latitude: float,
        longitude: float,
        radius_km: float = 25.0,
        city: Optional[str] = None,
    ) -> Tuple[List[Station], List[Observation], ProviderHealth]:
        if not self.api_key:
            return (
                [],
                [],
                ProviderHealth(
                    provider=self.name,
                    status=ProviderStatus.CONFIGURATION_ERROR,
                    last_error="OPENAQ_API_KEY is not set; skipping live OpenAQ query.",
                ),
            )

        radius_m = int(min(max(radius_km, 1.0), 25.0) * 1000)
        cache_key = f"openaq:{latitude:.3f},{longitude:.3f}:{radius_m}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            stations = [Station(**s) for s in cached.get("stations", [])]
            observations = [Observation(**o) for o in cached.get("observations", [])]
            health = ProviderHealth(**cached["health"])
            return stations, observations, health

        headers = {"X-API-Key": self.api_key, "Accept": "application/json"}
        try:
            loc_resp = request_with_retry(
                f"{OPENAQ_BASE_URL}/locations",
                headers=headers,
                params={
                    "coordinates": f"{latitude:.4f},{longitude:.4f}",
                    "radius": radius_m,
                    "limit": 50,
                },
                timeout=15.0,
                max_retries=2,
            )
            locations = (loc_resp.json() or {}).get("results", [])
        except Exception as exc:
            logger.warning("OpenAQ locations fetch failed: %s", exc)
            return (
                [],
                [],
                ProviderHealth(
                    provider=self.name,
                    status=ProviderStatus.SERVICE_UNAVAILABLE,
                    last_error=f"OpenAQ API error: {exc}",
                ),
            )

        stations: List[Station] = []
        observations: List[Observation] = []
        now = utc_now()

        for loc in locations:
            loc_id = loc.get("id")
            coords = loc.get("coordinates") or {}
            lat = coords.get("latitude")
            lon = coords.get("longitude")
            if loc_id is None or lat is None or lon is None:
                continue

            station_id = f"openaq-{loc_id}"
            station_name = loc.get("name") or f"OpenAQ Station {loc_id}"
            stations.append(
                Station(
                    station_id=station_id,
                    station_name=station_name,
                    latitude=float(lat),
                    longitude=float(lon),
                    city=loc.get("locality") or city,
                    source=self.name,
                )
            )

            # Build sensor id -> parameter name map from location sensors
            sensor_param: Dict[int, str] = {}
            for sensor in loc.get("sensors") or []:
                sid = sensor.get("id")
                pname = ((sensor.get("parameter") or {}).get("name") or "").lower()
                if sid is not None and pname in PARAM_MAP:
                    sensor_param[int(sid)] = PARAM_MAP[pname]

            try:
                latest_resp = request_with_retry(
                    f"{OPENAQ_BASE_URL}/locations/{loc_id}/latest",
                    headers=headers,
                    timeout=12.0,
                    max_retries=2,
                )
                latest_results = (latest_resp.json() or {}).get("results", [])
            except Exception as exc:
                logger.debug("OpenAQ latest failed for %s: %s", loc_id, exc)
                continue

            pollutant_vals: Dict[str, Optional[float]] = {}
            latest_ts: Optional[datetime] = None
            for item in latest_results:
                sid = item.get("sensorsId")
                val = item.get("value")
                dt_str = ((item.get("datetime") or {}).get("utc"))
                if sid is None or val is None or int(sid) not in sensor_param:
                    continue
                try:
                    num_val = float(val)
                except (TypeError, ValueError):
                    continue
                if num_val < 0:
                    continue
                key = sensor_param[int(sid)]
                pollutant_vals[key] = num_val
                if dt_str:
                    parsed = self._parse_ts(dt_str)
                    if parsed and (latest_ts is None or parsed > latest_ts):
                        latest_ts = parsed

            if pollutant_vals and latest_ts:
                pollutants = Pollutants(**pollutant_vals)
                missing = any(
                    getattr(pollutants, f) is None for f in ("pm25", "pm10", "no2")
                )
                observations.append(
                    Observation(
                        station_id=station_id,
                        station_name=station_name,
                        latitude=float(lat),
                        longitude=float(lon),
                        pollutants=pollutants,
                        source_aqi=None,
                        observed_at=latest_ts,
                        source=self.name,
                        ingested_at=now,
                        quality_flags=QualityFlags(has_missing_pollutants=missing),
                    )
                )

        health = ProviderHealth(
            provider=self.name,
            status=ProviderStatus.SUCCESS if observations else ProviderStatus.EMPTY_DATASET,
            http_status=200,
            last_success_at=now,
            records_returned=len(observations),
            stations_returned=len(stations),
            observations_returned=len(observations),
        )
        self.cache.set(
            cache_key,
            {
                "stations": [s.model_dump(mode="json") for s in stations],
                "observations": [o.model_dump(mode="json") for o in observations],
                "health": health.model_dump(mode="json"),
            },
        )
        return stations, observations, health

    @staticmethod
    def _parse_ts(ts: str) -> Optional[datetime]:
        try:
            if ts.endswith("Z"):
                ts = ts[:-1] + "+00:00"
            dt = datetime.fromisoformat(ts)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            return None
