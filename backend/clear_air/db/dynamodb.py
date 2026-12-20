"""Amazon DynamoDB repository using boto3 (partition/sort key queries, GSIs, batch writes, TTL)."""

from __future__ import annotations

import json
import time
from decimal import Decimal
from typing import Any, Dict, List, Optional

import boto3
from boto3.dynamodb.conditions import Key

from clear_air.config import Settings, get_settings
from clear_air.db.base import Repository
from clear_air.schemas import (
    ForecastPoint,
    Ground,
    Observation,
    PracticeRecommendation,
    ProviderHealth,
    Station,
)


def _to_ddb(obj: Any) -> Any:
    """Convert floats to Decimal for DynamoDB compatibility."""
    return json.loads(json.dumps(obj), parse_float=Decimal)


def _from_ddb(obj: Any) -> Any:
    if isinstance(obj, list):
        return [_from_ddb(i) for i in obj]
    if isinstance(obj, dict):
        return {k: _from_ddb(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    return obj


class DynamoDBRepository(Repository):
    """Production AWS DynamoDB persistence layer without table scans on normal paths."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self.ddb = boto3.resource("dynamodb", region_name=self.settings.aws_region)
        self.grounds_table = self.ddb.Table(self.settings.dynamodb_grounds_table)
        self.stations_table = self.ddb.Table(self.settings.dynamodb_stations_table)
        self.observations_table = self.ddb.Table(self.settings.dynamodb_observations_table)
        self.predictions_table = self.ddb.Table(self.settings.dynamodb_predictions_table)
        self.recommendations_table = self.ddb.Table(self.settings.dynamodb_recommendations_table)

    def list_grounds(self, city: Optional[str] = None) -> List[Ground]:
        target_city = city or self.settings.default_city
        resp = self.grounds_table.query(
            IndexName="city-index",
            KeyConditionExpression=Key("city").eq(target_city),
        )
        items = [_from_ddb(i) for i in resp.get("Items", [])]
        return sorted([Ground(**i) for i in items], key=lambda g: g.ground_id)

    def get_ground(self, ground_id: str) -> Optional[Ground]:
        resp = self.grounds_table.get_item(Key={"ground_id": ground_id})
        item = resp.get("Item")
        return Ground(**_from_ddb(item)) if item else None

    def save_ground(self, ground: Ground) -> Ground:
        self.grounds_table.put_item(Item=_to_ddb(ground.model_dump(mode="json")))
        return ground

    def list_stations(self, city: Optional[str] = None) -> List[Station]:
        target_city = city or self.settings.default_city
        resp = self.stations_table.query(
            IndexName="city-index",
            KeyConditionExpression=Key("city").eq(target_city),
        )
        return [Station(**_from_ddb(i)) for i in resp.get("Items", [])]

    def save_stations(self, stations: List[Station]) -> None:
        if not stations:
            return
        with self.stations_table.batch_writer() as batch:
            for st in stations:
                item = st.model_dump(mode="json")
                if not item.get("city"):
                    item["city"] = self.settings.default_city
                batch.put_item(Item=_to_ddb(item))

    def save_observations(self, observations: List[Observation]) -> None:
        if not observations:
            return
        ttl_epoch = int(time.time()) + self.settings.observation_ttl_days * 86400
        with self.observations_table.batch_writer() as batch:
            for obs in observations:
                item = obs.model_dump(mode="json")
                item["ttl_epoch"] = ttl_epoch
                batch.put_item(Item=_to_ddb(item))

    def get_recent_observations(
        self, station_ids: Optional[List[str]] = None, limit_per_station: int = 48
    ) -> List[Observation]:
        target_ids = station_ids
        if target_ids is None:
            target_ids = [s.station_id for s in self.list_stations()]

        results: List[Observation] = []
        for sid in target_ids:
            resp = self.observations_table.query(
                KeyConditionExpression=Key("station_id").eq(sid),
                ScanIndexForward=False,
                Limit=limit_per_station,
            )
            for item in resp.get("Items", []):
                clean = _from_ddb(item)
                clean.pop("ttl_epoch", None)
                results.append(Observation(**clean))
        return results

    def save_predictions(self, ground_id: str, points: List[ForecastPoint], model_version: str) -> None:
        if not points:
            return
        ttl_epoch = int(time.time()) + self.settings.prediction_ttl_days * 86400
        with self.predictions_table.batch_writer() as batch:
            for pt in points:
                item = pt.model_dump(mode="json")
                item["ground_id"] = ground_id
                item["prediction_timestamp"] = item["target_time"]
                item["model_version"] = model_version
                item["ttl_epoch"] = ttl_epoch
                batch.put_item(Item=_to_ddb(item))

    def save_recommendation(self, rec: PracticeRecommendation) -> None:
        ttl_epoch = int(time.time()) + self.settings.prediction_ttl_days * 86400
        item = rec.model_dump(mode="json")
        item["ttl_epoch"] = ttl_epoch
        self.recommendations_table.put_item(Item=_to_ddb(item))

    def get_latest_recommendations(self, ground_id: Optional[str] = None) -> List[PracticeRecommendation]:
        target_grounds = [ground_id] if ground_id else [g.ground_id for g in self.list_grounds()]
        results: List[PracticeRecommendation] = []
        for gid in target_grounds:
            resp = self.recommendations_table.query(
                KeyConditionExpression=Key("ground_id").eq(gid),
                ScanIndexForward=False,
                Limit=1,
            )
            for item in resp.get("Items", []):
                clean = _from_ddb(item)
                clean.pop("ttl_epoch", None)
                results.append(PracticeRecommendation(**clean))
        return results

    def save_provider_health(self, health_list: List[ProviderHealth]) -> None:
        # Stored in recommendations table under reserved partition key __PROVIDER_HEALTH__
        for h in health_list:
            item = h.model_dump(mode="json")
            item["ground_id"] = "__PROVIDER_HEALTH__"
            item["created_at"] = f"provider#{h.provider}"
            self.recommendations_table.put_item(Item=_to_ddb(item))

    def get_provider_health(self) -> List[ProviderHealth]:
        resp = self.recommendations_table.query(
            KeyConditionExpression=Key("ground_id").eq("__PROVIDER_HEALTH__"),
        )
        results: List[ProviderHealth] = []
        for item in resp.get("Items", []):
            clean = _from_ddb(item)
            clean.pop("ground_id", None)
            clean.pop("created_at", None)
            results.append(ProviderHealth(**clean))
        return results
