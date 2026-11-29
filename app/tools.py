"""Deterministic tool wrappers used by the LangGraph agent."""

from typing import Any

import pandas as pd

from app.entities import resolve_city, resolve_store
from app.rca_engine import city_summary, store_rca


def run_city_summary(
    dataframe: pd.DataFrame,
    city_text: str,
    analysis_date: str,
) -> dict[str, Any]:
    """Resolve a city and return its deterministic day-level summary."""
    city = resolve_city(city_text, dataframe)

    if city.status != "found":
        suggestions = ", ".join(city.candidates or [])

        message = f"I could not find a city matching '{city_text}'."
        if suggestions:
            message += f" Did you mean: {suggestions}?"

        return {
            "ok": False,
            "markdown": message,
            "resolved_entities": {
                "city": None,
                "date": analysis_date,
            },
        }

    result = city_summary(
        dataframe,
        city_clean=city.value,
        city_label=city.display_name,
        analysis_date=analysis_date,
    )

    return {
        "ok": True,
        "markdown": result["markdown"],
        "resolved_entities": {
            "city": city.value,
            "city_display_name": city.display_name,
            "date": analysis_date,
        },
        "data": result,
    }


def run_store_rca(
    dataframe: pd.DataFrame,
    store_text: str,
    analysis_date: str,
    hour_start: int | None = None,
    hour_end: int | None = None,
) -> dict[str, Any]:
    """Resolve a store and return deterministic RCA for its problem hours."""
    store = resolve_store(store_text, dataframe)

    if store.status != "found":
        suggestions = ", ".join(store.candidates or [])

        message = f"I could not find a store matching '{store_text}'."
        if suggestions:
            message += f" Did you mean: {suggestions}?"

        return {
            "ok": False,
            "markdown": message,
            "resolved_entities": {
                "store": None,
                "date": analysis_date,
                "hour_start": hour_start,
                "hour_end": hour_end,
            },
        }

    result = store_rca(
        dataframe,
        store_id=store.value,
        store_label=store.display_name,
        analysis_date=analysis_date,
        hour_start=hour_start,
        hour_end=hour_end,
    )

    return {
        "ok": True,
        "markdown": result["markdown"],
        "resolved_entities": {
            "store": store.value,
            "store_display_name": store.display_name,
            "date": analysis_date,
            "hour_start": hour_start,
            "hour_end": hour_end,
        },
        "data": result,
    }