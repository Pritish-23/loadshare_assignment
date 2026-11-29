"""Unit tests for the read-only MCP SQL safety guard."""

from app.mcp_client import is_safe_select_query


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