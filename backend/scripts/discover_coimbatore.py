"""Discover real cricket grounds in Coimbatore via OpenStreetMap Overpass API and test Open-Meteo."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clear_air.providers.overpass import OverpassGroundProvider
from clear_air.providers.open_meteo import OpenMeteoProvider
from clear_air.providers.openaq import OpenAQProvider
from clear_air.providers.cpcb import CPCBProvider


def main() -> None:
    print("=== 1. Discovering Cricket Grounds in Coimbatore via Overpass API ===")
    overpass = OverpassGroundProvider()
    grounds = overpass.discover_cricket_grounds(
        south=10.90, west=76.85, north=11.15, east=77.12, include_untagged_pitches=True
    )
    print(f"Found {len(grounds)} candidate sports/cricket facilities:")
    for g in grounds:
        print(f"  - {g['name']} | lat={g['latitude']}, lon={g['longitude']} | sport={g['sport']} | verified={g['sport_verified']} | osm={g['osm_id']}")

    if grounds:
        sample = grounds[0]
        print(f"\n=== 2. Testing Open-Meteo Weather for {sample['name']} ===")
        meteo = OpenMeteoProvider()
        curr, hourly, err = meteo.fetch_weather(sample["latitude"], sample["longitude"], forecast_hours=6)
        if err:
            print(f"  Open-Meteo error: {err}")
        elif curr:
            print(f"  Current: temp={curr.temperature_c}C, RH={curr.relative_humidity_pct}%, wind={curr.wind_speed_kmh}km/h, time={curr.observed_at.isoformat()}")
            print(f"  Hourly forecast points: {len(hourly)}")

    print("\n=== 3. Checking OpenAQ & CPCB Provider Status ===")
    oaq = OpenAQProvider()
    _, _, oaq_health = oaq.fetch_observations(11.028, 77.027, radius_km=25.0, city="Coimbatore")
    print(f"  OpenAQ: status={oaq_health.status}, msg={oaq_health.last_error}")

    cpcb = CPCBProvider()
    _, _, cpcb_health = cpcb.fetch_observations(11.028, 77.027, radius_km=25.0, city="Coimbatore")
    print(f"  CPCB:   status={cpcb_health.status}, msg={cpcb_health.last_error}")


if __name__ == "__main__":
    main()
