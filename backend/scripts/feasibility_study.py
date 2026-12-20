"""Empirical data feasibility study for Coimbatore (real API queries, no fabrication)."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clear_air.config import get_settings


def query_osm_grounds() -> Dict[str, Any]:
    """1. Discover cricket grounds and stadiums in Coimbatore via Overpass + Nominatim."""
    out: Dict[str, Any] = {"retrieved_at": datetime.now(timezone.utc).isoformat(), "overpass": [], "nominatim": [], "errors": []}
    overpass_url = "https://overpass-api.de/api/interpreter"
    # Tighter Coimbatore urban bbox for fast Overpass response
    q = """
    [out:json][timeout:25];
    (
      nwr["sport"="cricket"](10.90,76.88,11.10,77.08);
      nwr["leisure"="stadium"](10.90,76.88,11.10,77.08);
    );
    out center tags;
    """.strip()
    try:
        r = requests.post(overpass_url, data={"data": q}, headers={"User-Agent": "ClearAirWindow-Feasibility/1.0"}, timeout=30)
        r.raise_for_status()
        elements = r.json().get("elements", [])
        for el in elements:
            lat = el.get("lat") or (el.get("center") or {}).get("lat")
            lon = el.get("lon") or (el.get("center") or {}).get("lon")
            tags = el.get("tags") or {}
            out["overpass"].append({
                "osm_id": f"{el.get('type')}/{el.get('id')}",
                "name": tags.get("name") or "(unnamed)",
                "leisure": tags.get("leisure"),
                "sport": tags.get("sport"),
                "latitude": lat,
                "longitude": lon,
            })
    except Exception as exc:
        out["errors"].append(f"Overpass error: {exc}")

    # Nominatim verification for known campus/city grounds
    queries = [
        "Coimbatore Institute of Technology",
        "PSG College of Technology Coimbatore",
        "Nehru Stadium Coimbatore",
        "Sri Krishna College of Engineering and Technology Coimbatore",
        "Rathinam Technical Campus Coimbatore",
        "Karpagam Academy of Higher Education Coimbatore",
    ]
    for q_str in queries:
        try:
            r = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": q_str, "format": "json", "limit": 1},
                headers={"User-Agent": "ClearAirWindow-Feasibility/1.0"},
                timeout=15,
            )
            r.raise_for_status()
            res = r.json()
            if res:
                item = res[0]
                out["nominatim"].append({
                    "query": q_str,
                    "display_name": item.get("display_name"),
                    "osm_id": f"{item.get('osm_type')}/{item.get('osm_id')}",
                    "latitude": float(item["lat"]),
                    "longitude": float(item["lon"]),
                })
        except Exception as exc:
            out["errors"].append(f"Nominatim '{q_str}' error: {exc}")

    return out


def query_openaq() -> Dict[str, Any]:
    """2-5. Query OpenAQ v3 stations around Coimbatore, latest observations, and historical depth."""
    settings = get_settings()
    out: Dict[str, Any] = {
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "url": "https://api.openaq.org/v3/locations?coordinates=11.0168,76.9558&radius=25000",
        "api_key_configured": bool(settings.openaq_api_key),
        "locations": [],
        "errors": [],
    }
    if not settings.openaq_api_key:
        out["errors"].append("OPENAQ_API_KEY not configured")
        return out

    headers = {"X-API-Key": settings.openaq_api_key, "Accept": "application/json"}
    try:
        r = requests.get(
            "https://api.openaq.org/v3/locations",
            headers=headers,
            params={"coordinates": "11.0168,76.9558", "radius": 25000, "limit": 50},
            timeout=20,
        )
        r.raise_for_status()
        results = r.json().get("results", [])
    except Exception as exc:
        out["errors"].append(f"OpenAQ locations error: {exc}")
        return out

    for loc in results:
        loc_id = loc.get("id")
        sensors_info = []
        for s in loc.get("sensors") or []:
            sid = s.get("id")
            pname = ((s.get("parameter") or {}).get("name"))
            units = ((s.get("parameter") or {}).get("units"))
            # Fetch sensor historical measurements (first page + meta/found + date range)
            hist_info: Dict[str, Any] = {"sensor_id": sid, "parameter": pname, "units": units}
            try:
                mr = requests.get(
                    f"https://api.openaq.org/v3/sensors/{sid}/measurements",
                    headers=headers,
                    params={"limit": 100},
                    timeout=15,
                )
                if mr.status_code == 200:
                    mdata = mr.json()
                    meta = mdata.get("meta") or {}
                    mres = mdata.get("results") or []
                    hist_info["found_count"] = meta.get("found")
                    hist_info["sample_returned"] = len(mres)
                    if mres:
                        dates = [
                            (m.get("period") or {}).get("datetimeTo", {}).get("utc")
                            or (m.get("period") or {}).get("datetimeFrom", {}).get("utc")
                            for m in mres
                        ]
                        dates = [d for d in dates if d]
                        vals = [m.get("value") for m in mres]
                        nulls = sum(1 for v in vals if v is None)
                        hist_info["sample_min_date"] = min(dates) if dates else None
                        hist_info["sample_max_date"] = max(dates) if dates else None
                        hist_info["sample_nulls"] = nulls
                else:
                    hist_info["error"] = f"HTTP {mr.status_code}"
            except Exception as exc:
                hist_info["error"] = str(exc)
            sensors_info.append(hist_info)

        # Latest endpoint
        latest_items = []
        try:
            lr = requests.get(f"https://api.openaq.org/v3/locations/{loc_id}/latest", headers=headers, timeout=15)
            if lr.status_code == 200:
                latest_items = lr.json().get("results", [])
        except Exception as exc:
            out["errors"].append(f"OpenAQ latest {loc_id} error: {exc}")

        out["locations"].append({
            "id": loc_id,
            "name": loc.get("name"),
            "locality": loc.get("locality"),
            "provider": (loc.get("provider") or {}).get("name"),
            "owner": (loc.get("owner") or {}).get("name"),
            "coordinates": loc.get("coordinates"),
            "datetimeFirst": (loc.get("datetimeFirst") or {}).get("utc"),
            "datetimeLast": (loc.get("datetimeLast") or {}).get("utc"),
            "latest_count": len(latest_items),
            "latest_sample": latest_items[:6],
            "sensors": sensors_info,
        })

    return out


def query_cpcb() -> Dict[str, Any]:
    """2-3. Query CPCB / data.gov.in for Coimbatore."""
    settings = get_settings()
    url = f"https://api.data.gov.in/resource/{settings.cpcb_resource_id}"
    out: Dict[str, Any] = {
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "url": url,
        "api_key_configured": bool(settings.cpcb_api_key),
        "records": [],
        "errors": [],
    }
    if not settings.cpcb_api_key:
        out["errors"].append("CPCB_API_KEY not configured")
        return out

    try:
        r = requests.get(
            url,
            params={
                "api-key": settings.cpcb_api_key,
                "format": "json",
                "limit": 100,
                "filters[city]": "Coimbatore",
            },
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        out["total"] = data.get("total")
        out["count"] = data.get("count")
        out["records"] = data.get("records", [])
    except Exception as exc:
        out["errors"].append(f"CPCB API error: {exc}")
    return out


def query_open_meteo_historical() -> Dict[str, Any]:
    """7. Investigate historical weather & air-quality availability via Open-Meteo Archive."""
    out: Dict[str, Any] = {"retrieved_at": datetime.now(timezone.utc).isoformat(), "errors": []}
    # Check 30-day historical weather archive for Coimbatore (CIT coords)
    wx_url = "https://archive-api.open-meteo.com/v1/archive"
    try:
        r = requests.get(
            wx_url,
            params={
                "latitude": 11.0277,
                "longitude": 77.0274,
                "start_date": "2026-11-19",
                "end_date": "2026-12-18",
                "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m",
                "timezone": "UTC",
            },
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        hourly = data.get("hourly") or {}
        times = hourly.get("time") or []
        temps = hourly.get("temperature_2m") or []
        winds = hourly.get("wind_speed_10m") or []
        null_temps = sum(1 for v in temps if v is None)
        out["weather_archive"] = {
            "url": wx_url,
            "start_date": "2026-11-19",
            "end_date": "2026-12-18",
            "hourly_points": len(times),
            "null_temp_count": null_temps,
            "null_wind_count": sum(1 for v in winds if v is None),
        }
    except Exception as exc:
        out["errors"].append(f"Open-Meteo Archive error: {exc}")

    # Check Open-Meteo Air Quality historical/forecast (past_days=30)
    aq_url = "https://air-quality-api.open-meteo.com/v1/air-quality"
    try:
        r = requests.get(
            aq_url,
            params={
                "latitude": 10.9197,
                "longitude": 76.9597,
                "hourly": "pm10,pm2_5,nitrogen_dioxide,sulphur_dioxide,ozone",
                "past_days": 30,
                "forecast_days": 1,
                "timezone": "UTC",
            },
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        hourly = data.get("hourly") or {}
        times = hourly.get("time") or []
        pm25 = hourly.get("pm2_5") or []
        out["aq_cams_archive"] = {
            "url": aq_url,
            "hourly_points": len(times),
            "first_time": times[0] if times else None,
            "last_time": times[-1] if times else None,
            "null_pm25": sum(1 for v in pm25 if v is None),
        }
    except Exception as exc:
        out["errors"].append(f"Open-Meteo AQ error: {exc}")

    return out


def main() -> None:
    report = {
        "study_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "osm_grounds": query_osm_grounds(),
        "openaq": query_openaq(),
        "cpcb": query_cpcb(),
        "open_meteo": query_open_meteo_historical(),
    }
    out_path = Path(__file__).resolve().parent.parent / "data" / "feasibility_raw.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved raw feasibility evidence to {out_path}")
    print("OSM overpass count:", len(report["osm_grounds"]["overpass"]), "nominatim count:", len(report["osm_grounds"]["nominatim"]))
    print("OpenAQ locations:", len(report["openaq"]["locations"]), "errors:", report["openaq"]["errors"])
    print("CPCB records:", len(report["cpcb"]["records"]), "errors:", report["cpcb"]["errors"])
    print("Open-Meteo:", json.dumps(report["open_meteo"], indent=2))


if __name__ == "__main__":
    main()
