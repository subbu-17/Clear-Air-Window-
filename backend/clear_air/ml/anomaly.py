"""Isolation Forest statistical anomaly detection (separate from data-quality validation)."""

from __future__ import annotations

from typing import List

import numpy as np

try:
    from sklearn.ensemble import IsolationForest
except ImportError:  # Slim Lambda runtime without scikit-learn
    IsolationForest = None  # type: ignore[assignment,misc]

from clear_air.schemas import Observation


def flag_statistical_anomalies(
    observations: List[Observation],
    contamination: float = 0.08,
) -> List[Observation]:
    """Flag statistical anomalies across observations without discarding them.

    Combines:
    1. Isolation Forest on [pm25, pm10, no2] when >= 8 valid observations exist.
    2. Spatial peer-disagreement check (> 2.5x median when >= 3 stations report).
    """
    if not observations:
        return observations

    valid_indices: List[int] = []
    matrix: List[List[float]] = []

    for idx, obs in enumerate(observations):
        if obs.quality_flags.validation_errors:
            continue
        pm25 = obs.pollutants.pm25
        pm10 = obs.pollutants.pm10
        if pm25 is None and pm10 is None:
            continue
        valid_indices.append(idx)
        matrix.append(
            [
                pm25 if pm25 is not None else (pm10 * 0.55 if pm10 is not None else 0.0),
                pm10 if pm10 is not None else (pm25 * 1.6 if pm25 is not None else 0.0),
                obs.pollutants.no2 if obs.pollutants.no2 is not None else 25.0,
            ]
        )

    if len(matrix) < 4:
        return observations

    arr = np.array(matrix, dtype=float)
    med_pm25 = float(np.median(arr[:, 0]))
    updated = list(observations)

    iso_preds = None
    iso_scores = None
    if len(matrix) >= 8 and IsolationForest is not None:
        clf = IsolationForest(contamination=contamination, random_state=42)
        iso_preds = clf.fit_predict(arr)
        iso_scores = clf.decision_function(arr)

    for pos, obs_idx in enumerate(valid_indices):
        obs = updated[obs_idx]
        reasons = list(obs.quality_flags.anomaly_reasons)
        flagged = obs.quality_flags.anomaly_flagged
        score_val = obs.quality_flags.anomaly_score

        if iso_preds is not None and iso_preds[pos] == -1:
            flagged = True
            score_val = round(float(iso_scores[pos]), 4)
            reasons.append("Isolation Forest flagged multivariate particulate/NO2 spike.")

        if med_pm25 > 0 and arr[pos, 0] > max(med_pm25 * 2.5, med_pm25 + 60.0):
            flagged = True
            reasons.append(
                f"PM2.5 ({arr[pos, 0]:.1f}) exceeds 2.5x peer median ({med_pm25:.1f})."
            )

        if flagged != obs.quality_flags.anomaly_flagged or reasons != obs.quality_flags.anomaly_reasons:
            new_flags = obs.quality_flags.model_copy(
                update={
                    "anomaly_flagged": flagged,
                    "anomaly_score": score_val,
                    "anomaly_reasons": list(dict.fromkeys(reasons)),
                }
            )
            updated[obs_idx] = obs.model_copy(update={"quality_flags": new_flags})

    return updated
