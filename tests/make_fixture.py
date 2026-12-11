"""Create a tiny fixture warehouse so CI can run `dbt build` without
downloading the full monthly file. 60 synthetic-but-schema-real trips
across 3 days / 3 stations, incl. edge cases staging must drop."""
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]

ROWS = []
stations = [("S1", "Alpha St", 40.70, -74.00), ("S2", "Beta Ave", 40.71, -73.99),
            ("S3", "Gamma Blvd", 40.72, -73.98)]
n = 0
for day in (1, 2, 3):
    for i in range(20):
        n += 1
        s, e = stations[i % 3], stations[(i + 1) % 3]
        ROWS.append((f"ride-{n:04d}", "classic_bike",
                     f"2025-01-0{day} {8 + i % 10:02d}:00:00",
                     f"2025-01-0{day} {8 + i % 10:02d}:15:00",
                     s[1], s[0], e[1], e[0], s[2], s[3], e[2], e[3],
                     "member" if i % 4 else "casual"))
# edge cases: negative duration + missing station (staging must drop both)
ROWS.append(("ride-bad1", "classic_bike", "2025-01-01 09:00:00", "2025-01-01 08:00:00",
             "Alpha St", "S1", "Beta Ave", "S2", 40.7, -74.0, 40.71, -73.99, "member"))
ROWS.append(("ride-bad2", "classic_bike", "2025-01-01 09:00:00", "2025-01-01 09:10:00",
             None, None, "Beta Ave", "S2", None, None, 40.71, -73.99, "casual"))


def make(path: Path = ROOT / "data" / "warehouse.duckdb") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = duckdb.connect(str(path))
    con.execute("CREATE SCHEMA bronze")
    con.execute("""CREATE TABLE bronze.raw_trips (
        ride_id VARCHAR, rideable_type VARCHAR, started_at TIMESTAMP,
        ended_at TIMESTAMP, start_station_name VARCHAR, start_station_id VARCHAR,
        end_station_name VARCHAR, end_station_id VARCHAR, start_lat DOUBLE,
        start_lng DOUBLE, end_lat DOUBLE, end_lng DOUBLE, member_casual VARCHAR,
        _source_month VARCHAR, _loaded_at TIMESTAMP)""")
    con.executemany(
        "INSERT INTO bronze.raw_trips VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'202501',now())",
        ROWS)
    con.close()
    return path


if __name__ == "__main__":
    print("fixture warehouse:", make())
