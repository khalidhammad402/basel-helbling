"""Puzzle lockout (user decision 2026-12-05): the saved twin is shown with two pieces missing."""
from __future__ import annotations

import pytest

from backend import puzzle
from backend.options import load_options
from tests.conftest import load_case
from tests.helpers import CODES, TWIN_PRIYA, TWIN_RANJITH, WRONG, enrol, lockout_start, verify

OPTIONS = load_options()
SAVED = {**TWIN_RANJITH, "background": "desert"}
HATTED = {**TWIN_PRIYA, "hair": None, "glasses": "black_round", "scarf": "green_scarf"}


@pytest.mark.case("T15")
def test_puzzle_shows_the_saved_twin_with_two_pieces_missing(make_client):
    case = load_case("T15")
    inp, expected = case["input"], case["expected"]
    client = make_client()
    enrol(client, inp["room"], CODES["214a"], 0, SAVED)
    start = lockout_start(client, inp["first_name"], inp["birth_year"])
    shown, missing = start["puzzle"]["avatar"], start["puzzle"]["missing"]
    assert len(missing) == expected["missing_count"]
    assert all(shown[name] == SAVED[name] for name in SAVED if name not in missing) \
        is expected["shown_pieces_equal_saved"]
    assert all(shown[name] is None for name in missing) is expected["missing_pieces_are_blank"]
    unknown = lockout_start(client, inp["unknown_first_name"], inp["unknown_birth_year"])
    same_shape = set(unknown) == set(start) and set(unknown["puzzle"]["avatar"]) == set(shown) \
        and len(unknown["puzzle"]["missing"]) == len(missing)
    assert same_shape is expected["unknown_key_gets_a_puzzle_too"]
    filled = {**shown, **{name: SAVED[name] for name in missing}}
    assert verify(client, start["session_id"], filled) == expected["filled_in_result"]


def test_puzzle_hides_the_same_pieces_every_time(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, SAVED)
    first = lockout_start(client, "Ranjith", 1998)["puzzle"]
    assert all(lockout_start(client, "Ranjith", 1998)["puzzle"] == first for _ in range(5))


def test_unknown_key_gets_the_same_decoy_every_time(make_client):
    client = make_client()
    first = lockout_start(client, "Nobody", 1970)["puzzle"]
    assert lockout_start(client, "Nobody", 1970)["puzzle"] == first
    assert lockout_start(client, "Someone", 1970)["puzzle"] != first


def test_wrong_piece_in_the_puzzle_is_a_retry(make_client):
    client = make_client()
    enrol(client, "214", CODES["214b"], 1, TWIN_PRIYA)
    start = lockout_start(client, "Priya", 2000)
    assert verify(client, start["session_id"], WRONG) == {"result": "retry"}


def test_full_mode_returns_no_puzzle(make_client):
    client = make_client(lockout_mode="full")
    enrol(client, "214", CODES["214a"], 0, SAVED)
    assert set(lockout_start(client, "Ranjith", 1998)) == {"session_id"}


@pytest.mark.parametrize("key", [f"KEY{n}1990" for n in range(40)])
def test_missing_pieces_are_two_removable_layers_and_one_has_a_colour(key):
    missing = puzzle.build(SAVED, OPTIONS, b"secret", key)["missing"]
    layers = OPTIONS["layers"]
    assert len(set(missing)) == 2
    assert all(layers[name]["nullable"] and layers[name]["in_match"] for name in missing)
    assert any(layers[name]["has_colour"] for name in missing)


@pytest.mark.parametrize("key", [f"KEY{n}1990" for n in range(40)])
def test_filled_pieces_are_hidden_before_empty_ones(key):
    two_items = {**TWIN_PRIYA, "hat": None, "glasses": "black_round"}
    assert puzzle.build(two_items, OPTIONS, b"secret", key)["missing"] == ["hair", "glasses"]
    one_item = {**two_items, "glasses": None}
    assert "hair" in puzzle.build(one_item, OPTIONS, b"secret", key)["missing"]


@pytest.mark.parametrize("key", [f"KEY{n}1990" for n in range(40)])
def test_hair_and_hat_are_hidden_together_as_one_piece(key):
    made = puzzle.build(HATTED, OPTIONS, b"secret", key)
    assert "hat" not in made["missing"] and len(made["missing"]) == 2
    if "hair" in made["missing"]:
        assert made["avatar"]["hat"] is None and made["avatar"]["hair"] is None
    else:
        assert made["avatar"]["hat"] == "crown"


@pytest.mark.parametrize("key", [f"KEY{n}1990" for n in range(40)])
def test_decoy_never_wears_hair_and_hat_together(key):
    full = puzzle.decoy_avatar(OPTIONS, b"secret", key)
    assert full["hair"] is None or full["hat"] is None


def test_decoy_is_a_valid_avatar_that_depends_on_the_secret():
    from backend.options import validate_avatar
    one = puzzle.decoy(OPTIONS, b"secret", "NOBO1970")
    assert validate_avatar(one["avatar"], OPTIONS) == one["avatar"]
    assert puzzle.decoy(OPTIONS, b"secret", "NOBO1970") == one
    others = [puzzle.decoy(OPTIONS, f"other{n}".encode(), "NOBO1970") for n in range(5)]
    assert any(other != one for other in others)
