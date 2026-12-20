export type FreshnessStatus = "Fresh" | "Aging" | "Stale" | "Unavailable";
export type ConfidenceLevel = "High" | "Medium" | "Low";
export type RecommendationDecision = "RECOMMENDED" | "CAUTION" | "POSTPONE";
export type GroundDecisionType = "SUITABLE" | "CAUTION" | "POSTPONE" | "INSUFFICIENT DATA";

export interface Ground {
  ground_id: string;
  name: string;
  latitude: number;
  longitude: number;
  city: string;
  state: string;
  sport_verified: boolean;
  osm_id?: string | null;
  created_at: string;
  source: string;
}

export interface Pollutants {
  pm25: number | null;
  pm10: number | null;
  no2: number | null;
  so2: number | null;
  o3: number | null;
  co: number | null;
}

export interface StationAssessment {
  station_id: string;
  station_name: string;
  latitude: number;
  longitude: number;
  source: string;
  distance_km: number;
  age_minutes: number | null;
  freshness: FreshnessStatus;
  observed_at: string | null;
  pollutants: Pollutants | null;
  source_aqi: number | null;
  computed_aqi: number | null;
  quality_score: number;
  score_breakdown: Record<string, number>;
  anomaly_flagged: boolean;
  is_mock: boolean;
  classification: string;
}

export interface WeatherSnapshot {
  latitude: number;
  longitude: number;
  observed_at: string;
  temperature_c: number | null;
  relative_humidity_pct: number | null;
  wind_speed_kmh: number | null;
  wind_direction_deg: number | null;
  source: string;
  is_forecast: boolean;
}

export interface GroundEstimate {
  ground_id: string;
  ground_name: string;
  evaluated_at: string;
  pm25: number | null;
  pm10: number | null;
  no2: number | null;
  estimated_aqi: number | null;
  aqi_category: string | null;
  aqi_basis: string;
  classification: string;
  confidence_score: number;
  confidence_level: ConfidenceLevel;
  uncertainty_pm25: number | null;
  uncertainty_pm10: number | null;
  station_disagreement_pct: number | null;
  supporting_stations: number;
  fresh_stations: number;
  stale_stations: number;
  nearest_station: StationAssessment | null;
  nearby_stations: StationAssessment[];
  weather: WeatherSnapshot | null;
  limitations: string[];
  insufficient_evidence: boolean;
  contains_mock_data: boolean;
}

export interface ForecastPoint {
  target_time: string;
  horizon_hours: number;
  predicted_pm25: number | null;
  predicted_pm10: number | null;
  predicted_aqi: number | null;
  aqi_category: string | null;
  lower_pm25: number | null;
  upper_pm25: number | null;
  lower_pm10: number | null;
  upper_pm10: number | null;
  classification: string;
  model_used: string;
  weather: WeatherSnapshot | null;
}

export interface GroundForecast {
  ground_id: string;
  generated_at: string;
  ml_model_trained: boolean;
  model_version: string;
  model_metrics: Record<string, unknown>;
  notice: string;
  points: ForecastPoint[];
}

export interface PracticeRecommendation {
  recommendation_id: string;
  ground_id: string;
  ground_name: string;
  recommended_window: {
    start: string;
    end: string;
  };
  estimated_conditions: {
    pm25?: number | null;
    pm10?: number | null;
    estimated_aqi?: number | null;
    aqi_category?: string | null;
    supporting_stations?: number;
    fresh_stations?: number;
    nearest_station_km?: number | null;
  };
  confidence: ConfidenceLevel;
  confidence_score: number;
  ranking_score: number;
  reasons: string[];
  warnings: string[];
  decision: RecommendationDecision;
  created_at: string;
}

export type ProviderStatus =
  | "SUCCESS"
  | "PARTIAL_DATA"
  | "TIMEOUT"
  | "AUTHENTICATION_ERROR"
  | "RATE_LIMITED"
  | "SERVICE_UNAVAILABLE"
  | "EMPTY_DATASET"
  | "CONFIGURATION_ERROR";

export interface ProviderHealth {
  provider: string;
  status: ProviderStatus | string;
  http_status?: number | null;
  response_time_ms?: number | null;
  last_success_at: string | null;
  last_error: string | null;
  records_returned?: number;
  stations_returned: number;
  observations_returned: number;
}

export interface DaylightWindow {
  sunrise: string;
  sunset: string;
  source: string;
  is_fallback: boolean;
}

export interface HourlyHistoricalStat {
  hour_local: number;
  count: number;
  pm25_p25: number | null;
  pm25_median: number | null;
  pm25_p75: number | null;
  pm25_mean: number | null;
  pm10_p25: number | null;
  pm10_median: number | null;
  pm10_p75: number | null;
  pm10_mean: number | null;
}

export interface HistoricalPatternSummary {
  station_id: string | null;
  station_name: string | null;
  date_range_start: string | null;
  date_range_end: string | null;
  total_observations: number;
  hourly_stats: HourlyHistoricalStat[];
  current_vs_historical_deviation_pct: number | null;
  contradicts_history: boolean;
  notes: string[];
}

export interface GroundSuitabilityDecision {
  ground_id: string;
  ground_name: string;
  decision: GroundDecisionType;
  estimated_aqi: number | null;
  aqi_category: string;
  pm25: number | null;
  pm10: number | null;
  nearest_station_name: string | null;
  nearest_station_distance_km: number | null;
  last_observation_at: string | null;
  stations_considered: number;
  fresh_stations: number;
  freshness: FreshnessStatus;
  confidence_score: number;
  confidence_level: ConfidenceLevel;
  classification: string;
  reasons: string[];
  warnings: string[];
}

export interface CandidatePracticeWindow {
  start: string;
  end: string;
  duration_hours: number;
  predicted_aqi: number | null;
  aqi_category: string;
  predicted_pm25: number | null;
  predicted_pm10: number | null;
  expected_trend: string;
  confidence_score: number;
  confidence_level: ConfidenceLevel;
  data_availability: string;
  decision: GroundDecisionType;
  classification: string;
  ranking_score: number;
  explanation: string;
}

export interface HourlyDaylightPoint {
  time: string;
  hour_local: number;
  predicted_pm25: number | null;
  predicted_pm10: number | null;
  predicted_aqi: number | null;
  aqi_category: string;
  decision: GroundDecisionType;
  classification: string;
}

export interface BestPracticeTimePlan {
  ground_id: string;
  ground_name: string;
  daylight: DaylightWindow;
  duration_hours: number;
  interval_minutes: number;
  hourly_timeline: HourlyDaylightPoint[];
  best_window: CandidatePracticeWindow | null;
  second_best_window: CandidatePracticeWindow | null;
  unsuitable_windows: CandidatePracticeWindow[];
  no_reliable_window: boolean;
  overall_recommendation: string;
  historical_pattern: HistoricalPatternSummary | null;
  explanation_details: {
    contributing_stations?: Array<{
      station_name: string;
      distance_km: number;
      freshness: string;
      age_minutes: number | null;
      source: string;
    }>;
    weather_influence?: string;
    historical_support?: string[];
    uncertainty_notes?: string[];
    ml_model_trained?: boolean;
  };
}

export interface DashboardPayload {
  generated_at: string;
  city: string;
  thresholds: {
    search_radius_km: number;
    fresh_minutes: number;
    aging_minutes: number;
    stale_minutes: number;
    caution_aqi: number;
    postpone_aqi: number;
  };
  summary: {
    monitored_grounds: number;
    unique_stations: number;
    fresh_stations: number;
    aging_stations: number;
    stale_stations: number;
    anomalies_flagged: number;
    contains_mock_data: boolean;
  };
  grounds: Ground[];
  estimates: GroundEstimate[];
  ground_decisions: GroundSuitabilityDecision[];
  practice_plans: Record<string, BestPracticeTimePlan>;
  forecasts: Record<string, GroundForecast>;
  recommendations: PracticeRecommendation[];
  provider_health: ProviderHealth[];
  stations: StationAssessment[];
}
