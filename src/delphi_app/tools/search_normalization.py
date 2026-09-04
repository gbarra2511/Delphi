"""Canonical spellings accepted at the catalog execution boundary."""

from __future__ import annotations

import re
import unicodedata

_CITY_ALIASES = {
    "bh": "Belo Horizonte",
    "belo horizonte": "Belo Horizonte",
    "sp": "São Paulo",
    "sampa": "São Paulo",
    "sao paulo": "São Paulo",
    "rj": "Rio de Janeiro",
    "rio de janeiro": "Rio de Janeiro",
    "df": "Brasília",
    "brasilia": "Brasília",
}


def _normalized(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    return " ".join(
        "".join(char for char in text if not unicodedata.combining(char))
        .casefold()
        .split()
    )


def normalize_search_arguments(arguments: dict) -> dict:
    """Normalize aliases/obvious labels without adding a user constraint."""

    if not isinstance(arguments, dict):
        return arguments
    normalized = dict(arguments)
    city = normalized.get("city")
    if isinstance(city, str):
        normalized["city"] = _CITY_ALIASES.get(_normalized(city), city.strip())
    neighborhood = normalized.get("neighborhood")
    if isinstance(neighborhood, str):
        # Handles both the common label and the observed typo "barro Savassi".
        value = re.sub(
            r"^(?:bairro|barro)\s+",
            "",
            neighborhood.strip(),
            flags=re.IGNORECASE,
        ).strip()
        normalized["neighborhood"] = value or neighborhood.strip()
    return normalized
