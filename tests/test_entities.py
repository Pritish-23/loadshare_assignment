"""Unit tests for city and store entity resolution."""

import pandas as pd

from app.entities import resolve_city, resolve_store


def sample_dataframe() -> pd.DataFrame:
    """Return a small source-like dataframe for resolver tests."""
    return pd.DataFrame(
        [
            {
                "store": "STORE_001",
                "city_clean": "bangalore",
            },
            {
                "store": "STORE_008",
                "city_clean": "bangalore",
            },
            {
                "store": "STORE_101",
                "city_clean": "mumbai north",
            },
            {
                "store": "STORE_202",
                "city_clean": "new delhi",
            },
        ]
    )


def test_store_id_variants_resolve_to_the_same_store() -> None:
    """Explicit STORE formats and a bare numeric ID resolve safely."""
    dataframe = sample_dataframe()

    for value in ["STORE_001", "STORE 1", "store1", "1"]:
        result = resolve_store(value, dataframe)

        assert result.status == "found"
        assert result.value == "STORE_001"
        assert result.display_name == "STORE_001"


def test_named_aliases_do_not_be_guessed_as_store_ids() -> None:
    """TBC8-like labels remain unresolved until official aliases are supplied."""
    dataframe = sample_dataframe()

    for value in ["TBC8", "TBF1", "TBC9"]:
        result = resolve_store(value, dataframe)

        assert result.status == "not_found"
        assert result.value is None


def test_city_aliases_map_to_source_city_values() -> None:
    """Friendly city names map to deliberate aliases, not fuzzy guesses."""
    dataframe = sample_dataframe()

    mumbai = resolve_city("Mumbai", dataframe)
    delhi = resolve_city("Delhi", dataframe)

    assert mumbai.status == "found"
    assert mumbai.value == "mumbai north"

    assert delhi.status == "found"
    assert delhi.value == "new delhi"


def test_unknown_city_returns_not_found() -> None:
    """Unknown cities return a safe result rather than made-up data."""
    dataframe = sample_dataframe()

    result = resolve_city("Kolkata", dataframe)

    assert result.status == "not_found"
    assert result.value is None