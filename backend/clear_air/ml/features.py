"""Chronological feature engineering for PM2.5 and PM10 forecasting (no data leakage)."""

from __future__ import annotations

import math
from typing import List

import numpy as np
import pandas as pd

FEATURE_COLUMNS = [
    "lag_1",
    "lag_2",
    "lag_3",
    "roll_mean_3",
    "roll_mean_6",
    "hour_sin",
    "hour_cos",
    "day_of_week",
    "temperature_c",
    "relative_humidity_pct",
    "wind_speed_kmh",
]


def build_chronological_features(df: pd.DataFrame, target_col: str) -> pd.DataFrame:
    """Build lag, rolling, calendar, and weather features sorted strictly by timestamp.

    Expects columns: ['observed_at', target_col] and optional weather columns.
    """
    if df.empty or target_col not in df.columns:
        return pd.DataFrame()

    work = df.copy()
    work["observed_at"] = pd.to_datetime(work["observed_at"], utc=True)
    work = work.sort_values("observed_at").reset_index(drop=True)

    # Strictly causal lags & rolling means (shifted by 1 so target is never in features)
    work["lag_1"] = work[target_col].shift(1)
    work["lag_2"] = work[target_col].shift(2)
    work["lag_3"] = work[target_col].shift(3)
    work["roll_mean_3"] = work[target_col].shift(1).rolling(window=3, min_periods=1).mean()
    work["roll_mean_6"] = work[target_col].shift(1).rolling(window=6, min_periods=1).mean()

    hours = work["observed_at"].dt.hour + work["observed_at"].dt.minute / 60.0
    work["hour_sin"] = np.sin(2.0 * math.pi * hours / 24.0)
    work["hour_cos"] = np.cos(2.0 * math.pi * hours / 24.0)
    work["day_of_week"] = work["observed_at"].dt.dayofweek.astype(float)

    for col, default_val in [
        ("temperature_c", 25.0),
        ("relative_humidity_pct", 60.0),
        ("wind_speed_kmh", 8.0),
    ]:
        if col not in work.columns:
            work[col] = default_val
        else:
            work[col] = pd.to_numeric(work[col], errors="coerce").ffill().fillna(default_val)

    work = work.dropna(subset=["lag_1", "lag_2", "lag_3", target_col]).reset_index(drop=True)
    return work


def make_inference_feature_row(
    recent_values: List[float],
    target_hour: int,
    day_of_week: int,
    temperature_c: float = 25.0,
    relative_humidity_pct: float = 60.0,
    wind_speed_kmh: float = 8.0,
) -> pd.DataFrame:
    """Create a single-row DataFrame matching FEATURE_COLUMNS for inference."""
    vals = [v for v in recent_values if v is not None]
    if not vals:
        raise ValueError("At least one recent value is required for inference.")
    lag_1 = vals[-1]
    lag_2 = vals[-2] if len(vals) >= 2 else lag_1
    lag_3 = vals[-3] if len(vals) >= 3 else lag_2
    roll_3 = float(np.mean(vals[-3:]))
    roll_6 = float(np.mean(vals[-6:]))

    row = {
        "lag_1": lag_1,
        "lag_2": lag_2,
        "lag_3": lag_3,
        "roll_mean_3": roll_3,
        "roll_mean_6": roll_6,
        "hour_sin": math.sin(2.0 * math.pi * target_hour / 24.0),
        "hour_cos": math.cos(2.0 * math.pi * target_hour / 24.0),
        "day_of_week": float(day_of_week),
        "temperature_c": float(temperature_c),
        "relative_humidity_pct": float(relative_humidity_pct),
        "wind_speed_kmh": float(wind_speed_kmh),
    }
    return pd.DataFrame([row])[FEATURE_COLUMNS]
