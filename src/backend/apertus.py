"""Apertus voice interpreter (spec §6). Apertus output is never trusted.

interpret() asks the LLM for actions, then validate_actions() keeps only actions whose type
is allowed on the current screen and whose layer/value is in the option list. Confidence
decides whether actions are applied, a clarify question is asked, or the guest is sent to
the screen. If the LLM is unreachable, the touch flow keeps working and the guest gets a
fixed fallback reply.
"""
from __future__ import annotations

import json
import re
from datetime import date

import httpx

from backend.config import Settings
from backend.keys import MIN_BIRTH_YEAR
from backend.options import option_ids
from backend.prompts import ACTIONS, LANGUAGES, SCREENS, system_prompt, user_message

FALLBACK = "Sorry, please try again or use the screen."
ASK_AGAIN = "Sorry, I can't do that. Please try again or use the screen."
USE_SCREEN = "I'm not sure what you meant. Please use the screen."
PARTIAL = "Done. I could not do all of that, please check the screen."
MAX_REPLY_CHARS = 300
NAME_RE = re.compile(r"^[^\W\d_]+(?:[ '\-][^\W\d_]+)*$")


class LLMError(Exception):
    """The LLM endpoint is unreachable or returned an unusable HTTP response."""


class ApertusClient:
    """OpenAI-compatible chat-completions client for {LLM_BASE_URL}/chat/completions."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def complete(self, messages: list[dict]) -> str:
        s = self.settings
        if not s.llm_base_url:
            raise LLMError("LLM_BASE_URL is not configured")
        try:
            r = httpx.post(
                f"{s.llm_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {s.llm_api_key}"},
                json={"model": s.llm_name, "messages": messages, "temperature": 0,
                      "max_tokens": 500},
                timeout=s.llm_timeout_s,
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"] or ""
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as e:
            raise LLMError(f"{e.__class__.__name__}") from e


def parse_response(text: str) -> dict | None:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _layer_value(options: dict, layer, value, *, colour: bool) -> bool:
    layers = options["layers"]
    if layer not in layers or layer in ("face", "skin"):
        return False
    if colour:
        return bool(layers[layer].get("has_colour")) and value in options["colours"]
    return value in option_ids(options, layer)


def _clean(action: dict, options: dict) -> dict | None:
    kind = action["type"]
    layers = options["layers"]
    if kind == "set_face":
        return {"type": kind, "value": action.get("value")} \
            if action.get("value") in option_ids(options, "face") else None
    if kind == "set_skin":
        ok = action.get("value") in (*option_ids(options, "skin"), "lighter", "darker")
        return {"type": kind, "value": action["value"]} if ok else None
    if kind in ("set_style", "set_colour"):
        layer, value = action.get("layer"), action.get("value")
        ok = _layer_value(options, layer, value, colour=kind == "set_colour")
        return {"type": kind, "layer": layer, "value": value} if ok else None
    if kind == "remove":
        layer = action.get("layer")
        return {"type": kind, "layer": layer} if layer in layers and layers[layer].get("nullable") else None
    if kind == "randomise":
        if "layers" not in action:
            return {"type": kind}
        chosen = action["layers"]
        ok = isinstance(chosen, list) and chosen and all(l in layers for l in chosen)
        return {"type": kind, "layers": chosen} if ok else None
    if kind == "set_language":
        return {"type": kind, "value": action.get("value")} if action.get("value") in LANGUAGES else None
    if kind == "set_room":
        value = str(action.get("value", ""))
        return {"type": kind, "value": value} if re.fullmatch(r"\d{1,5}", value) else None
    if kind == "set_code":
        value = re.sub(r"[^A-Za-z0-9]", "", str(action.get("value", ""))).upper()
        return {"type": kind, "value": value} if 4 <= len(value) <= 12 else None
    if kind == "select_guest":
        if isinstance(action.get("index"), int) and not isinstance(action["index"], bool) \
                and 0 <= action["index"] < 20:
            return {"type": kind, "index": action["index"]}
        name = action.get("name")
        return {"type": kind, "name": name.strip()} \
            if isinstance(name, str) and NAME_RE.match(name.strip()) else None
    if kind == "set_key":
        name, year = action.get("first_name"), action.get("birth_year")
        if isinstance(year, str) and year.isdigit():
            year = int(year)
        ok = (isinstance(name, str) and NAME_RE.match(name.strip()) and isinstance(year, int)
              and not isinstance(year, bool) and MIN_BIRTH_YEAR <= year <= date.today().year)
        return {"type": kind, "first_name": name.strip(), "birth_year": year} if ok else None
    return {"type": kind}


def validate_actions(raw_actions, screen: str, options: dict) -> list[dict]:
    if not isinstance(raw_actions, list) or screen not in SCREENS:
        return []
    valid = []
    for action in raw_actions:
        if not isinstance(action, dict) or action.get("type") not in ACTIONS:
            continue
        if screen not in ACTIONS[action["type"]][0]:
            continue
        cleaned = _clean(action, options)
        if cleaned is not None:
            valid.append(cleaned)
    return valid


def _clarify(raw) -> dict | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("question"), str):
        return None
    opts = raw.get("options") if isinstance(raw.get("options"), list) else []
    return {"question": raw["question"][:MAX_REPLY_CHARS],
            "options": [str(o)[:40] for o in opts[:3]]}


def _confidence(raw, default: float) -> float:
    try:
        return max(0.0, min(1.0, float(raw)))
    except (TypeError, ValueError):
        return default


def interpret(transcript: str, screen: str, draft: dict | None, language: str, *, llm,
              options: dict, settings: Settings | None = None) -> dict:
    s = settings or Settings()
    messages = [{"role": "system", "content": system_prompt(screen, language, options)},
                {"role": "user", "content": user_message(transcript, draft, screen, language)}]
    data = None
    for _ in range(2):
        try:
            data = parse_response(llm.complete(messages))
        except LLMError:
            return {"actions": [], "reply": FALLBACK, "clarify": None}
        if data is not None:
            break
    if data is None:
        return {"actions": [], "reply": FALLBACK, "clarify": None}

    confidence = _confidence(data.get("confidence"), s.confidence_apply)
    clarify = _clarify(data.get("clarify"))
    reply = data.get("reply") if isinstance(data.get("reply"), str) else ""
    if confidence < s.confidence_clarify:
        return {"actions": [], "reply": USE_SCREEN, "clarify": None}
    if confidence < s.confidence_apply:
        return {"actions": [], "reply": clarify["question"] if clarify else ASK_AGAIN,
                "clarify": clarify}

    raw = data.get("actions") if isinstance(data.get("actions"), list) else []
    actions = validate_actions(raw, screen, options)
    if raw and not actions:
        return {"actions": [], "reply": ASK_AGAIN, "clarify": None}
    if len(actions) < len(raw):
        reply = PARTIAL
    return {"actions": actions, "reply": (reply or "OK.")[:MAX_REPLY_CHARS],
            "clarify": None if actions else clarify}
