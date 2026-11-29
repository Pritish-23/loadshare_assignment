"""Unit tests for the read-only MCP SQL safety guard."""

from app.mcp_client import is_safe_select_query
import sqlite3
import pandas as pd
import app.mcp_client as mcp_client


def test_allows_a_simple_select_query() -> None:
    """A normal SELECT query is valid."""
    assert is_safe_select_query(
        "SELECT store FROM quick_commerce_orders_gold"
    ) is True


def test_allows_one_optional_trailing_semicolon() -> None:
    """A single trailing semicolon is harmless and common in SQL."""
    assert is_safe_select_query(
        "SELECT city FROM quick_commerce_orders_gold;"
    ) is True


def test_rejects_write_queries() -> None:
    """Write operations must never reach the MCP server."""
    assert is_safe_select_query(
        "DELETE FROM quick_commerce_orders_gold"
    ) is False

    assert is_safe_select_query(
        "UPDATE quick_commerce_orders_gold SET city = 'Bangalore'"
    ) is False


def test_rejects_multiple_statements() -> None:
    """One query cannot be used to smuggle in a second operation."""
    assert is_safe_select_query(
        "SELECT 1; DROP TABLE quick_commerce_orders_gold"
    ) is False


def test_rejects_blank_input() -> None:
    """Empty SQL is not a useful or safe query."""
    assert is_safe_select_query("   ") is False

def test_ensure_mcp_database_builds_sqlite_file_from_csv(
    tmp_path,
    monkeypatch,
) -> None:
    """A fresh deployment can recreate the MCP database from the CSV."""
    csv_path = tmp_path / "source.csv"
    database_path = tmp_path / "loadshare_mcp.sqlite"

    pd.DataFrame(
        [
            {
                "store": "STORE_001",
                "total_orders": 10,
            }
        ]
    ).to_csv(csv_path, index=False)

    monkeypatch.setattr(mcp_client, "CSV_PATH", csv_path)
    monkeypatch.setattr(mcp_client, "SQLITE_DATABASE_PATH", database_path)

    mcp_client.ensure_mcp_database()

    assert database_path.exists()

    connection = sqlite3.connect(database_path)
    try:
        count = connection.execute(
            "SELECT COUNT(*) FROM quick_commerce_orders_gold"
        ).fetchone()[0]
    finally:
        connection.close()

    assert count == 1