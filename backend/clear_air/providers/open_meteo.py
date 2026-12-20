"""Open-Meteo weather observations and hourly forecast adapter."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from clear_air.config import get_settings
from clear_air.providers.base import DiskCache, request_with_retry
from clear_air.schemas import DaylightWindow, WeatherSnapshot

IST = timezone(timedelta(hours=5, minutes=30))

logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


class OpenMeteoProvider:
    """Fetches current and hourly forecast weather from Open-Meteo (no API key required)."""

    def __init__(self, cache: Optional[DiskCache] = None):
        settings = get_settings()
        self.cache = cache or DiskCache(default_ttl_seconds=settings.cache_ttl_seconds)

    def fetch_weather(
        self,
        latitude: float,
        longitude: float,
        forecast_hours: int = 12,
    ) -> Tuple[Optional[WeatherSnapshot], List[WeatherSnapshot], Optional[str]]:
        """Return (current_weather, hourly_forecasts, error_message)."""
        cache_key = f"open_meteo:{latitude:.3f},{longitude:.3f}:{forecast_hours}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            current = WeatherSnapshot(**cached["current"]) if cached.get("current") else None
            hourly = [WeatherSnapshot(**h) for h in cached.get("hourly", [])]
            return current, hourly, None

        params = {
            "latitude": round(latitude, 4),
            "longitude": round(longitude, 4),
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m",
            "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m",
            "forecast_hours": max(1, min(forecast_hours, 48)),
            "timezone": "UTC",
        }

        try:
            resp = request_with_retry(OPEN_METEO_URL, params=params, timeout=12.0, max_retries=3)
            data = resp.json()
        except Exception as exc:
            logger.warning("Open-Meteo fetch failed: %s", exc)
            return None, [], str(exc)

        current_snap: Optional[WeatherSnapshot] = None
        curr = data.get("current") or {}
        if curr.get("time"):
            try:
                obs_dt = self._parse_iso(curr["time"])
                current_snap = WeatherSnapshot(
                    latitude=latitude,
                    longitude=longitude,
                    observed_at=obs_dt,
                    temperature_c=curr.get("temperature_2m"),
                    relative_humidity_pct=curr.get("relative_humidity_2m"),
                    wind_speed_kmh=curr.get("wind_speed_10m"),
                    wind_direction_deg=curr.get("wind_direction_10m"),
                    source="open-meteo",
                    is_forecast=False,
                )
            except Exception as exc:
                logger.debug("Failed to parse Open-Meteo current block: %s", exc)

        hourly_snaps: List[WeatherSnapshot] = []
        hourly = data.get("hourly") or {}
        times = hourly.get("time") or []
        temps = hourly.get("temperature_2m") or []
        hums = hourly.get("relative_humidity_2m") or []
        winds = hourly.get("wind_speed_10m") or []
        wdirs = hourly.get("wind_direction_10m") or []

        for idx, t_str in enumerate(times[:forecast_hours]):
            try:
                dt = self._parse_iso(t_str)
                hourly_snaps.append(
                    WeatherSnapshot(
                        latitude=latitude,
                        longitude=longitude,
                        observed_at=dt,
                        temperature_c=temps[idx] if idx < len(temps) else None,
                        relative_humidity_pct=hums[idx] if idx < len(hums) else None,
                        wind_speed_kmh=winds[idx] if idx < len(winds) else None,
                        wind_direction_deg=wdirs[idx] if idx < len(wdirs) else None,
                        source="open-meteo",
                        is_forecast=True,
                    )
                )
            except Exception:
                continue

        self.cache.set(
            cache_key,
            {
                "current": current_snap.model_dump(mode="json") if current_snap else None,
                "hourly": [h.model_dump(mode="json") for h in hourly_snaps],
            },
        )
        return current_snap, hourly_snaps, None

    def fetch_daylight_bounds(
        self,
        latitude: float,
        longitude: float,
        reference_date_local: Optional[datetime] = None,
    ) -> DaylightWindow:
        """Fetch actual sunrise and sunset for the target local date, or return 6 AM - 6 PM fallback."""
        now_local = (reference_date_local or datetime.now(IST)).astimezone(IST)
        date_str = now_local.strftime("%Y-%m-%d")
        cache_key = f"open_meteo_daylight:{latitude:.3f},{longitude:.3f}:{date_str}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            return DaylightWindow(**cached)

        try:
            resp = request_with_retry(
                OPEN_METEO_URL,
                params={
                    "latitude": round(latitude, 4),
                    "longitude": round(longitude, 4),
                    "daily": "sunrise,sunset",
                    "timezone": "Asia/Kolkata",
                    "start_date": date_str,
                    "end_date": date_str,
                },
                timeout=10.0,
                max_retries=2,
            )
            daily = (resp.json() or {}).get("daily") or {}
            sr_list = daily.get("sunrise") or []
            ss_list = daily.get("sunset") or []
            if sr_list and ss_list:
                sr = datetime.fromisoformat(sr_list[0]).replace(tzinfo=IST).astimezone(timezone.utc)
                ss = datetime.fromisoformat(ss_list[0]).replace(tzinfo=IST).astimezone(timezone.utc)
                dw = DaylightWindow(sunrise=sr, sunset=ss, source="open-meteo-sunrise-sunset", is_fallback=False)
                self.cache.set(cache_key, dw.model_dump(mode="json"))
                return dw
        except Exception as exc:
            logger.warning("Open-Meteo sunrise/sunset unavailable, using 6 AM - 6 PM fallback: %s", exc)

        fallback_sr = now_local.replace(hour=6, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        fallback_ss = now_local.replace(hour=18, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        return DaylightWindow(
            sunrise=fallback_sr,
            sunset=fallback_ss,
            source="default_6am_6pm_fallback",
            is_fallback=True,
        )

    @staticmethod
    def _parse_iso(ts: str) -> datetime:
        if ts.endswith("Z"):
            ts = ts[:-1] + "+00:00"
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
