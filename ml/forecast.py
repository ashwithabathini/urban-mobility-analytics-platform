"""Demand forecasting: system-wide daily trip volume.

Time-based split (last 7 days = test). Models:
  * seasonal-naive baseline (same weekday last week)
  * GradientBoostingRegressor on calendar + lag features
Honest metrics (MAE / RMSE / R2) written to ml/results.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"
FEATURES = ["dow", "is_weekend", "day_of_month", "month", "trend",
            "lag_1", "lag_2", "lag_7", "lag_14",
            "rolling_7_mean", "rolling_7_std", "rolling_28_mean"]


def load_daily(warehouse: Path = WAREHOUSE) -> pd.DataFrame:
    con = duckdb.connect(str(warehouse), read_only=True)
    df = con.execute("""
        SELECT trip_date AS date, count(*) AS trips,
               sum(CASE WHEN rider_type='member' THEN 1 ELSE 0 END) AS member_trips
        FROM main.fact_trips GROUP BY 1 ORDER BY 1""").df()
    con.close()
    df["date"] = pd.to_datetime(df["date"])
    return df


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy().sort_values("date").reset_index(drop=True)
    out["dow"] = out["date"].dt.day_of_week
    out["is_weekend"] = (out["dow"] >= 5).astype(int)
    out["day_of_month"] = out["date"].dt.day
    out["month"] = out["date"].dt.month
    out["trend"] = np.arange(len(out))
    out["lag_1"] = out["trips"].shift(1)
    out["lag_2"] = out["trips"].shift(2)
    out["lag_7"] = out["trips"].shift(7)
    out["lag_14"] = out["trips"].shift(14)
    out["rolling_7_mean"] = out["trips"].shift(1).rolling(7).mean()
    out["rolling_7_std"] = out["trips"].shift(1).rolling(7).std()
    out["rolling_28_mean"] = out["trips"].shift(1).rolling(28).mean()
    return out.dropna().reset_index(drop=True)


def metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return {
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 1),
        "rmse": round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 1),
        "r2": round(float(r2_score(y_true, y_pred)), 3),
        "mape_pct": round(float(np.mean(np.abs((y_true - y_pred) / y_true)) * 100), 2),
    }


def train_and_evaluate(df: pd.DataFrame, test_days: int = 14) -> dict:
    feat = add_features(df)
    train, test = feat.iloc[:-test_days], feat.iloc[-test_days:]
    baseline_pred = test["lag_7"].values  # seasonal naive
    model = GradientBoostingRegressor(random_state=42, n_estimators=300,
                                  learning_rate=0.05, max_depth=3, subsample=0.9)
    model.fit(train[FEATURES], train["trips"])
    model_pred = model.predict(test[FEATURES])
    return {
        "target": "system-wide daily trips",
        "train_days": int(len(train)), "test_days": int(len(test)),
        "test_period": [str(test["date"].min().date()), str(test["date"].max().date())],
        "features": FEATURES,
        "seasonal_naive_baseline": metrics(test["trips"].values, baseline_pred),
        "gradient_boosting": metrics(test["trips"].values, model_pred),
        "feature_importance": {
            f: round(float(v), 3)
            for f, v in sorted(zip(FEATURES, model.feature_importances_),
                               key=lambda x: -x[1])},
        "test_predictions": [
            {"date": str(d.date()), "actual": int(a),
             "baseline_pred": int(b), "model_pred": int(round(m))}
            for d, a, b, m in zip(test["date"], test["trips"], baseline_pred, model_pred)],
    }


if __name__ == "__main__":
    results = train_and_evaluate(load_daily())
    out = ROOT / "ml" / "results.json"
    out.write_text(json.dumps(results, indent=2))
    print(json.dumps({k: results[k] for k in
                      ("train_days", "test_days", "seasonal_naive_baseline",
                       "gradient_boosting")}, indent=2))
