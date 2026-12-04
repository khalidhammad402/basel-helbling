"""Exact avatar matching (spec §3.3). Skin tone is ignored; no partial or fuzzy matching."""
from __future__ import annotations

import hmac

from backend.options import load_options


def canonical(avatar: dict, options: dict | None = None) -> str:
    """face=<id>|<layer>=<style:colour | id | none>... for every layer that counts in the match."""
    options = options or load_options()
    parts = []
    for name, layer in options["layers"].items():
        if not layer.get("in_match"):
            continue
        value = avatar.get(name)
        if value is None:
            text = "none"
        elif isinstance(value, dict):
            text = f"{value['style']}:{value['colour']}"
        else:
            text = value
        parts.append(f"{name}={text}")
    return "|".join(parts)


def avatars_match(a: dict, b: dict, options: dict | None = None) -> bool:
    return hmac.compare_digest(canonical(a, options).encode(), canonical(b, options).encode())
