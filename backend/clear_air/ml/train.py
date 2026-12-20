"""Local ML training & chronological evaluation script for PM2.5 and PM10 forecasting."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from clear_air.config import get_settings
from clear_air.db import get_repository
from clear_air.ml.features import FEATURE_COLUMNS, build_chronological_features

logger = logging.getLogger(__name__)

MIN_TRAINING_ROWS = 48


def train_and_evaluate_target(
    df: pd.DataFrame, target_col: str
) -> Tuple[Any, str, Dict[str, Any]]:
    """Train LinearRegression, RandomForest, and GradientBoosting on chronological 80/20 split."""
    feat_df = build_chronological_features(df, target_col)
    if len(feat_df) < MIN_TRAINING_ROWS:
        raise ValueError(
            f"Insufficient historical rows for {target_col}: {len(feat_df)} < {MIN_TRAINING_ROWS}."
        )

    split_idx = int(len(feat_df) * 0.8)
    train_df = feat_df.iloc[:split_idx]
    test_df = feat_df.iloc[split_idx:]

    X_train, y_train = train_df[FEATURE_COLUMNS], train_df[target_col]
    X_test, y_test = test_df[FEATURE_COLUMNS], test_df[target_col]

    candidates = {
        "linear_regression_baseline": LinearRegression(),
        "random_forest": RandomForestRegressor(
            n_estimators=80, max_depth=8, random_state=42, n_jobs=-1
        ),
        "gradient_boosting": GradientBoostingRegressor(
            n_estimators=80, max_depth=4, learning_rate=0.08, random_state=42
        ),
    }

    metrics: Dict[str, Dict[str, float]] = {}
    trained_models: Dict[str, Any] = {}

    for name, model in candidates.items():
        model.fit(X_train, y_train)
        preds = model.predict(X_test)
        mae = float(mean_absolute_error(y_test, preds))
        rmse = float(root_mean_squared_error(y_test, preds))
        metrics[name] = {
            "mae": round(mae, 3),
            "rmse": round(rmse, 3),
            "train_rows": len(train_df),
            "test_rows": len(test_df),
        }
        trained_models[name] = model

    # Select best model by lowest RMSE on chronological holdout
    best_name = min(metrics, key=lambda k: metrics[k]["rmse"])
    best_model = trained_models[best_name]
    return best_model, best_name, {"selected": best_name, "models": metrics}


def load_observations_dataframe() -> pd.DataFrame:
    """Load real (non-mock) historical observations from the configured repository."""
    repo = get_repository()
    obs_list = repo.get_recent_observations(limit_per_station=500)
    rows: List[Dict[str, Any]] = []
    for obs in obs_list:
        if obs.is_mock or obs.quality_flags.validation_errors:
            continue
        rows.append(
            {
                "station_id": obs.station_id,
                "observed_at": obs.observed_at.isoformat(),
                "pm25": obs.pollutants.pm25,
                "pm10": obs.pollutants.pm10,
            }
        )
    return pd.DataFrame(rows)


def run_training_pipeline(output_path: Path | None = None) -> Dict[str, Any]:
    settings = get_settings()
    target_path = output_path or settings.resolve_path(settings.model_path)
    df = load_observations_dataframe()

    if df.empty or len(df) < MIN_TRAINING_ROWS:
        report = {
            "status": "insufficient_historical_data",
            "ml_model_trained": False,
            "available_real_rows": len(df),
            "required_rows": MIN_TRAINING_ROWS,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "message": (
                "Insufficient real historical observations to train ML models. "
                "Run EventBridge/data_collector periodically to accumulate >= 48 chronological observations."
            ),
        }
        return report

    bundle: Dict[str, Any] = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "model_version": f"caw-ml-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}",
        "feature_columns": FEATURE_COLUMNS,
        "targets": {},
        "metrics": {},
    }

    for target in ("pm25", "pm10"):
        sub = df.dropna(subset=[target])
        if len(sub) < MIN_TRAINING_ROWS:
            continue
        model, best_name, eval_info = train_and_evaluate_target(sub, target)
        bundle["targets"][target] = {"model": model, "model_name": best_name}
        bundle["metrics"][target] = eval_info

    if not bundle["targets"]:
        return {
            "status": "insufficient_historical_data",
            "ml_model_trained": False,
            "available_real_rows": len(df),
            "required_rows": MIN_TRAINING_ROWS,
            "message": "Not enough non-null PM2.5 or PM10 rows for training.",
        }

    target_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, target_path, compress=3)
    return {
        "status": "trained",
        "ml_model_trained": True,
        "model_path": str(target_path),
        "model_version": bundle["model_version"],
        "metrics": bundle["metrics"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train Clear Air Window ML forecasting models.")
    parser.add_argument("--out", type=str, default=None, help="Output joblib path")
    args = parser.parse_args()
    res = run_training_pipeline(Path(args.out) if args.out else None)
    print(json.dumps(res, indent=2))
