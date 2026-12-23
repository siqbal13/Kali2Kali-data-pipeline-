from __future__ import annotations

from datetime import datetime
import logging
import os
from pathlib import Path
import subprocess
import sys

from airflow import DAG
from airflow.exceptions import AirflowException
from airflow.models.param import Param
from airflow.operators.python import PythonOperator
from airflow.utils.trigger_rule import TriggerRule


PROJECT_ROOT = Path(os.environ.get("K2KALI_PROJECT_ROOT", "/opt/k2kali"))
RAW_ROOT = (PROJECT_ROOT / "data" / "raw").resolve()
DAG_ID = "k2kali_wuenic_pipeline"


def ingest(**context) -> str:
    dag_run = context.get("dag_run")
    run_conf = dag_run.conf if dag_run and dag_run.conf else {}
    if (
        context.get("params", {}).get("test_fail_before_ingest") is True
        or run_conf.get("test_fail_before_ingest") is True
    ):
        raise AirflowException(
            "Safe test failure requested before ingest; no API request, file write, "
            "or database change was made."
        )

    from k2kali.ingestion import download_wuenic_data

    run_dir = download_wuenic_data(RAW_ROOT)
    logging.info("Saved source responses to %s", run_dir)
    return str(run_dir)


def load(ti) -> dict[str, int]:
    from k2kali.ingestion import load_run

    run_path_value = ti.xcom_pull(task_ids="ingest")
    if not run_path_value:
        raise AirflowException("Ingest did not return a raw-run path.")
    run_path = Path(run_path_value).resolve()
    if not run_path.is_relative_to(RAW_ROOT):
        raise AirflowException("Ingest returned a path outside the configured raw-data directory.")

    result = load_run(run_path, env_file=PROJECT_ROOT / ".env")
    logging.info(
        "Load result: %s source rows upserted; %s database rows; %s duplicate keys.",
        result["loaded_rows"],
        result["database_rows"],
        result["duplicate_keys"],
    )
    if result["duplicate_keys"] != 0:
        raise AirflowException(
            f"Load found {result['duplicate_keys']} duplicate database keys."
        )
    return result


def _run_dbt(command: str) -> None:
    subprocess.run(
        [sys.executable, "scripts/dbt.py", command],
        cwd=PROJECT_ROOT,
        check=True,
    )


def dbt_build() -> None:
    _run_dbt("build")


def quality_checks() -> None:
    from k2kali.docker_db import read_settings
    from k2kali.storage import connected, duplicate_key_count, observation_count

    _run_dbt("test")
    settings = read_settings(PROJECT_ROOT / ".env")
    with connected(settings) as connection, connection:
        rows = observation_count(connection)
        duplicates = duplicate_key_count(connection)
    logging.info("Final quality check: %s rows; %s duplicate keys.", rows, duplicates)
    if duplicates != 0:
        raise AirflowException(f"Quality check found {duplicates} duplicate database keys.")


with DAG(
    dag_id=DAG_ID,
    description="Download WHO WUENIC data, load it, build dbt models, then test quality.",
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    default_args={"owner": "k2kali", "retries": 0},
    params={
        "test_fail_before_ingest": Param(
            False,
            type="boolean",
            description="Safe test only: fail before download or database writes.",
        )
    },
    tags=["k2kali", "local"],
) as dag:
    ingest_task = PythonOperator(
        task_id="ingest",
        python_callable=ingest,
    )
    load_task = PythonOperator(
        task_id="load",
        python_callable=load,
        trigger_rule=TriggerRule.ALL_SUCCESS,
    )
    dbt_build_task = PythonOperator(
        task_id="dbt_build",
        python_callable=dbt_build,
        trigger_rule=TriggerRule.ALL_SUCCESS,
    )
    quality_checks_task = PythonOperator(
        task_id="quality_checks",
        python_callable=quality_checks,
        trigger_rule=TriggerRule.ALL_SUCCESS,
    )

    ingest_task >> load_task >> dbt_build_task >> quality_checks_task
