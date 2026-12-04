"""Voice control: Apertus output is never trusted (spec §6.4). Uses a scripted fake LLM."""
from __future__ import annotations

import json

import pytest

from backend import apertus
from backend.options import load_options
from tests.conftest import load_case

OPTIONS = load_options()
SPEC_SCREEN = {"builder": "checkin_builder"}
DRAFT = {"face": "oval", "skin": "skin_3", "hair": {"style": "short", "colour": "black"},
         "beard": {"style": "full", "colour": "brown"}, "glasses": None, "hat": None}


class FakeLLM:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls: list[list[dict]] = []

    def complete(self, messages):
        self.calls.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply)


def answer(actions, confidence=0.95, reply="Done.", clarify=None):
    return {"actions": actions, "reply": reply, "clarify": clarify, "confidence": confidence}


def run(llm, transcript="x", screen="checkin_builder", draft=DRAFT, language="en"):
    return apertus.interpret(transcript, screen, draft, language, llm=llm, options=OPTIONS)


@pytest.mark.case("T8")
def test_two_valid_actions_from_one_utterance():
    case = load_case("T8")
    llm = FakeLLM(answer(case["expected"]["actions"]))
    out = run(llm, case["input"]["transcript"], SPEC_SCREEN[case["input"]["screen"]])
    assert out["actions"] == case["expected"]["actions"]


@pytest.mark.case("T9")
def test_unknown_value_is_dropped_and_guest_asked_again():
    case = load_case("T9")
    llm = FakeLLM(answer([{"type": "set_style", "layer": "scarf", "value": "wrap"},
                          {"type": "set_colour", "layer": "scarf", "value": "purple"}]))
    out = run(llm, case["input"]["transcript"])
    assert out["actions"] == case["expected"]["actions"]
    assert out["reply"] == apertus.ASK_AGAIN


@pytest.mark.case("T10")
def test_action_not_allowed_on_screen_is_dropped():
    case = load_case("T10")
    llm = FakeLLM(answer(case["input"]["llm_actions"]))
    screen = SPEC_SCREEN[case["input"]["screen"]]
    assert run(llm, "Ranjith 1998", screen)["actions"] == case["expected"]["actions"]


def test_llm_unreachable_gives_fallback_reply():
    out = run(FakeLLM(apertus.LLMError("offline")))
    assert out == {"actions": [], "reply": apertus.FALLBACK, "clarify": None}


def test_invalid_json_is_retried_once_then_fallback():
    llm = FakeLLM("not json", "still not json")
    out = run(llm)
    assert len(llm.calls) == 2
    assert out["reply"] == apertus.FALLBACK and out["actions"] == []


def test_invalid_json_then_valid_json_applies_actions():
    llm = FakeLLM("oops", answer([{"type": "remove", "layer": "beard"}]))
    assert run(llm)["actions"] == [{"type": "remove", "layer": "beard"}]


def test_json_inside_markdown_fence_is_accepted():
    raw = "```json\n" + json.dumps(answer([{"type": "undo"}])) + "\n```"
    assert run(FakeLLM(raw))["actions"] == [{"type": "undo"}]


def test_medium_confidence_asks_the_clarify_question_without_applying():
    clarify = {"question": "Blue or black?", "options": ["blue", "black"]}
    llm = FakeLLM(answer([{"type": "set_colour", "layer": "hair", "value": "blue"}], 0.7,
                         clarify=clarify))
    out = run(llm)
    assert out["actions"] == [] and out["clarify"] == clarify and out["reply"] == "Blue or black?"


def test_low_confidence_asks_guest_to_use_screen():
    llm = FakeLLM(answer([{"type": "set_colour", "layer": "hair", "value": "blue"}], 0.3))
    out = run(llm)
    assert out["actions"] == [] and out["reply"] == apertus.USE_SCREEN


def test_unknown_screen_drops_everything():
    llm = FakeLLM(answer([{"type": "help"}]))
    assert run(llm, screen="admin")["actions"] == []


@pytest.mark.parametrize("action,screen", [
    ({"type": "set_face", "value": "round"}, "lockout_builder"),
    ({"type": "set_skin", "value": "darker"}, "checkin_builder"),
    ({"type": "set_skin", "value": "skin_6"}, "checkin_builder"),
    ({"type": "set_style", "layer": "glasses", "value": "heart_shades"}, "checkin_builder"),
    ({"type": "set_colour", "layer": "beard", "value": "red"}, "checkin_builder"),
    ({"type": "randomise", "layers": ["hat", "glasses"]}, "checkin_builder"),
    ({"type": "save"}, "checkin_builder"),
    ({"type": "check_twin"}, "lockout_builder"),
    ({"type": "set_language", "value": "fr"}, "start"),
    ({"type": "set_room", "value": "214"}, "checkin"),
    ({"type": "select_guest", "index": 1}, "checkin"),
    ({"type": "select_guest", "name": "Priya"}, "checkin"),
    ({"type": "set_key", "first_name": "Jürg", "birth_year": 1985}, "lockout"),
    ({"type": "next"}, "result"),
])
def test_valid_actions_pass(action, screen):
    assert apertus.validate_actions([action], screen, OPTIONS) == [action]


@pytest.mark.parametrize("action,screen", [
    ({"type": "randomise"}, "lockout_builder"),
    ({"type": "save"}, "lockout_builder"),
    ({"type": "check_twin"}, "checkin_builder"),
    ({"type": "set_colour", "layer": "glasses", "value": "red"}, "checkin_builder"),
    ({"type": "set_style", "layer": "hat", "value": "top_hat"}, "checkin_builder"),
    ({"type": "remove", "layer": "face"}, "checkin_builder"),
    ({"type": "set_language", "value": "es"}, "start"),
    ({"type": "set_room", "value": "two-one-four"}, "checkin"),
    ({"type": "set_key", "first_name": "Ranjith", "birth_year": 1850}, "lockout"),
    ({"type": "grant_access"}, "lockout_builder"),
    ("set_face round", "checkin_builder"),
])
def test_invalid_actions_dropped(action, screen):
    assert apertus.validate_actions([action], screen, OPTIONS) == []


def test_spoken_code_is_normalised():
    out = apertus.validate_actions([{"type": "set_code", "value": "a7 k9-q2"}], "checkin", OPTIONS)
    assert out == [{"type": "set_code", "value": "A7K9Q2"}]


def test_unexpected_fields_are_stripped():
    out = apertus.validate_actions([{"type": "remove", "layer": "beard", "room": "214"}],
                                   "checkin_builder", OPTIONS)
    assert out == [{"type": "remove", "layer": "beard"}]


def test_llm_receives_only_transcript_draft_screen_language_and_public_options():
    llm = FakeLLM(answer([]))
    run(llm, "blue cap", "checkin_builder", DRAFT, "de")
    system, user = llm.calls[0]
    assert system["role"] == "system" and user["role"] == "user"
    assert "checkin_builder" in system["content"] and "blue_cap" in system["content"]
    assert json.loads(user["content"]) == {"transcript": "blue cap", "draft": DRAFT,
                                           "screen": "checkin_builder", "language": "de"}
