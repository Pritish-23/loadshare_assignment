"""Load the gold CSV into SQLite for the read-only SQL MCP server."""

from pathlib import Path
import sqlite3

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = PROJECT_ROOT / "data" / "quick_commerce_orders_gold_20260422.csv"
DATABASE_PATH = PROJECT_ROOT / "data" / "loadshare_mcp.sqlite"
TABLE_NAME = "quick_commerce_orders_gold"


def main() -> None:
    """Replace the SQLite table with the current source CSV contents."""
    dataframe = pd.read_csv(CSV_PATH)

    # The SQLite MCP server needs a SQLite file, so this is separate from DuckDB.
    connection = sqlite3.connect(DATABASE_PATH)

    # replace makes this loader safe to run again after a data change.
    dataframe.to_sql(
        TABLE_NAME,
        connection,
        if_exists="replace",
        index=False,
    )

    row_count = connection.execute(
        f"SELECT COUNT(*) FROM {TABLE_NAME}"
    ).fetchone()[0]

    connection.close()

    print(f"Loaded {row_count} rows into {DATABASE_PATH.name}.")
    print(f"Table: {TABLE_NAME}")


if __name__ == "__main__":
    main()