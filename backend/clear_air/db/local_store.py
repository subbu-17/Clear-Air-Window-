"""Local JSON file repository for development and offline testing."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from clear_air.config import get_settings
from clear_air.db.base import Repository
from clear_air.schemas import (
    ForecastPoint,
    Ground,
    Observation,
    Pollutants,
    PracticeRecommendation,
    ProviderHealth,
    ProviderStatus,
    QualityFlags,
    Station,
)


class LocalRepository(Repository):
    """Thread-safe-enough JSON file store for local development."""

    def __init__(self, db_path: Optional[Path] = None, auto_seed_grounds: bool = True):
        settings = get_settings()
        self.db_path = db_path or settings.resolve_path(settings.local_db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.db_path.exists():
            self._write_raw(
                {
                    "grounds": {},
                    "stations": {},
                    "observations": {},
                    "predictions": {},
                    "recommendations": {},
                    "provider_health": {},
                }
            )
            if auto_seed_grounds:
                self._seed_verified_grounds()

    def _seed_verified_grounds(self) -> None:
        settings = get_settings()
        seed_file = settings.resolve_path("data/verified_grounds.json")
        if seed_file.exists():
            items = json.loads(seed_file.read_text(encoding="utf-8"))
            for item in items:
                self.save_ground(Ground(**item))

    def load_mock_dev_data(self) -> int:
        """Explicitly load clearly labeled mock development data for offline UI/logic testing."""
        settings = get_settings()
        mock_file = settings.resolve_path("data/mock_dev_data.json")
        if not mock_file.exists():
            return 0
        payload = json.loads(mock_file.read_text(encoding="utf-8"))
        stations = [Station(**s) for s in payload.get("stations", [])]
        self.save_stations(stations)

        now = datetime.now(timezone.utc)
        obs_list: List[Observation] = []
        for item in payload.get("observations", []):
            offset_min = item.get("age_minutes_offset", 15)
            obs_dt = now - timedelta(minutes=offset_min)
            obs_list.append(
                Observation(
                    station_id=item["station_id"],
                    station_name=item["station_name"],
                    latitude=item["latitude"],
                    longitude=item["longitude"],
                    pollutants=Pollutants(**item.get("pollutants", {})),
                    source_aqi=item.get("source_aqi"),
                    observed_at=obs_dt,
                    source=item.get("source", "mock_dev"),
                    ingested_at=now,
                    quality_flags=QualityFlags(),
                    is_mock=True,
                )
            )
        self.save_observations(obs_list)
        self.save_provider_health(
            [
                ProviderHealth(
                    provider="mock_dev",
                    status=ProviderStatus.SUCCESS,
                    last_success_at=now,
                    last_error="Mock development dataset active (not live measurements).",
                    stations_returned=len(stations),
                    observations_returned=len(obs_list),
                )
            ]
        )
        return len(obs_list)

    def clear_mock_data(self) -> None:
        data = self._read_raw()
        data["stations"] = {k: v for k, v in data["stations"].items() if not v.get("is_mock")}
        for sid in list(data["observations"].keys()):
            filtered = [o for o in data["observations"][sid] if not o.get("is_mock")]
            if filtered:
                data["observations"][sid] = filtered
            else:
                del data["observations"][sid]
        data["provider_health"].pop("mock_dev", None)
        self._write_raw(data)

    def _read_raw(self) -> Dict[str, Any]:
        return json.loads(self.db_path.read_text(encoding="utf-8"))

    def _write_raw(self, data: Dict[str, Any]) -> None:
        self.db_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def list_grounds(self, city: Optional[str] = None) -> List[Ground]:
        data = self._read_raw()
        grounds = [Ground(**g) for g in data["grounds"].values()]
        if city:
            grounds = [g for g in grounds if g.city.lower() == city.lower()]
        return sorted(grounds, key=lambda g: g.ground_id)

    def get_ground(self, ground_id: str) -> Optional[Ground]:
        data = self._read_raw()
        raw = data["grounds"].get(ground_id)
        return Ground(**raw) if raw else None

    def save_ground(self, ground: Ground) -> Ground:
        data = self._read_raw()
        data["grounds"][ground.ground_id] = ground.model_dump(mode="json")
        self._write_raw(data)
        return ground

    def list_stations(self, city: Optional[str] = None) -> List[Station]:
        data = self._read_raw()
        stations = [Station(**s) for s in data["stations"].values()]
        if city:
            stations = [s for s in stations if not s.city or s.city.lower() == city.lower()]
        return stations

    def save_stations(self, stations: List[Station]) -> None:
        data = self._read_raw()
        for st in stations:
            data["stations"][st.station_id] = st.model_dump(mode="json")
        self._write_raw(data)

    def save_observations(self, observations: List[Observation]) -> None:
        data = self._read_raw()
        for obs in observations:
            bucket = data["observations"].setdefault(obs.station_id, [])
            obs_json = obs.model_dump(mode="json")
            # Avoid duplicate entries for exact same observed_at
            existing_ts = {b.get("observed_at") for b in bucket}
            if obs_json["observed_at"] not in existing_ts:
                bucket.append(obs_json)
            bucket.sort(key=lambda x: x["observed_at"], reverse=True)
            data["observations"][obs.station_id] = bucket[:200]
        self._write_raw(data)

    def get_recent_observations(
        self, station_ids: Optional[List[str]] = None, limit_per_station: int = 48
    ) -> List[Observation]:
        data = self._read_raw()
        obs_map = data["observations"]
        target_ids = station_ids if station_ids is not None else list(obs_map.keys())
        results: List[Observation] = []
        for sid in target_ids:
            for item in obs_map.get(sid, [])[:limit_per_station]:
                results.append(Observation(**item))
        return results

    def save_predictions(self, ground_id: str, points: List[ForecastPoint], model_version: str) -> None:
        data = self._read_raw()
        data["predictions"][ground_id] = {
            "model_version": model_version,
            "points": [p.model_dump(mode="json") for p in points],
        }
        self._write_raw(data)

    def save_recommendation(self, rec: PracticeRecommendation) -> None:
        data = self._read_raw()
        data["recommendations"][rec.ground_id] = rec.model_dump(mode="json")
        self._write_raw(data)

    def get_latest_recommendations(self, ground_id: Optional[str] = None) -> List[PracticeRecommendation]:
        data = self._read_raw()
        recs = data["recommendations"]
        if ground_id:
            item = recs.get(ground_id)
            return [PracticeRecommendation(**item)] if item else []
        return [PracticeRecommendation(**v) for v in recs.values()]

    def save_provider_health(self, health_list: List[ProviderHealth]) -> None:
        data = self._read_raw()
        for h in health_list:
            data["provider_health"][h.provider] = h.model_dump(mode="json")
        self._write_raw(data)

    def get_provider_health(self) -> List[ProviderHealth]:
        data = self._read_raw()
        legacy_map = {
            "ok": "SUCCESS",
            "unconfigured": "CONFIGURATION_ERROR",
            "unavailable": "SERVICE_UNAVAILABLE",
            "degraded": "PARTIAL_DATA",
        }
        out: List[ProviderHealth] = []
        for v in data.get("provider_health", {}).values():
            item = dict(v)
            if item.get("status") in legacy_map:
                item["status"] = legacy_map[item["status"]]
            out.append(ProviderHealth(**item))
        return out
