# Urban Mobility Analytics Platform

An end-to-end analytics platform over **18.2M real NYC Citi Bike trips**
(Sep 2024 – Jan 2025): ingestion → dbt star-schema warehouse → data-quality
checks → demand forecasting → A/B test design & analysis → BI dashboard and
Tableau/Power BI-ready extracts, orchestrated by Airflow and tested in CI.

Built by **Ashwitha Bathini** (MS Data Science, University of Memphis).

## Headline results (from the actual run)

| Layer | Result |
|---|---|
| Ingestion | **18,293,732** raw trips landed in bronze across 5 monthly files, each SHA-256 checksummed and logged |
| Warehouse | dbt: **8 models, 21 data tests — 29/29 PASS**; fact table 18,233,578 trips (99.67% retained after documented cleaning) across 2,263 stations |
| Data quality | **13/14 checks pass**; the one failure is real — 319 trips end before they start in the source data (dropped in staging, flagged in the report) |
| Forecasting | Gradient boosting cuts daily-demand MAE **48% vs seasonal-naive baseline** (12,695 vs 24,376 trips/day; MAPE 23.9% vs 42.0%) on a held-out 14-day window |
| Experimentation | Powered design (80,682 riders/arm for 10% MDE at 2% baseline); simulated readout: +18.7% relative lift, p ≈ 5×10⁻⁷, guardrail clean — simulation clearly labelled, population volumes real |
| Tests | **12 pytest tests pass**; GitHub Actions runs pytest + `dbt build` on a fixture warehouse |

## Business questions answered

- **Where is demand concentrated?** Top departure station: W 21 St & 6 Ave
  (67,779 departures in 5 months), followed by Lafayette St & E 8 St (59,764).
- **When does the system peak?** Weekdays at 17:00 (1.32M trips in that hour
  across the period — classic commute shape, secondary 08:00 peak); weekends
  peak mid-afternoon at 15:00.
- **How do members and casual riders differ?** Members are 82.9% of trips
  with shorter rides (median 8.0 min); casual riders ride longer
  (median 12.1 min) and take round trips ~2.7× as often (3.97% vs 1.45%) —
  leisure behaviour vs commuting.
- **Which stations need rebalancing?** Net-flow mart flags chronic sinks
  (Broadway & W 51 St, +2,834 net arrivals) and sources
  (Broadway & W 56 St, −4,226 net) over the period.
- **How seasonal is demand?** Monthly volume falls from 5.13M trips
  (Oct 2024) to 2.12M (Jan 2025) — a 59% winter drop the forecast model has
  to learn from trend + rolling features.
- **Would a casual-rider membership offer pay off?** Designed and powered
  experiment in `experimentation/` (simulated outcome, real population:
  3,125,173 casual trips = 17.1% of volume).

## Architecture

```mermaid
flowchart LR
    A[Citi Bike public S3<br/>monthly trip files] --> B[Python ingestion<br/>checksum + load log]
    B --> C[(DuckDB bronze<br/>raw_trips)]
    C --> D[dbt staging<br/>clean + type]
    D --> E[Star schema<br/>fact_trips + dims]
    E --> F[Marts<br/>demand / behaviour / peak hours]
    F --> G[Quality checks<br/>report JSON + MD]
    F --> H[ML forecast<br/>scikit-learn]
    F --> I[A/B test<br/>design + readout]
    F --> J[HTML dashboard +<br/>CSV extracts]
```

Airflow DAG (`dags/urban_mobility_dag.py`) wires the same steps monthly:
`ingest → dbt build → quality → forecast → dashboard`, with retries and a
source-publish sensor. `scripts/run_pipeline.py` runs it locally.

**Warehouse note:** DuckDB stands in for a cloud warehouse so the project
runs anywhere with zero setup. The dbt models use portable SQL and would run
on Snowflake or BigQuery by swapping the dbt adapter/profile — no model
changes expected beyond date-function dialect.

## Stack — and where each tool is actually used

| Skill recruiters screen for | Where it lives in this repo |
|---|---|
| SQL | All dbt models (`dbt/models/`), quality checks, mart logic |
| Python | Ingestion, quality, ML, experimentation, dashboard builder |
| dbt | Staging + star schema + marts, schema tests, 3 singular tests |
| Dimensional modeling | `fact_trips` + `dim_station` / `dim_date` / `dim_rider_type` |
| ETL/ELT pipelines | Bronze landing → silver staging → gold marts, idempotent reloads |
| Data quality testing | 21 dbt tests + 14-check quality suite (`docs/quality_report.md`) |
| Airflow | `dags/urban_mobility_dag.py` (monthly, retries, sensor) |
| ML modeling | `ml/forecast.py` — time-split evaluation vs seasonal-naive baseline |
| A/B testing | `experimentation/ab_test.py` — power analysis, z-test, CIs, guardrails |
| BI / dashboarding | `dashboard/index.html` (self-contained) + CSV extracts for Tableau/Power BI |
| CI/CD | `.github/workflows/ci.yml` — pytest + dbt build on fixture |
| Documentation | This README, model descriptions, quality report, experiment readout |

## Run it end-to-end

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/run_pipeline.py            # downloads 5 months, builds everything
pytest -q                                 # 12 tests
open dashboard/index.html                 # BI dashboard
```

Raw data (~2 GB of monthly zips) and the DuckDB file are gitignored;
aggregated extracts, reports, and results are committed.

## Project structure

```
ingestion/        download + bronze load (checksums, load log, idempotent)
dbt/              staging, star schema, marts, schema + singular tests
quality/          freshness/completeness/duplicates/schema-drift checks
ml/               demand forecast + results.json
experimentation/  A/B design, analysis, readout.md (simulation labelled)
dashboard/        self-contained HTML dashboard builder + output
dags/             Airflow DAG (production orchestration shape)
tests/            pytest suite + CI fixture warehouse builder
docs/             data-quality report (JSON + markdown)
data/extracts/    Tableau/Power BI-ready mart CSVs
scripts/          one-command local pipeline
```

## Honest limitations

- **Forecast accuracy:** MAPE 23.9% on the held-out winter fortnight.
  Daily bike demand is weather-driven and no weather features are included;
  R² is ≈ 0 on the test window because winter days have low variance around
  a shifted level — MAE/MAPE vs baseline is the meaningful comparison.
  Weather joins and station-level models are the obvious next step.
- **A/B test is simulated.** Population volumes are real; conversions are
  drawn from a seeded simulation with a stated true effect. It demonstrates
  design/analysis correctness, not a measured treatment effect.
- **Airflow DAG is parse-verified, not run** — no Airflow deployment here;
  the identical steps run via `scripts/run_pipeline.py`.
- **DuckDB, not a cloud warehouse** (see warehouse note above). Extracts are
  provided for Tableau/Power BI; no Tableau workbook is included.
- Source data quirks handled explicitly: station IDs like `6569.09_` break
  CSV type auto-detection (explicit column types in ingestion), 319
  negative-duration trips, 0.29% missing end-station IDs.

## Data source

NYC Citi Bike trip history (public): https://s3.amazonaws.com/tripdata/
Months loaded: 202409, 202410, 202411, 202412, 202501.
