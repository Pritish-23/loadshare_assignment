"""Resolve user-provided city and store names without inventing mappings."""

from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path
import re

import pandas as pd

from app.data_loader import CITY_ALIASES


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STORE_ALIASES_PATH = PROJECT_ROOT / "data" / "store_aliases.csv"


@dataclass
class Resolution:
    """Result of resolving a city or store provided by a user."""

    status: str
    value: str | None = None
    display_name: str | None = None
    candidates: list[str] | None = None


def normalize_text(value: str) -> str:
    """Lowercase text and remove spaces, punctuation, and underscores."""
    return re.sub(r"[^a-z0-9]", "", value.lower())

def normalize_store_id(value: str) -> str | None:
    """Normalize explicit store-ID variants without guessing named aliases."""
    normalized = value.strip().lower()

    # Accept a bare numeric ID, for example: "1".
    if normalized.isdigit():
        return f"store{int(normalized):03d}"

    # Accept only explicit store-ID forms, for example:
    # "STORE_001", "store 1", or "store1".
    match = re.fullmatch(r"store[\s_-]*(\d+)", normalized)

    if not match:
        return None

    return f"store{int(match.group(1)):03d}"


def load_store_aliases(
    aliases_path: Path = STORE_ALIASES_PATH,
) -> pd.DataFrame:
    """Load optional official aliases, if store mappings need to be done."""
    if not aliases_path.exists():
        return pd.DataFrame(
            columns=[
                "alias",
                "store_id",
                "display_name",
                "alias_normalized",
            ]
        )

    aliases = pd.read_csv(aliases_path)

    required_columns = {"alias", "store_id", "display_name"}
    missing_columns = required_columns - set(aliases.columns)

    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(
            f"Store aliases file is missing required columns: {missing}"
        )

    aliases["alias_normalized"] = aliases["alias"].map(normalize_text)
    return aliases


def resolve_city(text: str, dataframe: pd.DataFrame) -> Resolution:
    """Resolve a user city name to the cleaned city value in the dataset."""
    requested_city = re.sub(r"\s+", " ", text.strip().lower())
    city_values = sorted(dataframe["city_clean"].dropna().unique())

    # First accept an exact cleaned city name from the source data.
    if requested_city in city_values:
        return Resolution(
            status="found",
            value=requested_city,
            display_name=requested_city.title(),
        )

    # Then accept a deliberate user-friendly alias such as Mumbai or Delhi.
    alias_target = CITY_ALIASES.get(requested_city)
    if alias_target and alias_target in city_values:
        return Resolution(
            status="found",
            value=alias_target,
            display_name=alias_target.title(),
        )

    candidates = get_close_matches(
        requested_city,
        city_values + list(CITY_ALIASES.keys()),
        n=3,
        cutoff=0.6,
    )

    return Resolution(
        status="not_found",
        candidates=candidates,
    )


def resolve_store(text: str, dataframe: pd.DataFrame) -> Resolution:
    """Resolve an ID or an official alias to one store in the dataset."""
    requested_store = normalize_text(text)
    requested_store_id = normalize_store_id(text)
    store_ids = sorted(dataframe["store"].dropna().unique())

    # Store IDs remain the source of truth before official aliases arrive.
    normalized_ids = {
    normalize_text(store_id): store_id
    for store_id in store_ids
    }

    canonical_store_ids = {
        normalize_store_id(store_id): store_id
        for store_id in store_ids
    }

    if requested_store in normalized_ids:
        store_id = normalized_ids[requested_store]
        return Resolution(
            status="found",
            value=store_id,
            display_name=store_id,
        )

    if requested_store_id in canonical_store_ids:
        store_id = canonical_store_ids[requested_store_id]
        return Resolution(
            status="found",
            value=store_id,
            display_name=store_id,
        )


    aliases = load_store_aliases()
    alias_matches = aliases[
        aliases["alias_normalized"] == requested_store
    ]

    if len(alias_matches) == 1:
        match = alias_matches.iloc[0]
        return Resolution(
            status="found",
            value=match["store_id"],
            display_name=match["display_name"],
        )

    if len(alias_matches) > 1:
        return Resolution(
            status="ambiguous",
            candidates=alias_matches["display_name"].tolist(),
        )

    # Suggestions help the user correct a typo but never create a mapping.
    suggestions = get_close_matches(
        text.upper(),
        store_ids,
        n=3,
        cutoff=0.6,
    )

    return Resolution(
        status="not_found",
        candidates=suggestions,
    )