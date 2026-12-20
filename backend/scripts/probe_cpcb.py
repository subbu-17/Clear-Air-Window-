"""Independent diagnostic probe for data.gov.in CPCB API (never logs API key)."""

import sys
import time
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from clear_air.config import get_settings


def main() -> None:
    s = get_settings()
    url = f"https://api.data.gov.in/resource/{s.cpcb_resource_id}"
    tests = [
        ("small_unfiltered", {"api-key": s.cpcb_api_key, "format": "json", "limit": 5, "offset": 0}),
        ("coimbatore_filter", {"api-key": s.cpcb_api_key, "format": "json", "limit": 50, "offset": 0, "filters[city]": "Coimbatore"}),
        ("tamil_nadu_filter", {"api-key": s.cpcb_api_key, "format": "json", "limit": 50, "offset": 0, "filters[state]": "TamilNadu"}),
    ]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ClearAirWindow/1.0",
        "Accept": "application/json",
    }
    for label, params in tests:
        safe_params = {k: v for k, v in params.items() if k != "api-key"}
        print(f"\n--- [{label}] GET {url} params={safe_params} ---")
        t0 = time.perf_counter()
        try:
            r = requests.get(url, params=params, headers=headers, timeout=(10, 45))
            dt = time.perf_counter() - t0
            print(f"HTTP {r.status_code} in {dt:.2f}s (content-type={r.headers.get('content-type')})")
            data = r.json()
            recs = data.get("records", [])
            print(f"total={data.get('total')} count={data.get('count')} records_returned={len(recs)}")
            if recs:
                print("fields:", list(recs[0].keys()))
                for rec in recs[:3]:
                    print("  sample:", {k: rec.get(k) for k in ("station", "city", "state", "pollutant_id", "avg_value", "last_update")})
        except Exception as exc:
            dt = time.perf_counter() - t0
            print(f"ERROR after {dt:.2f}s: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
