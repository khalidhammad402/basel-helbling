"""Avatar option set (src/backend/avatar_options.json) and avatar validation.

A valid avatar has exactly the layers in the option file:
  face, skin                 -> option id (skin defaults to the configured default)
  hair, beard (has_colour)   -> {"style": id, "colour": colour id} or null
  glasses, hat (no colour)   -> option id or null
Missing nullable layers mean "none". Unknown layers or values raise AvatarError.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

OPTIONS_FILE = Path(__file__).resolve().parent / "avatar_options.json"


class AvatarError(ValueError):
    """The avatar does not fit the option set."""


@lru_cache(maxsize=1)
def load_options() -> dict:
    return json.loads(OPTIONS_FILE.read_text(encoding="utf-8"))


def public_options(options: dict) -> dict:
    """Option set as served by GET /api/options (everything except internal notes)."""
    return {k: v for k, v in options.items() if not k.startswith("_")}


def option_ids(options: dict, layer: str) -> list[str]:
    return [o["id"] for o in options["layers"][layer]["options"]]


def _validate_layer(name: str, layer: dict, value, colours: dict):
    ids = {o["id"] for o in layer["options"]}
    if value is None:
        if layer.get("nullable"):
            return None
        if "default" in layer:
            return layer["default"]
        raise AvatarError(f"{name} is required")
    if layer.get("has_colour"):
        if not isinstance(value, dict) or set(value) != {"style", "colour"}:
            raise AvatarError(f"{name} must be {{style, colour}} or null")
        if value["style"] not in ids:
            raise AvatarError(f"unknown {name} style")
        if value["colour"] not in colours:
            raise AvatarError(f"unknown {name} colour")
        return {"style": value["style"], "colour": value["colour"]}
    if not isinstance(value, str) or value not in ids:
        raise AvatarError(f"unknown {name} option")
    return value


def validate_avatar(draft: dict, options: dict) -> dict:
    if not isinstance(draft, dict):
        raise AvatarError("avatar must be an object")
    layers = options["layers"]
    unknown = set(draft) - set(layers)
    if unknown:
        raise AvatarError(f"unknown layers: {sorted(unknown)}")
    return {name: _validate_layer(name, layer, draft.get(name), options["colours"])
            for name, layer in layers.items()}
