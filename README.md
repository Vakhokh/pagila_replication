# Pagila Replication project

Data engineering pipeline replicating PostgreSQL source databases (**Pagila** and **Sakila**) into **Snowflake** via **Airbyte**, with database initialization and replication verification orchestrated in **Apache Airflow**.

## Architecture Overview

1. **Source Databases (PostgreSQL)**
   - `pagila-db` (port `5433`) and `sakila-db` (port `5434`) run via `docker-compose.yaml`.
   - Initialized by the Airflow DAG [`airflow/dags/setup_sources_dag.py`](airflow/dags/setup_sources_dag.py) (`setup_sources_dag`), which loads `pagila-schema.sql`, `pagila-insert-data.sql`, `sakila-schema.sql`, and `sakila-insert-data.sql`.
2. **Snowflake Infrastructure & RBAC**
   - Configured via [`snowflake/role_setup.sql`](snowflake/role_setup.sql) (`TASK11` database, `PAGILA_RAWS` and `SAKILA_RAWS` schemas, `AIRBYTE_WH` warehouse).
   - `AIRBYTE_USER` (`AIRBYTE_ROLE`): full privileges for Airbyte ingestion.
   - `AIRFLOW_USER` (`AIRFLOW_DEV_ROLE`): read-only `SELECT` privileges across all existing **and future** tables in `TASK11.PAGILA_RAWS` and `TASK11.SAKILA_RAWS` so Full Refresh / Overwrite syncs do not break verification access.
3. **Replication (Airbyte)**
   - Replicates `pagila` -> `TASK11.PAGILA_RAWS` and `sakila` -> `TASK11.SAKILA_RAWS`.
4. **Replication Verification (Airflow)**
   - [`airflow/dags/replication_verification_dag.py`](airflow/dags/replication_verification_dag.py) (`snowflake_verification_dag`) queries `TASK11.PAGILA_RAWS` and `TASK11.SAKILA_RAWS` using the Airflow `snowflake_default` connection (configured for `AIRFLOW_USER` / `AIRFLOW_DEV_ROLE`), verifying all 15 replicated base tables per schema have non-zero row counts.

## Airbyte Replication Notes

### Manual Airbyte Sync Execution
Airbyte syncs (`postgres_pagila -> snowflake_pagila` and `Postgres_sakila -> snowflake_sakila`) are triggered **manually in the Airbyte UI** (or on Airbyte's own connection schedule) rather than through an Airflow Airbyte operator (e.g., `AirbyteTriggerSyncOperator`). Airflow is responsible for initializing the PostgreSQL source databases (`setup_sources_dag`) and verifying the replicated Snowflake tables (`snowflake_verification_dag`) after sync completion.

### Payment Partition Selection Rule
Both source schemas split payment data across a parent `payment` table and monthly child partition tables:
- **Pagila:** declarative range partitioning (`PARTITION BY RANGE (payment_date)`) with `payment` as the parent and `payment_p2022_01` through `payment_p2022_07` as child partitions.
- **Sakila:** table inheritance (`INHERITS (payment)`) with insert rules routing rows from `payment` into `payment_p2007_01` through `payment_p2007_06`.

Because querying the parent `payment` table in PostgreSQL already returns all rows across its child partitions, **select only the parent `payment` table and exclude all child `payment_p*` partition tables** (as well as SQL views) in the Airbyte stream configuration. Selecting both `payment` and its child partitions would duplicate payment rows in Snowflake.

## Setup & Verification Steps

1. Start Docker services and run `setup_sources_dag` in Airflow to populate `pagila` and `sakila`.
2. Update the placeholder passwords for both `AIRBYTE_USER` and `AIRFLOW_USER` in [`snowflake/role_setup.sql`](snowflake/role_setup.sql) to meet Snowflake's password policy, then execute the script in Snowflake as `ACCOUNTADMIN`.
   > **Note:** Replace the placeholder values locally before running the script, and never commit real Snowflake passwords to version control.
3. Configure Airbyte sources/destinations (using `AIRBYTE_USER`, `AIRBYTE_ROLE`, and `AIRBYTE_WH` for the Snowflake destination) following the stream selection rule above, and trigger the syncs manually in the Airbyte UI.
4. Configure the Airflow `snowflake_default` connection to use `AIRFLOW_USER` with `AIRFLOW_DEV_ROLE` and `AIRBYTE_WH`.
5. Trigger `snowflake_verification_dag` in Airflow to assert every replicated table in `TASK11.PAGILA_RAWS` and `TASK11.SAKILA_RAWS` contains `> 0` rows.