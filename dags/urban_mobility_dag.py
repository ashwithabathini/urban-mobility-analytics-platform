"""Airflow DAG: monthly Urban Mobility pipeline.

ingest (bronze) -> dbt build (silver/gold + tests) -> quality checks
-> ML forecast -> dashboard/extracts refresh.

Runs on a monthly schedule with retries. The same steps run locally via
scripts/run_pipeline.py; this DAG is the production orchestration shape.
"""
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.sensors.external_task import ExternalTaskSensor

PROJECT_DIR = "/opt/urban-mobility-analytics-platform"

default_args = {
    "owner": "data-platform",
    "retries": 2,
    "retry_delay": timedelta(minutes=10),
    "email_on_failure": False,
}

with DAG(
    dag_id="urban_mobility_monthly",
    description="Citi Bike ELT: ingest -> dbt -> quality -> ML -> dashboard",
    schedule="0 6 3 * *",          # 06:00 on the 3rd, after monthly data lands
    start_date=datetime(2025, 1, 1),
    catchup=False,
    default_args=default_args,
    tags=["analytics-engineering", "dbt", "duckdb"],
) as dag:

    wait_for_source = ExternalTaskSensor(
        task_id="wait_for_source_publish",
        external_dag_id="citibike_source_publish",
        external_task_id="publish_monthly_file",
        timeout=6 * 60 * 60,
        mode="reschedule",
        soft_fail=True,            # proceed if the upstream DAG is not deployed
    )

    ingest = BashOperator(
        task_id="ingest_bronze",
        bash_command=(
            f"cd {PROJECT_DIR} && python -m ingestion.ingest "
            "--month {{ macros.ds_format(ds, '%Y-%m-%d', '%Y%m') }}"
        ),
    )

    dbt_build = BashOperator(
        task_id="dbt_build_and_test",
        bash_command=f"cd {PROJECT_DIR}/dbt && dbt build --profiles-dir .",
    )

    quality = BashOperator(
        task_id="data_quality_checks",
        bash_command=f"cd {PROJECT_DIR} && python -m quality.checks",
    )

    forecast = BashOperator(
        task_id="train_demand_forecast",
        bash_command=f"cd {PROJECT_DIR} && python -m ml.forecast",
    )

    dashboard = BashOperator(
        task_id="refresh_dashboard_and_extracts",
        bash_command=f"cd {PROJECT_DIR} && python -m dashboard.build_dashboard",
    )

    wait_for_source >> ingest >> dbt_build >> quality >> forecast >> dashboard
