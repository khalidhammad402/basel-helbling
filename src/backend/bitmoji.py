"""Bitmoji preview client (unofficial, undocumented endpoint, demo only).

Single code path used by both the FastAPI `/avatar` proxy route and
`src/scripts/validate_bitmoji_ids.py`, so validation results reflect exactly what the
page will see. Adapted from the team's standalone `bitmoji_proxy.py`
(kept for reference in docs/reference/bitmoji_proxy.py).
"""
from __future__ import annotations

import threading
from urllib.parse import urlencode

import httpx

UPSTREAM = "https://preview.bitmoji.com/avatar-builder-v3/preview/head"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# Known-good base render (spec AVATAR_LIVE_PREVIEW_SPEC §2/§4). gender/style/rotation fixed.
BASE_PARAMS: dict[str, int] = {
    "scale": 3,
    "gender": 1,
    "style": 5,
    "rotation": 0,
    "beard": 2212,
    "brow": 1555,
    "cheek_details": 1356,
    "ear": 1423,
    "eye": 1614,
}


class BitmojiError(Exception):
    """Upstream could not deliver a PNG."""


_cache: dict[str, bytes] = {}
_cache_lock = threading.Lock()


def build_query(overrides: dict[str, int] | None = None) -> str:
    """Base params + overrides. `rotation` is always forced to 0 (other values do nothing)."""
    params = dict(BASE_PARAMS)
    if overrides:
        params.update({k: int(v) for k, v in overrides.items()})
    params["rotation"] = 0
    return urlencode(params)


def draft_to_params(draft: dict, options: dict) -> dict[str, int]:
    """Map an avatar draft (public option ids, see avatar_options.json) to Bitmoji URL params.

    Starts from options["bitmoji_base"]; unknown ids raise KeyError (callers validate first).
    A layer the page draws itself (the background scene) adds no parameter.
    """
    params: dict[str, int] = dict(options.get("bitmoji_base", BASE_PARAMS))
    layers, colours = options["layers"], options["colours"]
    for name, layer in layers.items():
        value = draft.get(name)
        by_id = {o["id"]: o for o in layer["options"]}
        if value is None:
            if layer.get("nullable"):
                params.update(layer.get("none_bitmoji", {}))
                continue
            value = layer.get("default", layer["options"][0]["id"])
        style = value["style"] if isinstance(value, dict) else value
        params.update(by_id[style].get("bitmoji", {}))
        if layer.get("has_colour") and isinstance(value, dict) and value.get("colour"):
            params[layer["colour_param"]] = colours[value["colour"]][layer["colour_param"]]
    params["rotation"] = 0
    return params


def fetch_png(query: str, timeout: float = 15.0) -> bytes:
    """Fetch the PNG for a raw query string; cached in memory by full query string.

    Raises BitmojiError on non-200, non-image response, or network failure.
    """
    with _cache_lock:
        if query in _cache:
            return _cache[query]
    try:
        r = httpx.get(
            f"{UPSTREAM}?{query}",
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            follow_redirects=True,
        )
    except httpx.HTTPError as e:  # network down, timeout, DNS, ...
        raise BitmojiError(f"Could not reach Bitmoji: {e.__class__.__name__}") from e
    if r.status_code != 200:
        raise BitmojiError(f"Bitmoji returned {r.status_code}")
    ctype = r.headers.get("content-type", "")
    if not ctype.startswith("image/png"):
        raise BitmojiError(f"Bitmoji returned non-PNG content ({ctype or 'unknown'})")
    data = r.content
    with _cache_lock:
        _cache[query] = data
    return data
