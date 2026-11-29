"""Load the provided gold CSV into a local DuckDB database.

The deterministic RCA engine and the ad-hoc MCP SQL path will later read the same local database.
"""

from pathlib import Path

import duckdb
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = PROJECT_ROOT / "data" / "quick_commerce_orders_gold_20260422.csv"
DATABASE_PATH = PROJECT_ROOT / "data" / "loadshare.duckdb"
TABLE_NAME = "quick_commerce_orders_gold"


def main() -> None:
    """Replace the local analytics table with the current CSV contents."""
    dataframe = pd.read_csv(CSV_PATH)

    # A local file keeps the database available between commands and app runs.
    connection = duckdb.connect(str(DATABASE_PATH))

    # replace makes the script safe to re-run after the CSV or loader changes.
    connection.execute(f"DROP TABLE IF EXISTS {TABLE_NAME}")
    connection.register("source_dataframe", dataframe)
    connection.execute(
        f"CREATE TABLE {TABLE_NAME} AS "
        "SELECT * FROM source_dataframe"
    )

    row_count = connection.execute(
        f"SELECT COUNT(*) FROM {TABLE_NAME}"
    ).fetchone()[0]

    date_range = connection.execute(
        f"SELECT MIN(charge_date), MAX(charge_date) FROM {TABLE_NAME}"
    ).fetchone()

    connection.close()

    print(f"Loaded {row_count} rows into {DATABASE_PATH.name}.")
    print(f"Table: {TABLE_NAME}")
    print(f"Available date range: {date_range[0]} to {date_range[1]}")


if __name__ == "__main__":
    main()