"""Pydantic v2 data schemas for Clear Air Window."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class FreshnessStatus(str, Enum):
    FRESH = "Fresh"
    AGING = "Aging"
    STALE = "Stale"
    UNAVAILABLE = "Unavailable"


class DataClassification(str, Enum):
    DIRECT_OBSERVATION = "Direct station observation"
    ESTIMATED_CONDITION = "Estimated ground-level condition"
    HISTORICAL_PATTERN_ESTIMATE = "Historical-pattern estimate"
    MODEL_PREDICTION = "Machine-learning prediction"
    UNAVAILABLE = "Unavailable"


class GroundDecisionEnum(str, Enum):
    SUITABLE = "SUITABLE"
    CAUTION = "CAUTION"
    POSTPONE = "POSTPONE"
    INSUFFICIENT_DATA = "INSUFFICIENT DATA"


class ConfidenceLevel(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class RecommendationDecision(str, Enum):
    RECOMMENDED = "RECOMMENDED"
    CAUTION = "CAUTION"
    POSTPONE = "POSTPONE"


class ProviderStatus(str, Enum):
    SUCCESS = "SUCCESS"
    PARTIAL_DATA = "PARTIAL_DATA"
    TIMEOUT = "TIMEOUT"
    AUTHENTICATION_ERROR = "AUTHENTICATION_ERROR"
    RATE_LIMITED = "RATE_LIMITED"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    EMPTY_DATASET = "EMPTY_DATASET"
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR"


class Ground(BaseModel):
    ground_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    city: str = Field(default="Coimbatore")
    state: str = Field(default="Tamil Nadu")
    sport_verified: bool = Field(default=True)
    osm_id: Optional[str] = None
    created_at: datetime
    source: str = Field(default="manual")


class GroundCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    city: str = Field(default="Coimbatore")
    state: str = Field(default="Tamil Nadu")
    sport_verified: bool = Field(default=True)
    source: str = Field(default="manual")


class Pollutants(BaseModel):
    pm25: Optional[float] = Field(default=None, ge=0.0)
    pm10: Optional[float] = Field(default=None, ge=0.0)
    no2: Optional[float] = Field(default=None, ge=0.0)
    so2: Optional[float] = Field(default=None, ge=0.0)
    o3: Optional[float] = Field(default=None, ge=0.0)
    co: Optional[float] = Field(default=None, ge=0.0)


class QualityFlags(BaseModel):
    is_duplicate: bool = False
    has_missing_pollutants: bool = False
    validation_errors: List[str] = Field(default_factory=list)
    outlier_flags: List[str] = Field(default_factory=list)
    anomaly_flagged: bool = False
    anomaly_score: Optional[float] = None
    anomaly_reasons: List[str] = Field(default_factory=list)


class Station(BaseModel):
    station_id: str
    station_name: str
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    city: Optional[str] = None
    source: str
    is_mock: bool = False


class Observation(BaseModel):
    station_id: str
    station_name: str
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    pollutants: Pollutants = Field(default_factory=Pollutants)
    source_aqi: Optional[float] = Field(default=None, ge=0.0)
    observed_at: datetime
    source: str
    ingested_at: datetime
    quality_flags: QualityFlags = Field(default_factory=QualityFlags)
    is_mock: bool = False

    @field_validator("observed_at", "ingested_at", mode="before")
    @classmethod
    def ensure_tz(cls, v: Any) -> Any:
        return v


class WeatherSnapshot(BaseModel):
    latitude: float
    longitude: float
    observed_at: datetime
    temperature_c: Optional[float] = None
    relative_humidity_pct: Optional[float] = None
    wind_speed_kmh: Optional[float] = None
    wind_direction_deg: Optional[float] = None
    source: str = "open-meteo"
    is_forecast: bool = False


class StationAssessment(BaseModel):
    station_id: str
    station_name: str
    latitude: float
    longitude: float
    source: str
    distance_km: float
    age_minutes: Optional[float] = None
    freshness: FreshnessStatus
    observed_at: Optional[datetime] = None
    pollutants: Optional[Pollutants] = None
    source_aqi: Optional[float] = None
    computed_aqi: Optional[float] = None
    quality_score: float = Field(..., ge=0.0, le=1.0)
    score_breakdown: Dict[str, float] = Field(default_factory=dict)
    anomaly_flagged: bool = False
    is_mock: bool = False
    classification: DataClassification = DataClassification.DIRECT_OBSERVATION


class GroundEstimate(BaseModel):
    ground_id: str
    ground_name: str
    evaluated_at: datetime
    pm25: Optional[float] = None
    pm10: Optional[float] = None
    no2: Optional[float] = None
    estimated_aqi: Optional[float] = None
    aqi_category: Optional[str] = None
    aqi_basis: str = "unavailable"
    classification: DataClassification = DataClassification.ESTIMATED_CONDITION
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    confidence_level: ConfidenceLevel
    uncertainty_pm25: Optional[float] = None
    uncertainty_pm10: Optional[float] = None
    station_disagreement_pct: Optional[float] = None
    supporting_stations: int = 0
    fresh_stations: int = 0
    stale_stations: int = 0
    nearest_station: Optional[StationAssessment] = None
    nearby_stations: List[StationAssessment] = Field(default_factory=list)
    weather: Optional[WeatherSnapshot] = None
    limitations: List[str] = Field(default_factory=list)
    insufficient_evidence: bool = False
    contains_mock_data: bool = False


class ForecastPoint(BaseModel):
    target_time: datetime
    horizon_hours: int
    predicted_pm25: Optional[float] = None
    predicted_pm10: Optional[float] = None
    predicted_aqi: Optional[float] = None
    aqi_category: Optional[str] = None
    lower_pm25: Optional[float] = None
    upper_pm25: Optional[float] = None
    lower_pm10: Optional[float] = None
    upper_pm10: Optional[float] = None
    classification: DataClassification = DataClassification.MODEL_PREDICTION
    model_used: str = "persistence_baseline"
    weather: Optional[WeatherSnapshot] = None


class GroundForecast(BaseModel):
    ground_id: str
    generated_at: datetime
    ml_model_trained: bool = False
    model_version: str = "none"
    model_metrics: Dict[str, Any] = Field(default_factory=dict)
    notice: str = ""
    points: List[ForecastPoint] = Field(default_factory=list)


class TimeWindow(BaseModel):
    start: datetime
    end: datetime


class PracticeRecommendation(BaseModel):
    recommendation_id: str
    ground_id: str
    ground_name: str
    recommended_window: TimeWindow
    estimated_conditions: Dict[str, Any] = Field(default_factory=dict)
    confidence: ConfidenceLevel
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    ranking_score: float = Field(..., ge=0.0, le=100.0)
    reasons: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    decision: RecommendationDecision
    created_at: datetime


class ProviderHealth(BaseModel):
    provider: str
    status: ProviderStatus
    http_status: Optional[int] = None
    response_time_ms: Optional[float] = None
    last_success_at: Optional[datetime] = None
    last_error: Optional[str] = None
    records_returned: int = 0
    stations_returned: int = 0
    observations_returned: int = 0


class DaylightWindow(BaseModel):
    sunrise: datetime
    sunset: datetime
    source: str = "open-meteo"
    is_fallback: bool = False


class HourlyHistoricalStat(BaseModel):
    hour_local: int
    count: int
    pm25_p25: Optional[float] = None
    pm25_median: Optional[float] = None
    pm25_p75: Optional[float] = None
    pm25_mean: Optional[float] = None
    pm10_p25: Optional[float] = None
    pm10_median: Optional[float] = None
    pm10_p75: Optional[float] = None
    pm10_mean: Optional[float] = None


class HistoricalPatternSummary(BaseModel):
    station_id: Optional[str] = None
    station_name: Optional[str] = None
    date_range_start: Optional[datetime] = None
    date_range_end: Optional[datetime] = None
    total_observations: int = 0
    hourly_stats: List[HourlyHistoricalStat] = Field(default_factory=list)
    current_vs_historical_deviation_pct: Optional[float] = None
    contradicts_history: bool = False
    notes: List[str] = Field(default_factory=list)


class GroundSuitabilityDecision(BaseModel):
    ground_id: str
    ground_name: str
    decision: GroundDecisionEnum
    estimated_aqi: Optional[float] = None
    aqi_category: str = "Unavailable"
    pm25: Optional[float] = None
    pm10: Optional[float] = None
    nearest_station_name: Optional[str] = None
    nearest_station_distance_km: Optional[float] = None
    last_observation_at: Optional[datetime] = None
    stations_considered: int = 0
    fresh_stations: int = 0
    freshness: FreshnessStatus = FreshnessStatus.UNAVAILABLE
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    confidence_level: ConfidenceLevel = ConfidenceLevel.LOW
    classification: DataClassification = DataClassification.UNAVAILABLE
    reasons: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class CandidatePracticeWindow(BaseModel):
    start: datetime
    end: datetime
    duration_hours: int
    predicted_aqi: Optional[float] = None
    aqi_category: str = "Unavailable"
    predicted_pm25: Optional[float] = None
    predicted_pm10: Optional[float] = None
    expected_trend: str = "Unavailable"
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    confidence_level: ConfidenceLevel = ConfidenceLevel.LOW
    data_availability: str = "Unavailable"
    decision: GroundDecisionEnum
    classification: DataClassification = DataClassification.UNAVAILABLE
    ranking_score: float = 0.0
    explanation: str = ""


class HourlyDaylightPoint(BaseModel):
    time: datetime
    hour_local: int
    predicted_pm25: Optional[float] = None
    predicted_pm10: Optional[float] = None
    predicted_aqi: Optional[float] = None
    aqi_category: str = "Unavailable"
    decision: GroundDecisionEnum = GroundDecisionEnum.INSUFFICIENT_DATA
    classification: DataClassification = DataClassification.UNAVAILABLE


class BestPracticeTimePlan(BaseModel):
    ground_id: str
    ground_name: str
    daylight: DaylightWindow
    duration_hours: int
    interval_minutes: int
    hourly_timeline: List[HourlyDaylightPoint] = Field(default_factory=list)
    best_window: Optional[CandidatePracticeWindow] = None
    second_best_window: Optional[CandidatePracticeWindow] = None
    unsuitable_windows: List[CandidatePracticeWindow] = Field(default_factory=list)
    no_reliable_window: bool = False
    overall_recommendation: str = "POSTPONE"
    historical_pattern: Optional[HistoricalPatternSummary] = None
    explanation_details: Dict[str, Any] = Field(default_factory=dict)
