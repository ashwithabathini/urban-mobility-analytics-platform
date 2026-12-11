"""Ingestion: download Citi Bike monthly trip data -> DuckDB bronze layer.

Bronze = raw, append-only landing tables with load metadata (source file,
SHA-256 checksum, row count, loaded_at). No business logic here; cleaning
and modeling happen in dbt (silver/gold).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"
BASE_URL = "https://s3.amazonaws.com/tripdata/{month}-citibike-tripdata.zip"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ingest")

EXPECTED_COLUMNS = [
    "ride_id", "rideable_type", "started_at", "ended_at",
    "start_station_name", "start_station_id", "end_station_name", "end_station_id",
    "start_lat", "start_lng", "end_lat", "end_lng", "member_casual",
]


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_month(month: str, raw_dir: Path = RAW_DIR) -> Path:
    """Download one monthly zip (idempotent: skips if already present)."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    dest = raw_dir / f"{month}-citibike-tripdata.zip"
    if dest.exists() and dest.stat().st_size > 0:
        log.info("already downloaded: %s (%.1f MB)", dest.name, dest.stat().st_size / 1e6)
        return dest
    url = BASE_URL.format(month=month)
    log.info("downloading %s", url)
    tmp = dest.with_suffix(".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.rename(dest)
    log.info("downloaded %s (%.1f MB)", dest.name, dest.stat().st_size / 1e6)
    return dest


def extract_csvs(zip_path: Path, raw_dir: Path = RAW_DIR) -> list[Path]:
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        zf.extractall(raw_dir, members=names)
    return sorted(raw_dir / n for n in names)


def load_bronze(csv_paths: list[Path], month: str, warehouse: Path = WAREHOUSE,
                source_zip: Path | None = None) -> dict:
    """Load CSVs into bronze.raw_trips (replace that month's slice)."""
    warehouse.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(warehouse))
    con.execute("CREATE SCHEMA IF NOT EXISTS bronze")
    con.execute("""
        CREATE TABLE IF NOT EXISTS bronze.raw_trips (
            ride_id VARCHAR, rideable_type VARCHAR,
            started_at TIMESTAMP, ended_at TIMESTAMP,
            start_station_name VARCHAR, start_station_id VARCHAR,
            end_station_name VARCHAR, end_station_id VARCHAR,
            start_lat DOUBLE, start_lng DOUBLE, end_lat DOUBLE, end_lng DOUBLE,
            member_casual VARCHAR,
            _source_month VARCHAR, _loaded_at TIMESTAMP
        )""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS bronze.load_log (
            source_month VARCHAR, source_file VARCHAR, sha256 VARCHAR,
            row_count BIGINT, loaded_at TIMESTAMP
        )""")
    # idempotent reload: drop this month's previous slice first
    con.execute("DELETE FROM bronze.raw_trips WHERE _source_month = ?", [month])
    total = 0
    for csv in csv_paths:
        cols = [r[0] for r in con.execute(
            "SELECT column_name FROM (DESCRIBE SELECT * FROM read_csv_auto(?, header=true))",
            [str(csv)]).fetchall()]
        missing = [c for c in EXPECTED_COLUMNS if c not in cols]
        if missing:
            raise ValueError(f"{csv.name}: missing expected columns {missing}")
        before = con.execute("SELECT count(*) FROM bronze.raw_trips").fetchone()[0]
        # explicit types: station IDs look numeric but contain values like
        # "6569.09_" that break auto-detection
        types = ("{'ride_id':'VARCHAR','rideable_type':'VARCHAR',"
                 "'started_at':'TIMESTAMP','ended_at':'TIMESTAMP',"
                 "'start_station_name':'VARCHAR','start_station_id':'VARCHAR',"
                 "'end_station_name':'VARCHAR','end_station_id':'VARCHAR',"
                 "'start_lat':'DOUBLE','start_lng':'DOUBLE',"
                 "'end_lat':'DOUBLE','end_lng':'DOUBLE','member_casual':'VARCHAR'}")
        con.execute(f"""
            INSERT INTO bronze.raw_trips
            SELECT {', '.join(EXPECTED_COLUMNS)}, ?, now()
            FROM read_csv(?, header=true, columns={types})""", [month, str(csv)])
        after = con.execute("SELECT count(*) FROM bronze.raw_trips").fetchone()[0]
        total += after - before
        log.info("loaded %s: %d rows", csv.name, after - before)
    checksum = sha256_of(source_zip) if source_zip and source_zip.exists() else ""
    con.execute("INSERT INTO bronze.load_log VALUES (?, ?, ?, ?, now())",
                [month, source_zip.name if source_zip else "", checksum, total])
    result = {
        "month": month, "rows_loaded": total, "sha256": checksum,
        "loaded_at": datetime.now(timezone.utc).isoformat(),
        "files": [p.name for p in csv_paths],
    }
    con.close()
    log.info("bronze load complete: %s", json.dumps(result))
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--month", default="202501", help="YYYYMM to ingest")
    ap.add_argument("--warehouse", default=str(WAREHOUSE))
    args = ap.parse_args(argv)
    zip_path = download_month(args.month)
    csvs = extract_csvs(zip_path)
    result = load_bronze(csvs, args.month, Path(args.warehouse), zip_path)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
