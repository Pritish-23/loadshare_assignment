"""Tests for deterministic graph-tool wrappers."""

from app.data_loader import load_gold_dataframe
from app.tools import run_city_summary, run_store_rca


def test_city_tool_returns_summary_for_known_city() -> None:
    """A known city resolves and returns a deterministic summary."""
    dataframe = load_gold_dataframe()

    result = run_city_summary(
        dataframe,
        city_text="Bangalore",
        analysis_date="2026-04-22",
    )

    assert result["ok"] is True
    assert result["resolved_entities"]["city"] == "bangalore"
    assert "## Bangalore — 2026-04-22" in result["markdown"]
    assert "Weighted avg OR2A:" in result["markdown"]


def test_store_tool_preserves_requested_hour_window() -> None:
    """The tool sends the requested range to the deterministic RCA engine."""
    dataframe = load_gold_dataframe()

    result = run_store_rca(
        dataframe,
        store_text="STORE 1",
        analysis_date="2026-04-22",
        hour_start=5,
        hour_end=11,
    )

    assert result["ok"] is True
    assert result["resolved_entities"]["store"] == "STORE_001"
    assert result["resolved_entities"]["hour_start"] == 5
    assert result["resolved_entities"]["hour_end"] == 11
    assert "(hours 5-11)" in result["markdown"]


def test_store_tool_rejects_unmapped_named_store() -> None:
    """Pending aliases must not produce fabricated RCA results."""
    dataframe = load_gold_dataframe()

    result = run_store_rca(
        dataframe,
        store_text="TBC8",
        analysis_date="2026-04-22",
    )

    assert result["ok"] is False
    assert result["resolved_entities"]["store"] is None
    assert "I could not find a store matching 'TBC8'." in result["markdown"]