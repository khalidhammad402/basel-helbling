"""Frontend logic (src/frontend/core.js, faceshape.js) run through Node.

The page must build the same Bitmoji query as the backend, apply voice and touch actions
the same way, and reshuffle the lockout selectors on every attempt (spec §3.4, T13).
"""
from __future__ import annotations

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from backend import bitmoji
from backend.options import load_options, public_options
from tests.conftest import load_case

OPTIONS = public_options(load_options())
RUNNER = Path(__file__).resolve().parent / "js" / "core_runner.mjs"
START = OPTIONS["default_draft"]
SELECTORS = ("face", "skin", "hair", "beard", "glasses", "hat", "scarf", "background")


def js(*calls):
    """Run calls ([function name, *args]) in Node; "$options" stands for the option set."""
    node = shutil.which("node")
    assert node, "Node.js is needed to test the frontend logic"
    done = subprocess.run([node, str(RUNNER)], input=json.dumps({"options": OPTIONS, "calls": calls}),
                          capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def one(*call):
    return js(list(call))[0]


def random_draft(rng: random.Random) -> dict:
    layers = OPTIONS["layers"]
    draft = {"face": rng.choice(layers["face"]["options"])["id"],
             "skin": rng.choice(layers["skin"]["options"])["id"]}
    for name in ("hair", "beard", "glasses", "hat", "scarf", "background"):
        if rng.random() < 0.3:
            draft[name] = None
            continue
        style = rng.choice(layers[name]["options"])["id"]
        draft[name] = ({"style": style, "colour": rng.choice(list(OPTIONS["colours"]))}
                       if layers[name]["has_colour"] else style)
    return draft


def test_draft_to_params_matches_the_backend():
    rng = random.Random(11)
    drafts = [START] + [random_draft(rng) for _ in range(40)]
    got = js(*[["draftToParams", d, "$options"] for d in drafts])
    assert got == [bitmoji.draft_to_params(d, OPTIONS) for d in drafts]


def test_query_keeps_every_parameter_and_sets_the_scale():
    query = one("avatarQuery", START, "$options", 4)
    params = dict(pair.split("=") for pair in query.split("&"))
    expected = {k: str(v) for k, v in bitmoji.draft_to_params(START, OPTIONS).items()}
    assert params == {**expected, "scale": "4"}


def test_bare_draft_keeps_only_face_and_skin():
    draft = {**START, "face": "round", "skin": "skin_5", "hat": "crown"}
    assert one("bareDraft", draft) == {"face": "round", "skin": "skin_5", "hair": None, "beard": None,
                                       "glasses": None, "hat": None}


@pytest.mark.parametrize("action,expected", [
    ({"type": "set_face", "value": "round"}, {"face": "round"}),
    ({"type": "set_skin", "value": "skin_6"}, {"skin": "skin_6"}),
    ({"type": "set_skin", "value": "darker"}, {"skin": "skin_4"}),
    ({"type": "set_skin", "value": "lighter"}, {"skin": "skin_2"}),
    ({"type": "set_style", "layer": "hair", "value": "mohawk"}, {"hair": {"style": "mohawk", "colour": "black"}}),
    ({"type": "set_colour", "layer": "hair", "value": "blue"}, {"hair": {"style": "short", "colour": "blue"}}),
    ({"type": "set_style", "layer": "beard", "value": "full"}, {"beard": {"style": "full", "colour": "black"}}),
    ({"type": "set_style", "layer": "hat", "value": "blue_cap"}, {"hat": "blue_cap", "hair": None}),
    ({"type": "set_style", "layer": "scarf", "value": "blue_scarf"}, {"scarf": "blue_scarf"}),
    ({"type": "set_style", "layer": "glasses", "value": "heart_shades"}, {"glasses": "heart_shades"}),
    ({"type": "remove", "layer": "hair"}, {"hair": None}),
    ({"type": "set_style", "layer": "background", "value": "space"}, {"background": "space"}),
])
def test_action_changes_the_draft(action, expected):
    assert one("applyAction", START, action, "$options") == {**START, **expected}


@pytest.mark.parametrize("action", [
    {"type": "set_face", "value": "triangle"},
    {"type": "set_face", "value": "oval"},
    {"type": "set_style", "layer": "hat", "value": "top_hat"},
    {"type": "set_style", "layer": "scarf", "value": "wrap"},
    {"type": "set_colour", "layer": "beard", "value": "blue"},
    {"type": "set_colour", "layer": "hat", "value": "blue"},
    {"type": "set_colour", "layer": "hair", "value": "purple"},
    {"type": "remove", "layer": "face"},
    {"type": "remove", "layer": "hat"},
    {"type": "set_style", "layer": "background", "value": "moon_base"},
    {"type": "set_colour", "layer": "background", "value": "blue"},
    {"type": "remove", "layer": "background"},
    {"type": "save"},
])
def test_action_without_effect_returns_nothing(action):
    assert one("applyAction", START, action, "$options") is None


@pytest.mark.case("T21")
def test_hat_replaces_hair_and_counts_as_one_item():
    case = load_case("T21")
    expected = case["expected"]
    put_hat, put_hair = case["input"]["actions"]
    hatted = one("applyAction", START, put_hat, "$options")
    haired = one("applyAction", hatted, put_hair, "$options")
    assert {k: hatted[k] for k in ("hair", "hat")} == expected["after_hat"]
    assert {k: haired[k] for k in ("hair", "hat")} == expected["after_hair"]
    stars = js(["disguiseScore", hatted, START, "$options"], ["disguiseScore", haired, START, "$options"])
    assert stars == [expected["stars_after_hat"], expected["stars_after_hair"]]


@pytest.mark.case("T20")
def test_twin_can_be_saved_only_with_three_items():
    case = load_case("T20")
    got = js(*[["canSave", {**START, **changes}, START, "$options"] for changes in case["input"]["changes"]])
    assert got == case["expected"]["can_save"]


def test_items_are_fields_and_hat_belongs_to_hair():
    assert one("itemFields", "$options") == [["hair", "hat"], ["beard"], ["glasses"], ["scarf"], ["background"]]
    assert js(["fieldOf", "$options", "hat"], ["fieldOf", "$options", "scarf"], ["fieldOf", "$options", "face"]) == \
        ["hair", "scarf", "face"]


def test_skin_steps_stop_at_both_ends():
    assert one("applyAction", {**START, "skin": "skin_1"}, {"type": "set_skin", "value": "lighter"}, "$options") is None
    assert one("applyAction", {**START, "skin": "skin_6"}, {"type": "set_skin", "value": "darker"}, "$options") is None


def test_history_undo_redo_and_reset():
    a, b = {**START, "face": "round"}, {**START, "face": "square"}
    steps = one("history", START, [["push", a], ["push", b], ["undo"], ["undo"], ["undo"], ["redo"],
                                   ["push", b], ["redo"]])
    assert [s["current"]["face"] for s in steps] == ["round", "square", "round", "oval", "oval", "round",
                                                     "square", "square"]
    assert steps[3]["canUndo"] is False and steps[3]["canRedo"] is True
    assert steps[6]["canRedo"] is False


@pytest.mark.case("T13")
def test_t13_lockout_order_differs_on_each_attempt():
    case = load_case("T13")
    attempts = max(case["input"]["attempts"], 2)
    orders = one("shuffleAttempts", attempts + 6)
    natural = one("naturalOrder", "$options")
    for order in orders:
        sets_identical = (all(sorted(order["layers"][s]) == sorted(natural["layers"][s]) for s in SELECTORS)
                          and sorted(order["colours"]) == sorted(natural["colours"]))
        assert sets_identical is case["expected"]["option_sets_identical"]
    for before, after in zip(orders, orders[1:]):
        differs = (all(before["layers"][s] != after["layers"][s] for s in SELECTORS)
                   and before["colours"] != after["colours"])
        assert differs is case["expected"]["order_differs"]


def test_natural_order_follows_the_option_file():
    natural = one("naturalOrder", "$options")
    assert natural["layers"]["hat"] == [o["id"] for o in OPTIONS["layers"]["hat"]["options"]]
    assert natural["colours"] == list(OPTIONS["colours"])


def test_randomise_gives_a_valid_draft_and_respects_layers():
    from backend.options import validate_avatar
    full, hat_only, beard_only = js(["randomise", START, "$options"], ["randomise", START, "$options", ["hat"]],
                                    ["randomise", START, "$options", ["beard"]])
    assert validate_avatar(full, OPTIONS) == full
    assert hat_only == {**START, "hat": hat_only["hat"], "hair": None} and hat_only["hat"] is not None
    assert beard_only == {**START, "beard": beard_only["beard"]} and beard_only["beard"] is not None


@pytest.mark.case("T17")
def test_surprise_always_gives_three_stars_and_a_new_twin():
    from backend.options import validate_avatar
    case = load_case("T17")
    runs = one("surpriseRun", START, case["input"]["presses"])
    assert min(run["stars"] for run in runs) >= case["expected"]["lowest_stars"]
    assert sum(run["same"] for run in runs) == case["expected"]["same_as_before"]
    assert all(validate_avatar(run["draft"], OPTIONS) == run["draft"] for run in runs)
    assert all(run["draft"]["hair"] is None or run["draft"]["hat"] is None for run in runs)
    assert any(run["draft"]["hat"] for run in runs) and any(run["draft"]["hair"] for run in runs)
    assert len({json.dumps(run["draft"], sort_keys=True) for run in runs}) > len(runs) // 2


def test_surprise_reaches_three_stars_from_a_twin_that_already_has_items():
    start = {**START, "hat": "crown", "hair": None, "glasses": "black_round", "background": "alps",
             "beard": {"style": "full", "colour": "red"}}
    assert min(run["stars"] for run in one("surpriseRun", start, 100)) >= 3


@pytest.mark.parametrize("action,layer", [
    ({"type": "set_face", "value": "round"}, "face"),
    ({"type": "set_skin", "value": "darker"}, "skin"),
    ({"type": "set_style", "layer": "hat", "value": "crown"}, "hat"),
    ({"type": "set_colour", "layer": "hair", "value": "blue"}, "hair"),
    ({"type": "remove", "layer": "background"}, "background"),
    ({"type": "undo"}, None),
])
def test_action_names_the_layer_it_changes(action, layer):
    assert one("actionLayer", action) == layer


@pytest.mark.parametrize("changes,score", [
    ({}, 0),
    ({"face": "round", "skin": "skin_1"}, 0),
    ({"hat": "crown"}, 1),
    ({"hat": "crown", "hair": None}, 1),
    ({"hat": "crown", "hair": None, "glasses": "black_round"}, 2),
    ({"hat": "crown", "hair": None, "glasses": "black_round", "beard": {"style": "full", "colour": "red"}}, 3),
    ({"background": "alps"}, 1),
    ({"scarf": "pink_scarf"}, 1),
    ({"background": "alps", "scarf": "pink_scarf", "hat": "crown", "hair": None, "glasses": "black_round"}, 4),
])
def test_disguise_score_counts_changed_items(changes, score):
    assert one("disguiseScore", {**START, **changes}, START, "$options") == score


@pytest.mark.parametrize("action,index", [
    ({"type": "select_guest", "index": 1}, 1),
    ({"type": "select_guest", "name": "priya"}, 1),
    ({"type": "select_guest", "name": "Jurg"}, 2),
    ({"type": "select_guest", "name": "Marta"}, -1),
    ({"type": "select_guest", "index": 7}, -1),
])
def test_guest_is_resolved_by_index_or_first_name(action, index):
    guests = [{"guest_index": 0, "display_name": "Ranjith G."}, {"guest_index": 1, "display_name": "Priya G."},
              {"guest_index": 2, "display_name": "Jürg M."}]
    assert one("resolveGuest", guests, action) == index


@pytest.mark.parametrize("ratios,shape", [
    ({"lengthToWidth": 1.55, "jawToForehead": 0.95, "jawToCheek": 0.8, "foreheadToCheek": 0.85}, "long"),
    ({"lengthToWidth": 1.3, "jawToForehead": 0.7, "jawToCheek": 0.65, "foreheadToCheek": 0.93}, "heart"),
    ({"lengthToWidth": 1.3, "jawToForehead": 1.0, "jawToCheek": 0.7, "foreheadToCheek": 0.7}, "diamond"),
    ({"lengthToWidth": 1.15, "jawToForehead": 1.0, "jawToCheek": 0.92, "foreheadToCheek": 0.92}, "square"),
    ({"lengthToWidth": 1.15, "jawToForehead": 0.95, "jawToCheek": 0.8, "foreheadToCheek": 0.85}, "round"),
    ({"lengthToWidth": 1.33, "jawToForehead": 0.95, "jawToCheek": 0.8, "foreheadToCheek": 0.85}, "oval"),
])
def test_face_ratios_map_to_one_of_the_six_shapes(ratios, shape):
    assert one("classifyRatios", ratios) == shape
    assert shape in [o["id"] for o in OPTIONS["layers"]["face"]["options"]]


@pytest.mark.parametrize("transcript,flow", [
    ("I forgot my card", "lockout"),
    ("Ich habe meine Karte verloren", "lockout"),
    ("J'ai perdu ma carte", "lockout"),
    ("Ho perso la chiave", "lockout"),
    ("Create my Hotel Twin", "checkin"),
    ("Ich möchte einchecken", "checkin"),
    ("Créer mon jumeau", "checkin"),
    ("What can you do?", None),
])
def test_start_screen_phrases_pick_a_flow(transcript, flow):
    assert one("startIntent", transcript) == flow
