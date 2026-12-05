"""Avatar validation and exact matching (spec §3.3, adapted to avatar_options.json)."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from backend.bitmoji import draft_to_params
from backend.matching import avatars_match, canonical
from backend.options import AvatarError, load_options, validate_avatar
from tests.conftest import load_case

OPTIONS = load_options()
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
BASE = {"face": "oval", "skin": "skin_3", "hair": {"style": "short", "colour": "black"},
        "beard": None, "glasses": None, "hat": None}


@pytest.mark.case("T2")
def test_skin_tone_is_ignored():
    case = load_case("T2")
    saved = validate_avatar(case["input"]["saved"], OPTIONS)
    rebuilt = validate_avatar(case["input"]["rebuilt"], OPTIONS)
    assert avatars_match(saved, rebuilt) is case["expected"]["match"]


@pytest.mark.case("T3")
def test_one_colour_different_does_not_match():
    case = load_case("T3")
    saved = validate_avatar(case["input"]["saved"], OPTIONS)
    rebuilt = validate_avatar(case["input"]["rebuilt"], OPTIONS)
    assert avatars_match(saved, rebuilt) is case["expected"]["match"]


@pytest.mark.parametrize("layer,value", [("glasses", "heart_shades"), ("hat", "crown"),
                                         ("face", "round"),
                                         ("beard", {"style": "full", "colour": "red"})])
def test_any_single_change_breaks_the_match(layer, value):
    other = copy.deepcopy(BASE)
    other[layer] = value
    assert not avatars_match(validate_avatar(BASE, OPTIONS), validate_avatar(other, OPTIONS))


def test_canonical_form_lists_every_matched_layer_and_skips_skin():
    assert canonical(validate_avatar(BASE, OPTIONS)) == \
        "face=oval|hair=short:black|beard=none|glasses=none|hat=none|scarf=none|background=none"


@pytest.mark.case("T16")
def test_scene_counts_in_the_match():
    case = load_case("T16")
    saved = validate_avatar(case["input"]["saved"], OPTIONS)
    for rebuilt, expected in zip(case["input"]["rebuilt"], case["expected"]["match"]):
        assert avatars_match(saved, validate_avatar(rebuilt, OPTIONS)) is expected


@pytest.mark.case("T22")
def test_scarf_counts_in_the_match():
    case = load_case("T22")
    saved = validate_avatar(case["input"]["saved"], OPTIONS)
    for rebuilt, expected in zip(case["input"]["rebuilt"], case["expected"]["match"]):
        assert avatars_match(saved, validate_avatar(rebuilt, OPTIONS)) is expected


def test_there_are_six_scarves_with_a_colour_and_they_share_no_field():
    scarf = OPTIONS["layers"]["scarf"]
    assert len(scarf["options"]) == 6 and len({o["hex"] for o in scarf["options"]}) == 6
    assert "field" not in scarf and OPTIONS["layers"]["hat"]["field"] == "hair"


def test_there_are_six_scenes_and_each_has_a_picture():
    scenes = OPTIONS["layers"]["background"]["options"]
    assert len(scenes) == 6
    for scene in scenes:
        assert (FRONTEND / scene["image"]).is_file()


def test_scene_adds_no_bitmoji_parameter():
    with_scene = {**BASE, "background": "alps", "scarf": "red_scarf"}
    assert draft_to_params(with_scene, OPTIONS) == draft_to_params(BASE, OPTIONS)


def test_missing_nullable_layer_means_none():
    draft = {"face": "oval", "hair": {"style": "short", "colour": "black"}}
    avatar = validate_avatar(draft, OPTIONS)
    assert avatar["beard"] is None and avatar["skin"] == "skin_3"


@pytest.mark.parametrize("bad", [
    {"face": "triangle"},
    {"hair": {"style": "dreadlocks", "colour": "black"}},
    {"hair": {"style": "short", "colour": "purple"}},
    {"hair": {"style": "short"}},
    {"glasses": "monocle"},
    {"glasses": {"style": "black_round", "colour": "red"}},
    {"skin": "skin_9"},
    {"scarf": {"style": "wrap", "colour": "green"}},
    {"background": "moon_base"},
    {"scarf": "red"},
])
def test_invalid_avatar_rejected(bad):
    draft = {**copy.deepcopy(BASE), **bad}
    with pytest.raises(AvatarError):
        validate_avatar(draft, OPTIONS)


def test_face_is_required():
    draft = copy.deepcopy(BASE)
    del draft["face"]
    with pytest.raises(AvatarError):
        validate_avatar(draft, OPTIONS)
