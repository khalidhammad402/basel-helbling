"""Layer 1 key (spec §4)."""
from __future__ import annotations

import pytest

from backend.keys import build_key
from tests.conftest import load_case


@pytest.mark.case("T1")
def test_confirmed_keys():
    case = load_case("T1")
    keys = [build_key(name, year) for name, year in case["input"]]
    assert keys == case["expected"]


def test_accents_removed_and_uppercased():
    assert build_key("élodie", 2001) == "ELOD2001"


def test_non_letters_are_dropped():
    assert build_key("Anne-Marie", 1980) == "ANNE1980"
    assert build_key("O'Neil", 1975) == "ONEI1975"


def test_whitespace_around_name_is_ignored():
    assert build_key("  Li ", 1990) == "LI1990"


@pytest.mark.parametrize("year", [1899, 2031])
def test_birth_year_outside_range_rejected(year):
    with pytest.raises(ValueError):
        build_key("Ranjith", year, current_year=2030)


def test_birth_year_bounds_accepted():
    assert build_key("Li", 1900, current_year=2030) == "LI1900"
    assert build_key("Li", 2030, current_year=2030) == "LI2030"


def test_name_without_letters_rejected():
    with pytest.raises(ValueError):
        build_key("123", 1990)
