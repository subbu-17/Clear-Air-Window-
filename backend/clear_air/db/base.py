"""Abstract repository interface for Clear Air Window persistence."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List, Optional

from clear_air.schemas import (
    ForecastPoint,
    Ground,
    Observation,
    PracticeRecommendation,
    ProviderHealth,
    Station,
)


class Repository(ABC):
    """Persistence contract implemented by LocalStore and DynamoDBRepository."""

    @abstractmethod
    def list_grounds(self, city: Optional[str] = None) -> List[Ground]:
        raise NotImplementedError

    @abstractmethod
    def get_ground(self, ground_id: str) -> Optional[Ground]:
        raise NotImplementedError

    @abstractmethod
    def save_ground(self, ground: Ground) -> Ground:
        raise NotImplementedError

    @abstractmethod
    def list_stations(self, city: Optional[str] = None) -> List[Station]:
        raise NotImplementedError

    @abstractmethod
    def save_stations(self, stations: List[Station]) -> None:
        raise NotImplementedError

    @abstractmethod
    def save_observations(self, observations: List[Observation]) -> None:
        raise NotImplementedError

    @abstractmethod
    def get_recent_observations(
        self, station_ids: Optional[List[str]] = None, limit_per_station: int = 48
    ) -> List[Observation]:
        raise NotImplementedError

    @abstractmethod
    def save_predictions(self, ground_id: str, points: List[ForecastPoint], model_version: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def save_recommendation(self, rec: PracticeRecommendation) -> None:
        raise NotImplementedError

    @abstractmethod
    def get_latest_recommendations(self, ground_id: Optional[str] = None) -> List[PracticeRecommendation]:
        raise NotImplementedError

    @abstractmethod
    def save_provider_health(self, health_list: List[ProviderHealth]) -> None:
        raise NotImplementedError

    @abstractmethod
    def get_provider_health(self) -> List[ProviderHealth]:
        raise NotImplementedError
