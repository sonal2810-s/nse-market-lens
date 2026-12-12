"""Optional Apache Airflow DAG for NSE Market Lens daily ELT & validation."""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

DEFAULT_ARGS = {
    "owner": "nse-market-lens",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="nse_market_lens_daily",
    default_args=DEFAULT_ARGS,
    description="Daily incremental NSE ingestion, DQ gates, SQL star schema, analytics, and validation",
    schedule="30 10 * * 1-5",  # 10:30 UTC = 16:00 IST (Mon-Fri)
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["nse", "equities", "postgres", "analytics"],
) as dag:
    apply_sql = BashOperator(
        task_id="apply_sql_schemas",
        bash_command="python scripts/apply_sql.py --up-to 6",
    )

    ingest_and_dq = BashOperator(
        task_id="ingest_and_dq_checks",
        bash_command="python -m ingestion.ingest",
    )

    build_models = BashOperator(
        task_id="build_sql_star_schema",
        bash_command="python -m analytics.build_models",
    )

    run_analytics = BashOperator(
        task_id="compute_analytics_marts",
        bash_command="python -m analytics.run_analytics",
    )

    validate_marts = BashOperator(
        task_id="validate_marts",
        bash_command="python -m analytics.validate",
    )

    apply_sql >> ingest_and_dq >> build_models >> run_analytics >> validate_marts
