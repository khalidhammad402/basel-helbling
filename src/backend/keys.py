"""Layer 1 key (spec §4): first 4 letters of the first name + 4-digit birth year.

Accents are removed, only A-Z is kept, the result is uppercase. The key is stored as plain
text (no hashing), as the spec requires.
"""
from __future__ import annotations

import unicodedata
from datetime import date

MIN_BIRTH_YEAR = 1900


def normalise_name(first_name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", first_name)
    return "".join(ch for ch in decomposed.upper() if "A" <= ch <= "Z")


def build_key(first_name: str, birth_year: int, current_year: int | None = None) -> str:
    current_year = current_year or date.today().year
    if not isinstance(birth_year, int) or not MIN_BIRTH_YEAR <= birth_year <= current_year:
        raise ValueError(f"birth year must be between {MIN_BIRTH_YEAR} and {current_year}")
    letters = normalise_name(first_name)
    if not letters:
        raise ValueError("first name must contain at least one letter A-Z")
    return f"{letters[:4]}{birth_year:04d}"
