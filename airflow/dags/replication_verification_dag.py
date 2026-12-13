import logging
from datetime import datetime
from airflow.decorators import dag, task
from airflow.providers.snowflake.hooks.snowflake import SnowflakeHook

logger = logging.getLogger(__name__)

# Core replicated tables derived from pagila-schema.sql and sakila-schema.sql.
# Child payment partitions (payment_p2022_*, payment_p2007_*) and SQL views are
# excluded because parent PAYMENT tables are replicated and contain all rows.
CORE_TABLES = (
    "ACTOR",
    "ADDRESS",
    "CATEGORY",
    "CITY",
    "COUNTRY",
    "CUSTOMER",
    "FILM",
    "FILM_ACTOR",
    "FILM_CATEGORY",
    "INVENTORY",
    "LANGUAGE",
    "PAYMENT",
    "RENTAL",
    "STAFF",
    "STORE",
)

REPLICATED_SCHEMAS = ("PAGILA_RAWS", "SAKILA_RAWS")


@dag(
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
    tags=["verification", "snowflake"],
)
def snowflake_verification_dag():

    @task
    def verify_replication():
        """Verify all replicated Pagila and Sakila tables in Snowflake have > 0 rows."""
        logger.info("Starting Snowflake data verification...")
        hook = SnowflakeHook(snowflake_conn_id="snowflake_default")
        empty_tables = []
        row_counts = {}

        for schema in REPLICATED_SCHEMAS:
            row_counts[schema] = {}
            for table in CORE_TABLES:
                fqn = f"TASK11.{schema}.{table}"
                try:
                    result = hook.get_first(f"SELECT COUNT(*) FROM {fqn};")
                    count = result[0] if result else 0
                except Exception as exc:
                    logger.error(f"Query failed for {fqn}: {exc}")
                    raise

                row_counts[schema][table] = count
                logger.info(f"{fqn} row count: {count}")

                if count <= 0:
                    empty_tables.append(fqn)

        if empty_tables:
            raise ValueError(
                f"Replication verification failed; tables with 0 rows: {', '.join(empty_tables)}"
            )

        logger.info(
            "REPLICATION VERIFICATION SUCCESSFUL across all %d tables.",
            len(CORE_TABLES) * len(REPLICATED_SCHEMAS),
        )
        return row_counts

    verify_replication()


snowflake_verification_dag()
