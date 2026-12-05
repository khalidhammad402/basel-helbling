"""Action set (spec §6.1) and the Apertus system prompt (spec §6.2).

The prompt carries only public information: the action set, the public option list, the
current screen and the guest's language. Never stored avatars, rooms, bookings, other
guests, try counters, or whether a key exists.
"""
from __future__ import annotations

import json

CHECKIN_BUILDER, LOCKOUT_BUILDER = "checkin_builder", "lockout_builder"
BUILDERS = frozenset({CHECKIN_BUILDER, LOCKOUT_BUILDER})
SCREENS = frozenset({"start", "checkin", CHECKIN_BUILDER, "lockout", LOCKOUT_BUILDER, "result"})
LANGUAGES = ("de", "fr", "it", "en")

ACTIONS: dict[str, tuple[frozenset, str, str]] = {
    "set_face": (BUILDERS, '{"type":"set_face","value":<face id>}', "Make my face rounder"),
    "set_skin": (BUILDERS, '{"type":"set_skin","value":<skin id>|"lighter"|"darker"}', "A bit darker skin"),
    "set_style": (BUILDERS, '{"type":"set_style","layer":<hair|beard|glasses|hat|scarf|background>,"value":<option id>}', "Give me a mohawk"),
    "set_colour": (BUILDERS, '{"type":"set_colour","layer":<hair|beard>,"value":<colour id>}', "Blue hair"),
    "remove": (BUILDERS, '{"type":"remove","layer":<hair|beard|glasses|hat|scarf|background>}', "No beard"),
    "undo": (BUILDERS, '{"type":"undo"}', "Undo that"),
    "redo": (BUILDERS, '{"type":"redo"}', "Redo"),
    "reset_draft": (BUILDERS, '{"type":"reset_draft"}', "Start again"),
    "randomise": (frozenset({CHECKIN_BUILDER}), '{"type":"randomise","layers":[<layer>...] (optional)}', "Pick something fun"),
    "describe_draft": (BUILDERS, '{"type":"describe_draft"}', "What does my twin look like now?"),
    "save": (frozenset({CHECKIN_BUILDER}), '{"type":"save"}', "Save it"),
    "check_twin": (frozenset({LOCKOUT_BUILDER}), '{"type":"check_twin"}', "Check my twin"),
    "next": (SCREENS, '{"type":"next"}', "Next"),
    "back": (SCREENS, '{"type":"back"}', "Go back"),
    "cancel": (SCREENS, '{"type":"cancel"}', "Cancel"),
    "help": (SCREENS, '{"type":"help"}', "What can I change?"),
    "set_language": (SCREENS, '{"type":"set_language","value":<de|fr|it|en>}', "Parlez-vous français?"),
    "set_room": (frozenset({"checkin"}), '{"type":"set_room","value":"<digits>"}', "Room two-one-four"),
    "set_code": (frozenset({"checkin"}), '{"type":"set_code","value":"<letters and digits>"}', "My code is R A N J 1998"),
    "select_guest": (frozenset({"checkin"}), '{"type":"select_guest","index":<0-based int>} or {"type":"select_guest","name":"<first name>"}', "I'm Priya"),
    "set_key": (frozenset({"lockout"}), '{"type":"set_key","first_name":"<name>","birth_year":<4-digit int>}', "Ranjith, neunzehnhundertachtundneunzig"),
}

RESPONSE_FORMAT = (
    '{"actions": [<action>, ...], "reply": "<one short sentence for the guest>", '
    '"clarify": null | {"question": "<question>", "options": ["<option id>", ...]}, '
    '"confidence": <0.0-1.0>}'
)


def option_list(options: dict) -> dict:
    """Public option ids (with labels) for every layer, plus the shared colours."""
    out: dict = {}
    for name, layer in options["layers"].items():
        out[name] = {o["id"]: o["label"] for o in layer["options"]}
        if layer.get("nullable"):
            out[name]["(remove)"] = "none"
    out["colours (hair and beard only)"] = {cid: c["label"] for cid, c in options["colours"].items()}
    return out


def system_prompt(screen: str, language: str, options: dict) -> str:
    allowed = [name for name, (screens, _, _) in ACTIONS.items() if screen in screens]
    action_lines = "\n".join(
        f"- {name}: {fmt}  e.g. \"{example}\"  (screens: {', '.join(sorted(screens))})"
        for name, (screens, fmt, example) in ACTIONS.items()
    )
    return f"""You are the voice interpreter of a hotel service robot.
The guest speaks; you turn what they say into actions for the screen. The guest can do the
same with buttons. You never decide anything about access, rooms or bookings, and you never
see or describe a saved twin.

Current screen: {screen}
Actions allowed on this screen: {', '.join(allowed)}
Guest language: {language}. Write "reply" (and any clarify question) in this language.

All actions:
{action_lines}

Option ids (use ids exactly as written; never invent new ones):
{json.dumps(option_list(options), ensure_ascii=False, indent=1)}

Rules:
- Answer with ONE JSON object only, no other text: {RESPONSE_FORMAT}
- Use only the action types listed above; there are no others. Choosing hair, a beard,
  glasses, a hat, a scarf or a background scene is always set_style with that layer, e.g. {{"type":"set_style","layer":"glasses","value":"<glasses id>"}}.
- One utterance can contain several actions, e.g. "round face, blue hair, no hat" gives 3 actions.
- "<colour> <hair|beard>" is set_colour; a hat or glasses colour is part of the option id
  (e.g. "blue cap" is set_style hat blue_cap).
- A hat replaces the hair and a hairstyle replaces the hat; the screen does that itself, so
  send only the one action the guest asked for.
- If the guest asks for an item or colour that is not in the option ids, do NOT substitute
  something else and do NOT change other layers: return no action for it.
- Convert spoken numbers in any language to digits: rooms, codes and 4-digit birth years.
- The check-in code is the first 4 letters of the guest's first name followed by the birth
  year, e.g. "Ranjith, born 1998" is set_code RANJ1998.
- If the request does not fit an allowed action or an option id, return no actions and say so
  briefly in "reply".
- If you are unsure, return no actions, a "clarify" question with up to 3 option ids, and a
  low confidence.
- describe_draft and help: put the answer in "reply", using the draft you are given.
"""


def user_message(transcript: str, draft: dict | None, screen: str, language: str) -> str:
    return json.dumps({"transcript": transcript, "draft": draft, "screen": screen,
                       "language": language}, ensure_ascii=False)
