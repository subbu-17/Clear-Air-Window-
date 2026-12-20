# Clear Air Window — System Architecture

## Overview
**Clear Air Window** is a confidence-aware, ground-specific air-quality decision support platform for outdoor cricket practice during winter smog. Unlike generic AQI dashboards that display a single city-wide number or naively rank grounds by lowest raw AQI, Clear Air Window models:
1. **Station-to-Ground Spatial & Temporal Coverage**: Haversine distance, observation age (Fresh / Aging / Stale / Unavailable), historical reporting reliability, inter-station agreement, and pollutant completeness.
2. **Ground-Specific Estimation & Uncertainty**: Inverse-distance and quality-weighted pollutant concentration estimation with official CPCB AQI sub-index calculation and explicit uncertainty/confidence scoring.
3. **ML Forecasting & Anomaly Detection**: Chronologically trained PM2.5/PM10 forecasters (Linear Regression baseline, Random Forest, Gradient Boosting) with transparent persistence fallback when historical data is insufficient, plus Isolation Forest anomaly flagging.
4. **Explainable Recommendation Engine**: Ranks ground-time windows using predicted pollution, CPCB health categories, weather, and data confidence—and recommends **POSTPONE** when conditions are unhealthy or evidence is too unreliable.

## AWS Cloud Architecture

```mermaid
flowchart LR
    EB["Amazon EventBridge\n(Every 15 min)"] --> DC["Lambda: data_collector"]
    CPCB["CPCB / data.gov.in"] --> DC
    OAQ["OpenAQ API v3"] --> DC
    OM["Open-Meteo Weather"] --> DC
    OSM["OSM / Overpass API"] --> API

    DC --> DDB[("Amazon DynamoDB\nGrounds, Stations,\nObservations (TTL),\nPredictions (TTL),\nRecommendations")]

    DDB --> SI["Lambda: station_intelligence"]
    DDB --> AF["Lambda: aqi_forecaster\n(Joblib Model)"]
    SI --> RE["Lambda: recommendation_engine"]
    AF --> RE
    RE --> DDB

    API["Lambda: dashboard_api\n(Lambda Function URL + CORS)"] --> DDB
    API --> SI
    API --> AF
    API --> RE

    AMP["AWS Amplify Hosting\n(React + Vite + Leaflet + Recharts)"] -->|HTTPS REST| API
```

## Mandatory AWS Services
- **Amazon EventBridge**: Scheduled rule (`rate(15 minutes)`) invoking `data_collector` with retry policy and dead-letter handling.
- **AWS Lambda**: 5 modular Python 3.11 functions sharing `clear_air` core package (`data_collector`, `station_intelligence`, `aqi_forecaster`, `recommendation_engine`, `dashboard_api`). `dashboard_api` exposes a Lambda Function URL with CORS.
- **Amazon DynamoDB**: 5 tables with single-item gets, partition+sort key queries, GSIs for city/ground lookups, batch writes, and TTL on time-series observations/predictions (no table scans in normal operation).
- **AWS Amplify**: Hosts the React + TypeScript + Vite frontend with environment-based API URL injection.
