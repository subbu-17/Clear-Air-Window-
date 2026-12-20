"""Environment-based configuration and configurable thresholds for Clear Air Window."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Storage
    storage_backend: str = Field(default="local", description="'local' or 'dynamodb'")
    local_db_path: str = Field(default="data/local_db.json")
    cache_dir: str = Field(default="data/cache")

    # AWS / DynamoDB
    aws_region: str = Field(default="ap-south-1")
    dynamodb_grounds_table: str = Field(default="clear-air-grounds")
    dynamodb_stations_table: str = Field(default="clear-air-stations")
    dynamodb_observations_table: str = Field(default="clear-air-observations")
    dynamodb_predictions_table: str = Field(default="clear-air-predictions")
    dynamodb_recommendations_table: str = Field(default="clear-air-recommendations")

    # External Providers
    openaq_api_key: str = Field(default="")
    cpcb_api_key: str = Field(default="")
    cpcb_resource_id: str = Field(default="3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69")

    # Defaults & Geographic Scope
    default_city: str = Field(default="Coimbatore")
    default_state: str = Field(default="Tamil Nadu")
    search_radius_km: float = Field(default=25.0, ge=1.0, le=100.0)

    # Station Freshness Thresholds (minutes)
    fresh_threshold_minutes: int = Field(default=60, ge=5)
    aging_threshold_minutes: int = Field(default=180, ge=30)
    stale_threshold_minutes: int = Field(default=360, ge=60)

    # Station Quality Weights (must sum to ~1.0; documented heuristic, not claimed as clinically validated)
    weight_distance: float = Field(default=0.30)
    weight_freshness: float = Field(default=0.30)
    weight_reliability: float = Field(default=0.15)
    weight_agreement: float = Field(default=0.15)
    weight_completeness: float = Field(default=0.10)

    # Recommendation & Health Thresholds (CPCB AQI scale)
    caution_aqi_threshold: float = Field(default=100.0)
    postpone_aqi_threshold: float = Field(default=200.0)
    postpone_pm25_threshold: float = Field(default=90.0)  # CPCB Poor/Very Poor boundary (~90 ug/m3)
    min_confidence_for_recommend: float = Field(default=0.45)
    min_confidence_for_caution: float = Field(default=0.25)

    # Collection & Caching
    cache_ttl_seconds: int = Field(default=600)
    collection_interval_minutes: int = Field(default=15)
    observation_ttl_days: int = Field(default=30)
    prediction_ttl_days: int = Field(default=7)

    # API Security & CORS
    cors_allowed_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")
    api_auth_token: str = Field(default="")

    # Model artifacts
    model_path: str = Field(default="data/models/forecaster_bundle.joblib")

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    def resolve_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        if p.is_absolute():
            return p
        base = Path(__file__).resolve().parent.parent
        return base / p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
