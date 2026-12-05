"""Puzzle lockout (user decision 2026-12-05): the page gets the saved twin with two pieces
blanked and the guest fills in only those.

A piece is one item for the guest: hair and hat count as one (`field` in the option file).
Which pieces are blanked is fixed per key (HMAC of the key with the database secret), so
asking again never reveals more. Pieces the guest filled in are blanked before empty ones,
so the shown twin is not already the whole answer. An unknown key gets a made-up twin in the same form, so
the answer does not tell whether the key exists. The access decision stays in
/api/lockout/verify, which compares the complete avatar.
"""
from __future__ import annotations

import hmac
import random

SET_CHANCE = 0.6


def _rng(secret: bytes, key: str, label: str) -> random.Random:
    return random.Random(hmac.new(secret, f"{label}:{key}".encode(), "sha256").digest())


def fields(options: dict) -> dict[str, list[str]]:
    """Removable matched layers by the item they belong to (a hat belongs to the hair)."""
    out: dict[str, list[str]] = {}
    for name, layer in options["layers"].items():
        if layer.get("in_match") and layer.get("nullable"):
            out.setdefault(layer.get("field", name), []).append(name)
    return out


def missing_fields(avatar: dict, options: dict, rng: random.Random) -> list[str]:
    """Two items; one of them always has a colour (more to recall)."""
    items = fields(options)

    def choose(pool: list[str]) -> str:
        filled = [f for f in pool if any(avatar.get(name) is not None for name in items[f])]
        return rng.choice(filled or pool)

    first = choose([f for f in items if any(options["layers"][name].get("has_colour") for name in items[f])])
    second = choose([f for f in items if f != first])
    return [f for f in items if f in (first, second)]


def build(avatar: dict, options: dict, secret: bytes, key: str) -> dict:
    items = fields(options)
    missing = missing_fields(avatar, options, _rng(secret, key, "missing"))
    blank = {name for f in missing for name in items[f]}
    shown = {name: None if name in blank else avatar.get(name) for name in options["layers"]}
    return {"avatar": shown, "missing": missing}


def decoy_avatar(options: dict, secret: bytes, key: str) -> dict:
    rng = _rng(secret, key, "decoy")
    avatar: dict = {}
    for name, layer in options["layers"].items():
        if layer.get("nullable") and rng.random() > SET_CHANCE:
            avatar[name] = None
            continue
        style = rng.choice(layer["options"])["id"]
        avatar[name] = {"style": style, "colour": rng.choice(list(options["colours"]))}             if layer.get("has_colour") else style
    for names in fields(options).values():
        worn = [name for name in names if avatar[name] is not None]
        for name in worn[:-1] if rng.random() < 0.5 else worn[1:]:
            avatar[name] = None
    return avatar


def decoy(options: dict, secret: bytes, key: str) -> dict:
    return build(decoy_avatar(options, secret, key), options, secret, key)
