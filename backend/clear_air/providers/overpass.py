"""OpenStreetMap / Overpass API adapter for discovering real cricket grounds."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from clear_air.config import get_settings
from clear_air.providers.base import DiskCache, request_with_retry

logger = logging.getLogger(__name__)

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]


class OverpassGroundProvider:
    """Discovers cricket grounds and sports pitches from OpenStreetMap via Overpass API."""

    def __init__(self, cache: Optional[DiskCache] = None):
        settings = get_settings()
        self.cache = cache or DiskCache(default_ttl_seconds=max(settings.cache_ttl_seconds, 3600))

    def discover_cricket_grounds(
        self,
        south: float = 10.90,
        west: float = 76.85,
        north: float = 11.15,
        east: float = 77.12,
        include_untagged_pitches: bool = False,
    ) -> List[Dict[str, Any]]:
        """Query Overpass for mapped cricket grounds within a bounding box."""
        cache_key = f"overpass:{south:.3f},{west:.3f},{north:.3f},{east:.3f}:{include_untagged_pitches}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached

        if include_untagged_pitches:
            sport_filter = """
              nwr["sport"="cricket"]({s},{w},{n},{e});
              nwr["leisure"="stadium"]["name"]({s},{w},{n},{e});
            """
        else:
            sport_filter = """
              nwr["sport"="cricket"]({s},{w},{n},{e});
              nwr["leisure"="pitch"]["sport"~"cricket",i]({s},{w},{n},{e});
            """

        query = f"""
        [out:json][timeout:25];
        (
          {sport_filter.format(s=south, w=west, n=north, e=east)}
        );
        out center tags;
        """.strip()

        last_err: Optional[Exception] = None
        for endpoint in OVERPASS_ENDPOINTS:
            try:
                resp = request_with_retry(
                    endpoint,
                    method="POST",
                    data={"data": query},
                    headers={"User-Agent": "ClearAirWindow/1.0 (campus-cricket-planner)"},
                    timeout=25.0,
                    max_retries=2,
                )
                payload = resp.json()
                results = self._parse_elements(payload.get("elements", []))
                self.cache.set(cache_key, results)
                return results
            except Exception as exc:
                last_err = exc
                logger.warning("Overpass endpoint %s failed: %s", endpoint, exc)

        logger.error("All Overpass endpoints failed: %s", last_err)
        return []

    @staticmethod
    def _parse_elements(elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        grounds: List[Dict[str, Any]] = []
        seen_ids = set()
        for el in elements:
            osm_type = el.get("type", "node")
            osm_num = el.get("id")
            osm_id = f"{osm_type}/{osm_num}"
            if osm_id in seen_ids:
                continue
            seen_ids.add(osm_id)

            lat = el.get("lat") or (el.get("center") or {}).get("lat")
            lon = el.get("lon") or (el.get("center") or {}).get("lon")
            if lat is None or lon is None:
                continue

            tags = el.get("tags") or {}
            name = tags.get("name") or tags.get("alt_name")
            sport = tags.get("sport", "")
            sport_verified = "cricket" in sport.lower()

            grounds.append(
                {
                    "osm_id": osm_id,
                    "name": name or f"Unnamed Cricket Ground ({osm_num})",
                    "has_name": bool(name),
                    "latitude": round(float(lat), 6),
                    "longitude": round(float(lon), 6),
                    "sport": sport or "unknown",
                    "sport_verified": sport_verified,
                    "tags": tags,
                }
            )
        return grounds
