"""Official CPCB National Air Quality Index (NAQI) breakpoints and sub-index calculation.

Reference: Central Pollution Control Board (CPCB), India — National Air Quality Index.
Note: CPCB AQI is the maximum of available pollutant sub-indices (when >= 3 pollutants
with at least PM2.5 or PM10 are available, or computed on available PM2.5/PM10 with an
explicit limitation note when fewer than 3 pollutants are present).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from clear_air.schemas import Pollutants

# Breakpoints: (C_low, C_high, I_low, I_high)
# Units: PM2.5, PM10, NO2, SO2, O3 in ug/m3; CO in mg/m3
CPCB_BREAKPOINTS: Dict[str, List[Tuple[float, float, int, int]]] = {
    "pm25": [
        (0.0, 30.0, 0, 50),
        (30.0, 60.0, 51, 100),
        (60.0, 90.0, 101, 200),
        (90.0, 120.0, 201, 300),
        (120.0, 250.0, 301, 400),
        (250.0, 500.0, 401, 500),
    ],
    "pm10": [
        (0.0, 50.0, 0, 50),
        (50.0, 100.0, 51, 100),
        (100.0, 250.0, 101, 200),
        (250.0, 350.0, 201, 300),
        (350.0, 430.0, 301, 400),
        (430.0, 600.0, 401, 500),
    ],
    "no2": [
        (0.0, 40.0, 0, 50),
        (40.0, 80.0, 51, 100),
        (80.0, 180.0, 101, 200),
        (180.0, 280.0, 201, 300),
        (280.0, 400.0, 301, 400),
        (400.0, 800.0, 401, 500),
    ],
    "so2": [
        (0.0, 40.0, 0, 50),
        (40.0, 80.0, 51, 100),
        (80.0, 380.0, 101, 200),
        (380.0, 800.0, 201, 300),
        (800.0, 1600.0, 301, 400),
        (1600.0, 2400.0, 401, 500),
    ],
    "o3": [
        (0.0, 50.0, 0, 50),
        (50.0, 100.0, 51, 100),
        (100.0, 168.0, 101, 200),
        (168.0, 208.0, 201, 300),
        (208.0, 748.0, 301, 400),
        (748.0, 1000.0, 401, 500),
    ],
    "co": [
        (0.0, 1.0, 0, 50),
        (1.0, 2.0, 51, 100),
        (2.0, 10.0, 101, 200),
        (10.0, 17.0, 201, 300),
        (17.0, 34.0, 301, 400),
        (34.0, 50.0, 401, 500),
    ],
}


def compute_sub_index(pollutant: str, concentration: float) -> Optional[float]:
    """Compute CPCB sub-index for a single pollutant concentration."""
    if concentration is None or concentration < 0:
        return None
    bps = CPCB_BREAKPOINTS.get(pollutant.lower())
    if not bps:
        return None

    for c_low, c_high, i_low, i_high in bps:
        if concentration <= c_high:
            if c_high == c_low:
                return float(i_high)
            sub = ((i_high - i_low) / (c_high - c_low)) * (concentration - c_low) + i_low
            return round(sub, 1)

    # Above highest breakpoint cap at 500
    return 500.0


def compute_cpcb_aqi(pollutants: Pollutants) -> Tuple[Optional[float], str, List[str]]:
    """Compute CPCB AQI from available pollutants.

    Returns (aqi_value, basis_description, limitations).
    """
    sub_indices: Dict[str, float] = {}
    for field in ("pm25", "pm10", "no2", "so2", "o3", "co"):
        val = getattr(pollutants, field, None)
        if val is not None:
            sub = compute_sub_index(field, val)
            if sub is not None:
                sub_indices[field] = sub

    if not sub_indices:
        return None, "unavailable", ["No pollutant concentrations available for AQI calculation."]

    limitations: List[str] = []
    has_pm = "pm25" in sub_indices or "pm10" in sub_indices
    if len(sub_indices) < 3 or not has_pm:
        limitations.append(
            f"CPCB AQI ideally requires >=3 pollutants including PM2.5/PM10; "
            f"computed from {len(sub_indices)} available pollutant(s): {', '.join(sorted(sub_indices.keys()))}."
        )

    dominant_pol = max(sub_indices, key=lambda k: sub_indices[k])
    aqi = round(sub_indices[dominant_pol], 1)
    basis = f"cpcb_subindex(max={dominant_pol}, n={len(sub_indices)})"
    return aqi, basis, limitations


def categorize_cpcb_aqi(aqi: Optional[float]) -> str:
    """Return official CPCB AQI category string."""
    if aqi is None:
        return "Unavailable"
    if aqi <= 50:
        return "Good"
    if aqi <= 100:
        return "Satisfactory"
    if aqi <= 200:
        return "Moderate"
    if aqi <= 300:
        return "Poor"
    if aqi <= 400:
        return "Very Poor"
    return "Severe"
