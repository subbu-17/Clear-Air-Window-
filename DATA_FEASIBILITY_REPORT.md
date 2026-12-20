# Data Feasibility Report — Clear Air Window (Coimbatore, Tamil Nadu)

**Study Timestamp (UTC):** `2026-12-20T08:20:22Z` – `2026-12-20T08:21:33Z`  
**Raw Evidence Archive:** [feasibility_raw.json](file:///d:/Clear%20air%20window/backend/data/feasibility_raw.json)  
**Policy:** Every coordinate, station ID, observation, and limitation below was observed directly from live API responses. No values were fabricated.

---

## 1. Discoverable Cricket Grounds & Verified Coordinates

- **OpenStreetMap Overpass API** (`https://overpass-api.de/api/interpreter`, retrieved `2026-12-20T08:20:22Z`): Returned `502 Bad Gateway` during the bounding-box query, confirming that Overpass cannot be relied upon as an uncached runtime dependency.
- **OpenStreetMap Nominatim** (`https://nominatim.openstreetmap.org/search`, retrieved `2026-12-20T08:20:22Z`): Successfully verified 6 real Coimbatore campus/stadium locations:

| Ground / Campus | OSM ID | Latitude | Longitude | Verification Note |
| :--- | :--- | :---: | :---: | :--- |
| **CIT Campus Cricket Ground** | `way/128979859` | `11.027700` | `77.027369` | Verified campus location |
| **PSG College of Technology Ground** | `way/128980433` | `11.024683` | `77.002843` | Verified campus location |
| **Nehru Stadium, Coimbatore** | `way/960623379` | `11.005989` | `76.970134` | Multi-sport stadium (`sport_verified: false`) |
| **SKCET Ground** | `node/1474928621` | `10.937125` | `76.956405` | ~2.5 km from SIDCO Kurichi station |
| **Rathinam Technical Campus Ground** | `node/13249353722` | `10.932987` | `76.976945` | ~1.1 km from SIDCO Kurichi station |
| **Karpagam Academy Ground** | `way/640191051` | `10.917427` | `76.988259` | ~3.0 km from SIDCO Kurichi station |

---

## 2. Available CPCB, TNPCB, and OpenAQ Monitoring Stations

**OpenAQ v3 Query:** `https://api.openaq.org/v3/locations?coordinates=11.0168,76.9558&radius=25000` (retrieved `2026-12-20T08:20:29Z`).  
Exactly **2 physical monitoring stations** exist within 25 km of Coimbatore:

| OpenAQ ID | Station Name | Coordinates | Provider / Owner | Status at Retrieval |
| :---: | :--- | :---: | :--- | :--- |
| `8914` | **SIDCO Kurichi, Coimbatore - TNPCB** | `10.942451, 76.978996` | `CPCB` / `Tamil Nadu Pollution Control Board` | **Active** (`2026-12-20T07:15:00Z`, ~65 min old) |
| `358457` | **PSG College of Arts and Science, Coimbatore - TNPCB** | `11.032800, 77.034900` | `CPCB` / `Tamil Nadu Pollution Control Board` | **Stale** (`2026-07-02T05:15:00Z`, **~5.5 months old**) |

**CPCB / data.gov.in Query:** `https://api.data.gov.in/resource/3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69?filters[city]=Coimbatore` (retrieved `2026-12-20T08:21:02Z`).  
- **Result:** `0` records returned — **Read timed out after 30s** (`HTTPSConnectionPool(host='api.data.gov.in', port=443): Read timed out`).

---

## 3. Actual Latest Observations Retrieved

From **SIDCO Kurichi (`8914`)** at `2026-12-20T07:15:00Z` (`12:45 IST`):
- `PM2.5`: `29.37 µg/m³` (`sensor 12235805`)
- `PM10`: `32.13 µg/m³` (`sensor 12235804`)
- `NO`: `4.87 µg/m³` (`sensor 12235801`)
- `CO`: `0.0 µg/m³` (`sensor 12235800`)
- `Relative Humidity`: `44.45%` (`sensor 12235806`)
- `Temperature`: `60.0 °C` (`sensor 12235808` — **flagged as implausible sensor artifact** for December in Coimbatore)

From **PSG College of Arts and Science (`358457`)**:
- Latest readings are from **`2026-07-02T05:15:00Z`** (`PM2.5 = 18.3 µg/m³`, `PM10 = 24.93 µg/m³`, `SO2 = 2.61 µg/m³`, `RH = 60.35%`, `Temp = 30.62 °C`), and `CO` stopped on `2026-03-13T13:00:00Z`. Treating this station as current would severely mislead captains at nearby CIT (`11.0277, 77.0274`).

---

## 4 & 5. Historical Data Depth, Date Range, Pollutants, and Missingness

Queried `https://api.openaq.org/v3/sensors/{sensor_id}/measurements?limit=100` for all 12 sensors at both stations:

| Station | Date Range (UTC) | Pollutants / Sensors (12) | Sample Missingness (first 100 rows) |
| :--- | :--- | :--- | :--- |
| **SIDCO Kurichi (`8914`)** | `2025-02-18T20:30:00Z` → `2026-12-20T07:15:00Z` (~22 months, `>100` obs/sensor) | `pm25`, `pm10`, `no`, `no2`, `nox`, `so2`, `o3`, `co`, `temperature`, `relativehumidity`, `wind_speed`, `wind_direction` | `0%` nulls in sample (`0/100`), though `temperature` exhibits `60.0°C` sensor clipping and `co` reports `0.0`. |
| **PSG CAS (`358457`)** | `2022-09-13T12:00:00Z` → `2026-07-02T05:15:00Z` (offline since July 2026) | Same 12 parameters | `pm25`: **12% nulls** (`12/100`), `pm10`: **2% nulls** (`2/100`), `o3`: **3% nulls** (`3/100`), others `0%` in sample. |

---

## 6. Cross-Provider Duplication Check

- Both OpenAQ locations (`8914` and `358457`) explicitly list `provider: "CPCB"` and `owner: "Tamil Nadu Pollution Control Board"`.
- **Conclusion:** OpenAQ v3 syndicates the exact same physical TNPCB/CPCB CAAQMS stations that `data.gov.in` exposes. They are **not independent physical sensors**; ingesting both without station-level deduplication/source-priority would double-count the same physical station.

---

## 7. Historical Weather & Gridded AQ Availability

- **Open-Meteo Historical Weather Archive** (`https://archive-api.open-meteo.com/v1/archive`, retrieved `2026-12-20T08:21:33Z`):
  - Window tested: `2026-11-19` to `2026-12-18` (30 days).
  - Result: **`720` hourly points**, **`0` nulls** (`0%` missing) for temperature and wind speed.
- **Open-Meteo Air Quality (Copernicus CAMS)** (`https://air-quality-api.open-meteo.com/v1/air-quality`, `past_days=30`, retrieved `2026-12-20T08:21:33Z`):
  - Window tested: `2026-11-20T00:00` to `2026-12-20T23:00`.
  - Result: **`744` hourly points**, **`0` nulls** (`0%` missing) for PM2.5. Note: this is a regional atmospheric model (~11–40 km grid), **not** a physical ground sensor.

---

## 8. Summary of Data Limitations

1. **Single Active Physical Station:** Only **1** physical CPCB/TNPCB station (`SIDCO Kurichi`, `8914`) is currently reporting live in all of Coimbatore; `PSG CAS` (`358457`) has been offline/stale since `2026-07-02`.
2. **Spatial Coverage Gap:** CIT (`11.0277, 77.0274`) and PSG Tech (`11.0247, 77.0028`) are ~10–11 km northeast of SIDCO Kurichi (an industrial zone), so SIDCO Kurichi readings may overestimate or differ from campus microclimates.
3. **Sensor Artifacts:** SIDCO Kurichi's on-station temperature sensor reported `60.0°C`, confirming that weather must come from **Open-Meteo**, not raw station telemetry.
4. **CPCB `data.gov.in` Reliability:** Timed out at 30s; cannot be the sole ingestion path.

---

## 9. Feasible Machine-Learning Tasks

| Task | Feasibility | Evidence-Based Rationale |
| :--- | :--- | :--- |
| **Short-horizon PM2.5 / PM10 Forecasting (1–6h)** | **Feasible for SIDCO Kurichi (`8914`)** once backfilled | `8914` has ~22 months of historical data (`2025-02` → `2026-12`) + 100% complete Open-Meteo historical weather. However, **until** that history is ingested and backfilled into DynamoDB/local store, live forecasting must use a transparent persistence baseline. |
| **Ground-specific ML Spatial Interpolation** | **Not Feasible** | With only **1 active physical station** in Coimbatore, a spatial kriging/ML interpolation model across grounds cannot be trained or cross-validated. |
| **Anomaly Detection (Isolation Forest + Range Checks)** | **Feasible & Necessary** | Directly catches artifacts like the observed `60.0°C` temperature reading or sudden industrial spikes at SIDCO Kurichi. |

---

## 10. Recommended Most Defensible Architecture

1. **Primary Ingestion:** EventBridge (`rate(15 minutes)`) → `data_collector` Lambda querying **OpenAQ v3** (primary for physical CPCB/TNPCB stations), **Open-Meteo Weather** (primary for meteorology), and **Open-Meteo CAMS** (clearly labeled gridded fallback), with **CPCB `data.gov.in`** as an optional secondary check with timeout fallback.
2. **Confidence-Aware Intelligence:** Explicitly penalize stale stations (so `PSG CAS` from July 2026 is classified `Stale` and never overrides `SIDCO Kurichi`) and distance (so grounds ~11 km from `SIDCO Kurichi` receive lower spatial confidence than grounds ~1–3 km away like SKCET/Rathinam).
3. **Honest Forecasting Gate:** Do not claim ML forecasting is active until at least 48+ chronological observations from `8914` (via backfill or EventBridge accumulation) are stored and evaluated via `train.py` with chronological splits.

---

## 11. CPCB / `data.gov.in` Diagnostic & Fix Results (`2026-12-20T08:47Z`)

### Root Cause of Previous 15s / 45s Timeouts
- `api.data.gov.in` tarpits Python's default `python-requests` `User-Agent` header, causing requests to hang until `ReadTimeout` even with `limit=5`.
- Adding explicit `User-Agent` and `Accept: application/json` headers resolved the hang immediately (`HTTP 200` in **0.86s–1.49s**).

### Independent Verification Results
1. **Unfiltered Paginated Test (`limit=10`, `max_pages=2`)**:
   - **Status**: `SUCCESS` (`HTTP 200`)
   - **Response Time**: `2338.2 ms` (2 pages)
   - **Records Returned**: `20` (`total=33` in dataset at retrieval time) -> parsed into `5` stations / `5` observations:
     - `Secretariat, Amaravati - APPCB`: `pm10=141.0, so2=9.0, o3=40.0` (`2026-12-20T08:30:00+00:00`)
     - `Gangineni Cheruvu, Chittoor - APPCB`: `pm10=69.0, no2=17.0, o3=38.0, co=21.0` (`2026-12-20T08:30:00+00:00`)
     - `District Court, Eluru - APPCB`: `no2=28.0, co=21.0` (`2026-12-20T08:30:00+00:00`)
     - `Rajendra Nagar North, Guntur - APPCB`: `pm10=83.0, no2=39.0` (`2026-12-20T08:30:00+00:00`)
2. **Coimbatore Filter Test (`filters[city]=Coimbatore`)**:
   - **Status**: `EMPTY_DATASET` (`HTTP 200`)
   - **Response Time**: `1080.9 ms`
   - **Records Returned**: `0` — Confirmed that `data.gov.in` resource `3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69` currently contains only Andhra Pradesh cities (`Amaravati`, `Anantapur`, `Chittoor`, `Eluru`, `Guntur`; `total=33`) and **0 Coimbatore records**. Live Coimbatore CPCB/TNPCB station data (`SIDCO Kurichi`) is retrieved via **OpenAQ v3**.


---

## 12. Separated Ground Decision & Daylight Practice-Time Methodology

1. **Ground Suitability Decision** (`clear_air/recommendation/ground_decision.py`):
   - Evaluates current ground conditions independently of future forecasts using `SUITABLE`, `CAUTION`, `POSTPONE`, and `INSUFFICIENT DATA`.
   - Enforces a strict freshness gate: when `fresh_stations == 0` and the nearest station is `Stale`, `decision` is `INSUFFICIENT DATA` and stale pollution values are withheld rather than presented as current conditions.
2. **Daylight Best Practice Time Prediction** (`clear_air/recommendation/practice_time.py`):
   - Uses actual sunrise/sunset from Open-Meteo (`daily=sunrise,sunset`, falling back to `06:00–18:00 IST` only if unavailable).
   - Evaluates overlapping candidate windows (`1h`, `2h`, `3h` durations at `30 min` or `60 min` intervals) that finish on or before sunset, ranking by full-session mean + peak AQI and confidence rather than start-hour AQI alone.
3. **Historical Pattern Analysis** (`clear_air/intelligence/historical_patterns.py`):
   - Computes hourly `p25`, `median`, `p75`, and `mean` distributions from real stored station observations (no fabrication) and reduces confidence when current observations contradict historical expectations.
