"""CPCB / data.gov.in Real-Time Air Quality API adapter with pagination, circuit breaker, and explicit statuses."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

from clear_air.config import get_settings
from clear_air.providers.base import (
    AirQualityProvider,
    CircuitBreaker,
    DiskCache,
    get_circuit_breaker,
    request_with_retry,
    sanitize_params,
    utc_now,
)
from clear_air.schemas import (
    Observation,
    Pollutants,
    ProviderHealth,
    ProviderStatus,
    QualityFlags,
    Station,
)

logger = logging.getLogger(__name__)

DATA_GOV_BASE = "https://api.data.gov.in/resource"
IST = timezone(timedelta(hours=5, minutes=30))

# api.data.gov.in WAF tarpits default python-requests User-Agent; send explicit client User-Agent.
CPCB_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ClearAirWindow/1.0",
    "Accept": "application/json",
}

CPCB_POLLUTANT_MAP = {
    "PM2.5": "pm25",
    "PM10": "pm10",
    "NO2": "no2",
    "SO2": "so2",
    "OZONE": "o3",
    "O3": "o3",
    "CO": "co",
}


class CPCBProvider(AirQualityProvider):
    """Fetches Indian CPCB monitoring station data via data.gov.in."""

    name = "cpcb"

    def __init__(
        self,
        api_key: Optional[str] = None,
        resource_id: Optional[str] = None,
        cache: Optional[DiskCache] = None,
        circuit_breaker: Optional[CircuitBreaker] = None,
        connect_timeout: float = 10.0,
        read_timeout: float = 45.0,
        page_size: int = 20,
        max_pages: int = 10,
    ):
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.cpcb_api_key
        self.resource_id = resource_id if resource_id is not None else settings.cpcb_resource_id
        self.cache = cache or DiskCache(default_ttl_seconds=settings.cache_ttl_seconds)
        self.circuit_breaker = circuit_breaker or get_circuit_breaker()
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self.page_size = page_size
        self.max_pages = max_pages

    def fetch_observations(
        self,
        latitude: float,
        longitude: float,
        radius_km: float = 25.0,
        city: Optional[str] = "Coimbatore",
    ) -> Tuple[List[Station], List[Observation], ProviderHealth]:
        if not self.api_key or not self.resource_id:
            return (
                [],
                [],
                ProviderHealth(
                    provider=self.name,
                    status=ProviderStatus.CONFIGURATION_ERROR,
                    last_error="CPCB_API_KEY or CPCB_RESOURCE_ID is not configured.",
                ),
            )

        target_city = (self.default_city_or(city)).strip()
        cache_key = f"cpcb:v2:{self.resource_id}:{target_city.lower() or 'all'}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            stations = [Station(**s) for s in cached.get("stations", [])]
            observations = [Observation(**o) for o in cached.get("observations", [])]
            health = ProviderHealth(**cached["health"])
            return stations, observations, health

        if self.circuit_breaker.is_open(self.name):
            rem = self.circuit_breaker.remaining_cooldown(self.name)
            return (
                [],
                [],
                ProviderHealth(
                    provider=self.name,
                    status=ProviderStatus.SERVICE_UNAVAILABLE,
                    last_error=f"Circuit breaker open for CPCB (retry in {rem:.0f}s).",
                ),
            )

        url = f"{DATA_GOV_BASE}/{self.resource_id}"
        all_records: List[Dict[str, Any]] = []
        offset = 0
        total_available: Optional[int] = None
        last_http_status: Optional[int] = None
        total_elapsed_ms = 0.0
        partial_error: Optional[str] = None

        for page in range(self.max_pages):
            params: Dict[str, Any] = {
                "api-key": self.api_key,
                "format": "json",
                "limit": self.page_size,
                "offset": offset,
            }
            if target_city:
                params["filters[city]"] = target_city

            safe_p = sanitize_params(params)
            t0 = time.perf_counter()
            try:
                resp = request_with_retry(
                    url,
                    headers=CPCB_HEADERS,
                    params=params,
                    timeout=(self.connect_timeout, self.read_timeout),
                    max_retries=3,
                    backoff_base=1.0,
                )
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                total_elapsed_ms += elapsed_ms
                last_http_status = resp.status_code
            except (requests.ConnectTimeout, requests.ReadTimeout) as exc:
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                self.circuit_breaker.record_failure(self.name)
                err_kind = "Connection timeout" if isinstance(exc, requests.ConnectTimeout) else "Read timeout"
                logger.error("CPCB %s params=%s after %.1fms: %s", err_kind, safe_p, elapsed_ms, exc)
                if all_records:
                    partial_error = f"{err_kind} on page {page + 1}: {exc}"
                    break
                return (
                    [],
                    [],
                    ProviderHealth(
                        provider=self.name,
                        status=ProviderStatus.TIMEOUT,
                        response_time_ms=elapsed_ms,
                        last_error=f"CPCB {err_kind} ({self.connect_timeout}s/{self.read_timeout}s): {exc}",
                    ),
                )
            except requests.HTTPError as exc:
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                code = exc.response.status_code if exc.response is not None else None
                logger.error("CPCB HTTP %s params=%s after %.1fms", code, safe_p, elapsed_ms)
                if code in (401, 403):
                    return (
                        [],
                        [],
                        ProviderHealth(
                            provider=self.name,
                            status=ProviderStatus.AUTHENTICATION_ERROR,
                            http_status=code,
                            response_time_ms=elapsed_ms,
                            last_error=f"CPCB authentication failed (HTTP {code}). Verify CPCB_API_KEY.",
                        ),
                    )
                if code == 429:
                    self.circuit_breaker.record_failure(self.name)
                    return (
                        [],
                        [],
                        ProviderHealth(
                            provider=self.name,
                            status=ProviderStatus.RATE_LIMITED,
                            http_status=429,
                            response_time_ms=elapsed_ms,
                            last_error="CPCB / data.gov.in rate limit exceeded (HTTP 429).",
                        ),
                    )
                self.circuit_breaker.record_failure(self.name)
                return (
                    [],
                    [],
                    ProviderHealth(
                        provider=self.name,
                        status=ProviderStatus.SERVICE_UNAVAILABLE,
                        http_status=code,
                        response_time_ms=elapsed_ms,
                        last_error=f"CPCB API HTTP {code or 'error'}: {exc}",
                    ),
                )
            except requests.RequestException as exc:
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                self.circuit_breaker.record_failure(self.name)
                logger.error("CPCB network error params=%s after %.1fms: %s", safe_p, elapsed_ms, exc)
                return (
                    [],
                    [],
                    ProviderHealth(
                        provider=self.name,
                        status=ProviderStatus.SERVICE_UNAVAILABLE,
                        response_time_ms=elapsed_ms,
                        last_error=f"CPCB network error: {exc}",
                    ),
                )

            # Parse & validate JSON schema
            try:
                payload = resp.json()
            except ValueError as exc:
                self.circuit_breaker.record_failure(self.name)
                return (
                    [],
                    [],
                    ProviderHealth(
                        provider=self.name,
                        status=ProviderStatus.SERVICE_UNAVAILABLE,
                        http_status=last_http_status,
                        response_time_ms=round(total_elapsed_ms, 1),
                        last_error=f"CPCB returned invalid JSON: {exc}",
                    ),
                )

            if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
                self.circuit_breaker.record_failure(self.name)
                return (
                    [],
                    [],
                    ProviderHealth(
                        provider=self.name,
                        status=ProviderStatus.SERVICE_UNAVAILABLE,
                        http_status=last_http_status,
                        response_time_ms=round(total_elapsed_ms, 1),
                        last_error="CPCB returned unexpected response schema (missing 'records' list).",
                    ),
                )

            records = payload["records"]
            if total_available is None and payload.get("total") is not None:
                try:
                    total_available = int(payload["total"])
                except (TypeError, ValueError):
                    total_available = None

            all_records.extend(records)
            if not records or len(records) < self.page_size:
                break
            offset += len(records)
            if total_available is not None and offset >= total_available:
                break

        self.circuit_breaker.record_success(self.name)
        now = utc_now()

        if not all_records:
            health = ProviderHealth(
                provider=self.name,
                status=ProviderStatus.EMPTY_DATASET,
                http_status=last_http_status,
                response_time_ms=round(total_elapsed_ms, 1),
                last_success_at=now,
                last_error=f"CPCB HTTP {last_http_status} returned 0 records for city='{target_city}'.",
                records_returned=0,
                stations_returned=0,
                observations_returned=0,
            )
            self.cache.set(cache_key, {"stations": [], "observations": [], "health": health.model_dump(mode="json")})
            return [], [], health

        stations, observations, skipped_records = self._parse_records(all_records, target_city, now)

        if not stations:
            health = ProviderHealth(
                provider=self.name,
                status=ProviderStatus.PARTIAL_DATA,
                http_status=last_http_status,
                response_time_ms=round(total_elapsed_ms, 1),
                last_success_at=now,
                last_error=f"Received {len(all_records)} CPCB records, but none had valid station coordinates.",
                records_returned=len(all_records),
                stations_returned=0,
                observations_returned=0,
            )
            return [], [], health

        status = (
            ProviderStatus.PARTIAL_DATA
            if (partial_error or skipped_records > 0 or len(observations) < len(stations))
            else ProviderStatus.SUCCESS
        )
        health = ProviderHealth(
            provider=self.name,
            status=status,
            http_status=last_http_status,
            response_time_ms=round(total_elapsed_ms, 1),
            last_success_at=now,
            last_error=partial_error,
            records_returned=len(all_records),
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
    def default_city_or(city: Optional[str]) -> str:
        return "Coimbatore" if city is None else city

    def _parse_records(
        self, records: List[Dict[str, Any]], target_city: str, now: datetime
    ) -> Tuple[List[Station], List[Observation], int]:
        grouped: Dict[str, Dict[str, Any]] = {}
        skipped = 0

        for rec in records:
            if not isinstance(rec, dict):
                skipped += 1
                continue
            st_name = (rec.get("station") or "").strip()
            lat_raw = rec.get("latitude")
            lon_raw = rec.get("longitude")
            if not st_name or lat_raw in (None, "", "NA") or lon_raw in (None, "", "NA"):
                skipped += 1
                continue
            try:
                lat = float(lat_raw)
                lon = float(lon_raw)
            except (TypeError, ValueError):
                skipped += 1
                continue

            if st_name not in grouped:
                grouped[st_name] = {
                    "station_name": st_name,
                    "latitude": lat,
                    "longitude": lon,
                    "city": rec.get("city") or target_city,
                    "pollutants": {},
                    "observed_at": None,
                }

            pol_id = (rec.get("pollutant_id") or "").upper().strip()
            mapped = CPCB_POLLUTANT_MAP.get(pol_id)
            avg_val = rec.get("avg_value") or rec.get("pollutant_avg")
            if mapped and avg_val not in (None, "", "NA", "null"):
                try:
                    val = float(avg_val)
                    if val >= 0:
                        grouped[st_name]["pollutants"][mapped] = val
                except (TypeError, ValueError):
                    pass

            last_update = rec.get("last_update")
            if last_update:
                ts = self._parse_cpcb_ts(str(last_update))
                if ts and (
                    grouped[st_name]["observed_at"] is None
                    or ts > grouped[st_name]["observed_at"]
                ):
                    grouped[st_name]["observed_at"] = ts

        stations: List[Station] = []
        observations: List[Observation] = []

        for idx, (st_name, item) in enumerate(grouped.items()):
            slug = "".join(c.lower() if c.isalnum() else "-" for c in st_name).strip("-")[:32]
            station_id = f"cpcb-{slug or idx}"
            stations.append(
                Station(
                    station_id=station_id,
                    station_name=st_name,
                    latitude=item["latitude"],
                    longitude=item["longitude"],
                    city=item["city"],
                    source=self.name,
                )
            )
            if item["pollutants"] and item["observed_at"]:
                pollutants = Pollutants(**item["pollutants"])
                missing = any(
                    getattr(pollutants, f) is None for f in ("pm25", "pm10", "no2")
                )
                observations.append(
                    Observation(
                        station_id=station_id,
                        station_name=st_name,
                        latitude=item["latitude"],
                        longitude=item["longitude"],
                        pollutants=pollutants,
                        source_aqi=None,
                        observed_at=item["observed_at"],
                        source=self.name,
                        ingested_at=now,
                        quality_flags=QualityFlags(has_missing_pollutants=missing),
                    )
                )

        return stations, observations, skipped

    @staticmethod
    def _parse_cpcb_ts(ts: str) -> Optional[datetime]:
        for fmt in ("%d-%m-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M"):
            try:
                dt = datetime.strptime(ts.strip(), fmt)
                return dt.replace(tzinfo=IST).astimezone(timezone.utc)
            except ValueError:
                continue
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            return dt.astimezone(timezone.utc)
        except Exception:
            return None
