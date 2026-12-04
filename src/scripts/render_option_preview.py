"""Render every option in src/backend/avatar_options.json on top of the default draft.

Writes src/results/selected_options.png (one row per layer) so the team can eyeball the
current picks after any change to the config. Needs Pillow + internet.

Usage (from repo root):  .venv/Scripts/python src/scripts/render_option_preview.py
"""
from __future__ import annotations

import copy
import io
import json
import sys
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image, ImageDraw

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
from backend.bitmoji import draft_to_params, fetch_png  # noqa: E402

OPTIONS = json.loads((SRC / "backend" / "avatar_options.json").read_text(encoding="utf-8"))
CELL, LABEL_H = 150, 30


def render(draft: dict) -> Image.Image:
    data = fetch_png(urlencode(draft_to_params(draft, OPTIONS)))
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    im.thumbnail((CELL - 6, CELL - 6))
    return im


def main() -> None:
    base = OPTIONS["default_draft"]
    rows: list[tuple[str, list[tuple[str, dict]]]] = []
    for name, layer in OPTIONS["layers"].items():
        cells = []
        if layer.get("nullable"):
            d = copy.deepcopy(base); d[name] = None
            cells.append(("none", d))
        for opt in layer["options"]:
            d = copy.deepcopy(base)
            d[name] = {"style": opt["id"], "colour": (base.get(name) or {}).get("colour", "brown")} \
                if layer.get("has_colour") else opt["id"]
            cells.append((opt["id"], d))
        rows.append((name, cells))
    # colour row: hair + full beard in each colour
    cells = []
    for cid in OPTIONS["colours"]:
        d = copy.deepcopy(base)
        d["hair"] = {"style": "short", "colour": cid}
        d["beard"] = {"style": "full", "colour": cid}
        cells.append((cid, d))
    rows.append(("colours", cells))

    width = 110 + CELL * max(len(c) for _, c in rows)
    sheet = Image.new("RGB", (width, len(rows) * (CELL + LABEL_H)), "white")
    draw = ImageDraw.Draw(sheet)
    for r, (name, cells) in enumerate(rows):
        y = r * (CELL + LABEL_H)
        draw.text((6, y + CELL // 2), name, fill="black")
        for c, (label, d) in enumerate(cells):
            im = render(d)
            x = 110 + c * CELL
            bg = Image.new("RGBA", im.size, (238, 238, 238, 255)); bg.alpha_composite(im)
            sheet.paste(bg.convert("RGB"), (x + (CELL - im.width) // 2, y + 3))
            draw.text((x + 6, y + CELL + 4), label, fill="black")
    out = SRC / "results" / "selected_options.png"
    sheet.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
