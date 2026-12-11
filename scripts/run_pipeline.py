"""Run the full platform locally, end to end (same steps as the Airflow DAG)."""
import argparse, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def run(cmd, cwd=ROOT):
    print("\n$"," ".join(cmd)); subprocess.run(cmd, cwd=cwd, check=True)
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--months", nargs="+", default=["202409","202410","202411","202412","202501"])
    a = ap.parse_args(); py = sys.executable
    for m in a.months:
        run([py, "-m", "ingestion.ingest", "--month", m])
    run([str(Path(py).parent / "dbt"), "build", "--profiles-dir", "."], cwd=ROOT / "dbt")
    run([py, "-m", "quality.checks"])
    run([py, "-m", "ml.forecast"])
    run([py, "-m", "experimentation.ab_test"])
    run([py, "-m", "dashboard.build_dashboard"])
    print("\nPipeline complete.")
if __name__ == "__main__":
    main()
