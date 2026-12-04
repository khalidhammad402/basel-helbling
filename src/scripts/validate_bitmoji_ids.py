"""Validate Bitmoji option IDs against the live preview server (spec AVATAR_LIVE_PREVIEW_SPEC §5).

For every parameter and candidate value: render the known-good base URL with only that one
parameter changed, fetch it via the same code path as the /avatar proxy, and classify:
  ok        HTTP 200, image/png, bytes differ from the base image (visible effect)
  no_effect HTTP 200 but identical to base (ignored by the server)
  error     non-200 / not an image / network failure
`-1` ("none") is kept as ok whenever it renders.

Outputs (relative to src/):
  results/bitmoji_validation.json  full report (status, size, sha256 per value)
  results/bitmoji_ids.json         only the ok values per parameter
  results/thumbs/<param>_<value>.png
  results/sheets/<param>_<n>.png   labelled contact sheets for picking (needs Pillow)

Usage (from repo root):
  .venv/Scripts/python src/scripts/validate_bitmoji_ids.py            # full catalogue
  .venv/Scripts/python src/scripts/validate_bitmoji_ids.py --spec-only # only the spec's candidate table
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
from backend.bitmoji import BitmojiError, build_query, fetch_png  # noqa: E402

RESULTS = SRC / "results"
CATALOGUE_URL = "https://api.bitmoji.com/avatar-builder-v3/assets"

PARAMS = [
    "face_proportion", "jaw", "hair", "beard", "glasses", "hat",
    "hair_tone", "beard_tone", "skin_tone", "pupil_tone",
]

# Candidate table from the spec (used with --spec-only).
SPEC_CANDIDATES = {
    "face_proportion": [1, 4, 7, 10, 13, 16],
    "jaw": [1388, 1389, 1390, 1391, 1392, 1393],
    "hair": [1305, 1328, 1302, 1330, 1346, 1723, 1711, 1306, 1721, 1722],
    "beard": [-1, 1343, 1344, 1345, 1628, 1629, 1630, 2276, 1636, 2212, 2321],
    "glasses": [-1, 2900, 2901, 2841, 2842, 2853, 2854, 2855],
    "hat": [-1, 2868, 2869, 2870, 2871, 2856, 2857, 2858],
    "hair_tone": [2039326, 2566954, 3613466, 4795690, 5587258, 7164990, 6632737, 6700839],
    "beard_tone": [0, 1579802, 3415562, 3218460, 3615014, 4271653, 5844766, 3875595],
    "skin_tone": [9655597, 16764057, 11831872, 8080170, 9657655, 16691590, 13280865, 7355935],
}


def catalogue_candidates() -> dict[str, list[int]]:
    r = httpx.get(CATALOGUE_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    cats = r.json()["traits"]["male"]["cm"]["categories"]
    out = {}
    for c in cats:
        if c["key"] in PARAMS:
            out[c["key"]] = [o["value"] for o in c.get("options", [])]
    return out


def probe(param: str, value: int, base_hash: str) -> dict:
    query = build_query({param: value})
    rec = {"value": value}
    for attempt in range(3):
        try:
            data = fetch_png(query)
            break
        except BitmojiError as e:
            rec.update(status="error", detail=str(e))
            if "429" in str(e) or "Could not reach" in str(e):
                time.sleep(2 * (attempt + 1))
                continue
            return rec
    else:
        return rec
    h = hashlib.sha256(data).hexdigest()
    rec.update(size=len(data), sha256=h)
    if value == -1 or h != base_hash:
        rec["status"] = "ok"
        (RESULTS / "thumbs" / f"{param}_{value}.png").write_bytes(data)
    else:
        rec["status"] = "no_effect"
    rec.pop("detail", None)
    return rec


def contact_sheets(report: dict) -> None:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("Pillow not installed; skipping contact sheets")
        return
    sheets = RESULTS / "sheets"
    sheets.mkdir(exist_ok=True)
    cell, cols, per = 160, 8, 48
    for param, recs in report["params"].items():
        oks = [r for r in recs if r["status"] == "ok"]
        for n in range(0, len(oks), per):
            chunk = oks[n:n + per]
            rows = (len(chunk) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * cell, rows * (cell + 18)), "white")
            draw = ImageDraw.Draw(sheet)
            for i, r in enumerate(chunk):
                img = Image.open(RESULTS / "thumbs" / f"{param}_{r['value']}.png").convert("RGBA")
                img.thumbnail((cell, cell))
                x, y = (i % cols) * cell, (i // cols) * (cell + 18)
                bg = Image.new("RGBA", img.size, (235, 235, 235, 255))
                bg.alpha_composite(img)
                sheet.paste(bg.convert("RGB"), (x + (cell - img.width) // 2, y))
                draw.text((x + 4, y + cell + 2), str(r["value"]), fill="black")
            sheet.save(sheets / f"{param}_{n // per}.png")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec-only", action="store_true", help="only the spec's candidate table")
    ap.add_argument("--params", nargs="*", help="restrict to these parameters")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    (RESULTS / "thumbs").mkdir(parents=True, exist_ok=True)
    cands = SPEC_CANDIDATES if args.spec_only else catalogue_candidates()
    if args.params:
        cands = {k: v for k, v in cands.items() if k in args.params}

    base_q = build_query()
    base = fetch_png(base_q)
    base_hash = hashlib.sha256(base).hexdigest()
    (RESULTS / "thumbs" / "base.png").write_bytes(base)

    report = {"base_query": base_q, "base_sha256": base_hash, "params": {}}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for param, values in cands.items():
            recs = list(pool.map(lambda v: probe(param, v, base_hash), values))
            report["params"][param] = recs
            counts = {s: sum(r["status"] == s for r in recs) for s in ("ok", "no_effect", "error")}
            print(f"{param:16s} {len(values):4d} candidates -> {counts}")

    (RESULTS / "bitmoji_validation.json").write_text(json.dumps(report, indent=1))
    ok = {p: [r["value"] for r in recs if r["status"] == "ok"] for p, recs in report["params"].items()}
    (RESULTS / "bitmoji_ids.json").write_text(json.dumps(ok, indent=1))
    contact_sheets(report)
    print("wrote", RESULTS / "bitmoji_ids.json")


if __name__ == "__main__":
    main()
