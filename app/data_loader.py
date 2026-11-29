"""Load and validate the quick-commerce gold table for deterministic RCA."""

from pathlib import Path
import re

import duckdb
import pandas as pd

from app.config import DEFAULT_DATE, GOLD_TABLE_NAME, OR2A_THRESHOLD_MIN


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = PROJECT_ROOT / "data" / "quick_commerce_orders_gold_20260422.csv"
DUCKDB_PATH = PROJECT_ROOT / "data" / "loadshare.duckdb"


# These aliases let users ask for a familiar city name even when the raw
# source value includes an operational-area suffix or inconsistent spacing.
CITY_ALIASES: dict[str, str] = {
    "bangalore": "bangalore",
    "mumbai": "mumbai north",
    "mumbai north": "mumbai north",
    "pune": "pune city east",
    "pune city east": "pune city east",
    "delhi": "new delhi",
    "new delhi": "new delhi",
}


def normalize_text(value: str) -> str:
    """Lowercase text and collapse repeated whitespace for reliable matching."""
    return re.sub(r"\s+", " ", value.strip().lower())


def load_gold_dataframe(csv_path: Path = CSV_PATH) -> pd.DataFrame:
    """Read, validate, enrich, and sort the hourly gold table."""
    dataframe = pd.read_csv(csv_path)

    required_columns = {
        "charge_date",
        "store",
        "city",
        "hour",
        "total_orders",
        "breached_count",
        "is_problem_hour",
        "avg_or2a",
    }
    missing_columns = required_columns - set(dataframe.columns)

    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"Gold CSV is missing required columns: {missing}")

    # Keep the source city untouched for traceability and add a clean key
    # for deterministic city resolution later.
    dataframe["city_clean"] = dataframe["city"].map(normalize_text)

    # Rows arrive unsorted. Sorting here makes all later consecutive-hour
    # checks reliable, even if a caller forgets to sort before analysis.
    dataframe = dataframe.sort_values(
        by=["store", "charge_date", "hour"]
    ).reset_index(drop=True)

    return dataframe


def get_problem_hour_count(dataframe: pd.DataFrame) -> int:
    """Count hours that meet the plan's stricter problem-hour definition."""
    problem_hours = dataframe[
        (dataframe["is_problem_hour"] == 1)
        & (dataframe["avg_or2a"] > OR2A_THRESHOLD_MIN)
    ]
    return len(problem_hours)


def load_dataframe_to_duckdb(
    dataframe: pd.DataFrame,
    database_path: Path = DUCKDB_PATH,
) -> None:
    """Replace the local DuckDB table with the prepared dataframe."""
    connection = duckdb.connect(str(database_path))

    connection.execute(f"DROP TABLE IF EXISTS {GOLD_TABLE_NAME}")
    connection.register("prepared_dataframe", dataframe)
    connection.execute(
        f"CREATE TABLE {GOLD_TABLE_NAME} AS "
        "SELECT * FROM prepared_dataframe"
    )

    connection.close()


def build_local_data_store() -> pd.DataFrame:
    """Prepare the CSV, rebuild DuckDB, and print useful startup checks."""
    dataframe = load_gold_dataframe()
    load_dataframe_to_duckdb(dataframe)

    available_dates = sorted(dataframe["charge_date"].unique())
    problem_hour_count = get_problem_hour_count(dataframe)

    print(f"Loaded {len(dataframe)} store-hour rows.")
    print(f"Available dates: {available_dates}")
    print(f"Default analysis date: {DEFAULT_DATE.isoformat()}")
    print(
        "Problem hours "
        f"(is_problem_hour=1 and avg_or2a>{OR2A_THRESHOLD_MIN:g}): "
        f"{problem_hour_count}"
    )

    return dataframe


if __name__ == "__main__":
    build_local_data_store()