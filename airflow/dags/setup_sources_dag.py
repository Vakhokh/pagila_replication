import os
import subprocess
from datetime import datetime

from airflow.decorators import dag, task
from airflow.hooks.base import BaseHook


def _run_psql(conn, args: list[str]) -> None:
    """Execute a psql command against the target Airflow connection."""
    if not all([conn.host, conn.login, conn.schema]):
        raise ValueError(
            f"Connection '{conn.conn_id}' must define host, login, and schema (database name)."
        )

    cmd = [
        "psql",
        "-h", conn.host,
        "-p", str(conn.port or 5432),
        "-U", conn.login,
        "-d", conn.schema,
        "-v", "ON_ERROR_STOP=1",
        "-q",
        *args,
    ]
    env = {**os.environ, "PGPASSWORD": conn.password or ""}
    try:
        result = subprocess.run(cmd, env=env, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        if exc.stdout:
            print(exc.stdout)
        if exc.stderr:
            print(exc.stderr)
        raise

    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr)


@dag(
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
    tags=['infrastructure', 'sources-setup']
)
def setup_sources_dag():
    @task
    def run_database_setup(conn_id: str, db_folder: str, sql_files: list[str]) -> None:
        conn = BaseHook.get_connection(conn_id)
        base_path = f"/opt/airflow/dags/sql/{db_folder}"

        _run_psql(conn, ["-c", "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"])
        print(f"Schema 'public' reset on {conn_id}")

        for file_name in sql_files:
            file_path = f"{base_path}/{file_name}"
            _run_psql(conn, ["-f", file_path])
            print(f"Successfully executed: {file_path}")

    run_database_setup.override(task_id='setup_pagila')(
        conn_id='postgres_pagila',
        db_folder='pagila',
        sql_files=['pagila-schema.sql', 'pagila-insert-data.sql']
    )

    run_database_setup.override(task_id='setup_sakila')(
        conn_id='postgres_sakila',
        db_folder='sakila',
        sql_files=['sakila-schema.sql', 'sakila-insert-data.sql']
    )

setup_sources_dag()