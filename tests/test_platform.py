import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experimentation.ab_test import required_sample_size, two_proportion_ztest
from ingestion.ingest import EXPECTED_COLUMNS, load_bronze, sha256_of
from ml.forecast import add_features, metrics, train_and_evaluate
from quality.checks import run_checks
from tests.make_fixture import make as make_fixture


@pytest.fixture()
def fixture_warehouse(tmp_path):
    return make_fixture(tmp_path / "wh.duckdb")


# ---------- ingestion ----------
def test_sha256_stable(tmp_path):
    p = tmp_path / "a.txt"; p.write_text("hello")
    assert sha256_of(p) == sha256_of(p) and len(sha256_of(p)) == 64


def test_load_bronze_roundtrip(tmp_path):
    csv = tmp_path / "trips.csv"
    pd.DataFrame([{
        "ride_id": "r1", "rideable_type": "classic_bike",
        "started_at": "2025-01-01 08:00:00", "ended_at": "2025-01-01 08:10:00",
        "start_station_name": "A", "start_station_id": "S1",
        "end_station_name": "B", "end_station_id": "S2",
        "start_lat": 40.7, "start_lng": -74.0, "end_lat": 40.71, "end_lng": -73.99,
        "member_casual": "member",
    }]).to_csv(csv, index=False)
    wh = tmp_path / "wh.duckdb"
    res = load_bronze([csv], "202501", wh)
    assert res["rows_loaded"] == 1
    # idempotent reload replaces, not duplicates
    res2 = load_bronze([csv], "202501", wh)
    con = duckdb.connect(str(wh), read_only=True)
    assert con.execute("SELECT count(*) FROM bronze.raw_trips").fetchone()[0] == 1
    assert res2["rows_loaded"] == 1


def test_load_bronze_rejects_schema_drift(tmp_path):
    csv = tmp_path / "bad.csv"
    pd.DataFrame([{"ride_id": "r1"}]).to_csv(csv, index=False)
    with pytest.raises(ValueError, match="missing expected columns"):
        load_bronze([csv], "202501", tmp_path / "wh.duckdb")


def test_expected_columns_cover_source():
    assert "ride_id" in EXPECTED_COLUMNS and len(EXPECTED_COLUMNS) == 13


# ---------- quality ----------
def test_quality_checks_on_fixture(fixture_warehouse):
    report = run_checks(fixture_warehouse)
    names = {c["check"] for c in report["checks"]}
    assert {"bronze_row_count", "duplicate_ride_ids", "schema_drift"} <= names
    by_name = {c["check"]: c for c in report["checks"]}
    assert by_name["bronze_row_count"]["value"] == 62
    assert by_name["duplicate_ride_ids"]["passed"]
    # fixture deliberately contains 1 negative-duration row
    assert not by_name["negative_durations"]["passed"]


# ---------- ML ----------
def test_add_features_lags():
    df = pd.DataFrame({"date": pd.date_range("2025-01-01", periods=60),
                       "trips": range(100, 160), "member_trips": range(50, 110)})
    feat = add_features(df)
    assert (feat["lag_7"] == feat["trips"] - 7).all()
    assert feat["rolling_7_mean"].notna().all()


def test_metrics_perfect_prediction():
    m = metrics([10, 20, 30], [10, 20, 30])
    assert m["mae"] == 0 and m["r2"] == 1.0


def test_train_and_evaluate_shape():
    import numpy as np
    rng = np.random.default_rng(0)
    days = 60
    df = pd.DataFrame({
        "date": pd.date_range("2025-01-01", periods=days),
        "trips": (1000 + 200 * np.sin(np.arange(days) * 2 * np.pi / 7)
                  + rng.normal(0, 30, days)).astype(int),
        "member_trips": [500] * days})
    res = train_and_evaluate(df, test_days=7)
    assert res["test_days"] == 7 and len(res["test_predictions"]) == 7
    assert res["gradient_boosting"]["mae"] > 0
    assert abs(sum(res["feature_importance"].values()) - 1.0) < 0.01


# ---------- A/B testing ----------
def test_sample_size_increases_for_smaller_mde():
    assert required_sample_size(0.02, 0.05) > required_sample_size(0.02, 0.20)


def test_ztest_detects_large_effect():
    r = two_proportion_ztest(200, 10000, 300, 10000)
    assert r["significant_at_0.05"] and r["relative_lift_pct"] == 50.0


def test_ztest_null_effect_not_significant():
    r = two_proportion_ztest(200, 10000, 205, 10000)
    assert not r["significant_at_0.05"]
    assert r["ci95_absolute"][0] < 0 < r["ci95_absolute"][1]


# ---------- DAG ----------
def test_dag_parses_and_wires_tasks():
    import ast
    src = (Path(__file__).resolve().parents[1] / "dags" / "urban_mobility_dag.py").read_text()
    tree = ast.parse(src)  # syntax-valid even without Airflow installed
    assert "urban_mobility_monthly" in src
    for task in ("ingest_bronze", "dbt_build_and_test", "data_quality_checks",
                 "train_demand_forecast", "refresh_dashboard_and_extracts"):
        assert task in src
    assert isinstance(tree, ast.Module)
