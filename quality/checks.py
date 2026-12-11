"""Data-quality checks over the DuckDB warehouse.

Checks: freshness, completeness (null rates), duplicates, schema drift,
referential sanity, value ranges. Emits docs/quality_report.json + .md
with real numbers from the actual warehouse.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"

EXPECTED_BRONZE_COLUMNS = {
    "ride_id", "rideable_type", "started_at", "ended_at",
    "start_station_name", "start_station_id", "end_station_name", "end_station_id",
    "start_lat", "start_lng", "end_lat", "end_lng", "member_casual",
}


def run_checks(warehouse: Path = WAREHOUSE) -> dict:
    con = duckdb.connect(str(warehouse), read_only=True)
    checks: list[dict] = []

    def add(name, passed, detail, value=None):
        checks.append({"check": name, "passed": bool(passed),
                       "detail": detail, "value": value})

    total = con.execute("SELECT count(*) FROM bronze.raw_trips").fetchone()[0]
    add("bronze_row_count", total > 0, f"{total:,} raw trips in bronze", total)

    mn, mx = con.execute(
        "SELECT min(started_at), max(started_at) FROM bronze.raw_trips").fetchone()
    add("freshness_range", mn is not None,
        f"trip start range {mn} .. {mx}", {"min": str(mn), "max": str(mx)})

    dup = con.execute("""
        SELECT count(*) FROM (SELECT ride_id FROM bronze.raw_trips
                              GROUP BY ride_id HAVING count(*) > 1)""").fetchone()[0]
    add("duplicate_ride_ids", dup == 0, f"{dup} duplicated ride_id values", dup)

    for col in ["ride_id", "started_at", "ended_at", "start_station_id",
                "end_station_id", "member_casual"]:
        nulls = con.execute(
            f"SELECT count(*) FROM bronze.raw_trips WHERE {col} IS NULL").fetchone()[0]
        pct = round(100.0 * nulls / total, 3) if total else 0.0
        add(f"completeness_{col}", pct < 5.0,
            f"{nulls:,} nulls ({pct}% of rows)", {"nulls": nulls, "pct": pct})

    cols = {r[0] for r in con.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema='bronze' AND table_name='raw_trips'").fetchall()}
    drift = EXPECTED_BRONZE_COLUMNS - cols
    add("schema_drift", not drift,
        "all expected bronze columns present" if not drift else f"missing {sorted(drift)}")

    bad_dur = con.execute(
        "SELECT count(*) FROM bronze.raw_trips WHERE ended_at < started_at").fetchone()[0]
    add("negative_durations", bad_dur == 0, f"{bad_dur} trips end before they start", bad_dur)

    riders = [r[0] for r in con.execute(
        "SELECT DISTINCT member_casual FROM bronze.raw_trips ORDER BY 1").fetchall()]
    add("rider_type_domain", set(riders) <= {"member", "casual"},
        f"member_casual values: {riders}", riders)

    # gold-layer reconciliation (only if dbt has run)
    tables = {r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()}
    if "fact_trips" in tables:
        fact = con.execute("SELECT count(*) FROM main.fact_trips").fetchone()[0]
        add("fact_reconciliation", 0 < fact <= total,
            f"fact_trips {fact:,} rows vs bronze {total:,} "
            f"({round(100.0*fact/total,2)}% retained after cleaning)",
            {"fact_rows": fact, "retained_pct": round(100.0 * fact / total, 2)})
        orphans = con.execute("""
            SELECT count(*) FROM main.fact_trips f
            LEFT JOIN main.dim_station s ON f.start_station_id = s.station_id
            WHERE s.station_id IS NULL""").fetchone()[0]
        add("fact_station_fk", orphans == 0,
            f"{orphans} fact rows with unmatched start station", orphans)

    con.close()
    passed = sum(c["passed"] for c in checks)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "warehouse": str(warehouse),
        "checks_passed": passed, "checks_total": len(checks),
        "checks": checks,
    }


def write_report(report: dict, out_dir: Path = ROOT / "docs") -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    jpath = out_dir / "quality_report.json"
    jpath.write_text(json.dumps(report, indent=2))
    lines = [
        "# Data Quality Report", "",
        f"Generated: {report['generated_at']}  ",
        f"Result: **{report['checks_passed']}/{report['checks_total']} checks passed**", "",
        "| Check | Status | Detail |", "|---|---|---|",
    ]
    for c in report["checks"]:
        lines.append(f"| {c['check']} | {'PASS' if c['passed'] else 'FAIL'} | {c['detail']} |")
    mpath = out_dir / "quality_report.md"
    mpath.write_text("\n".join(lines) + "\n")
    return jpath, mpath


if __name__ == "__main__":
    r = run_checks()
    write_report(r)
    print(json.dumps({k: r[k] for k in ("checks_passed", "checks_total")}))
    for c in r["checks"]:
        print(("PASS" if c["passed"] else "FAIL"), c["check"], "-", c["detail"])
