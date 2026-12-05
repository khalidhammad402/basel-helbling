"""Press every button of the twin builder in a real browser and check stars and tools.

Keeps its own small model of the draft and the undo history and compares it with the page
after every press: lit stars, pressed tile, Undo, Redo and whether Save is on (only with
three items; hair and hat are one item). Then checks that the robot's
line follows the stars up and down, that Surprise me always gives three stars, the
memorise view (closes by itself, by the cross and by Escape) and every tile of the puzzle.
Needs network (Bitmoji) and playwright; uses the installed Edge.

Usage (repo root):  .venv/Scripts/python src/scripts/ui_buttons.py [output folder]
"""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

import ui_smoke
from ui_smoke import expect, free_port, start_backend

FIELDS = (("hair", "hat"), ("beard",), ("glasses",), ("scarf",), ("background",))
TABS = ("face", *(field[0] for field in FIELDS))
SURPRISES = 25
counts = {"presses": 0}


def field_of(tab: str) -> tuple[str, ...]:
    return next((field for field in FIELDS if field[0] == tab), (tab,))


class Model:
    """What the page should show after each press."""

    def __init__(self, options: dict, face: str):
        self.options = options
        self.start = {**options["default_draft"], "face": face}
        self.draft = dict(self.start)
        self.past: list[dict] = []
        self.future: list[dict] = []

    def stars(self) -> int:
        if "surprise" in self.draft:
            return 3
        return min(3, sum(any(self.draft.get(name) != self.start.get(name) for name in field) for field in FIELDS))

    def push(self, draft: dict) -> None:
        if draft != self.draft:
            self.past.append(self.draft)
            self.future = []
            self.draft = draft

    def tile(self, tab: str, layer: str, option: str) -> None:
        cleared = {**self.draft, **{name: None for name in field_of(tab)}}
        if not option:
            self.push(cleared)
        elif self.options["layers"][layer]["has_colour"]:
            colour = (self.draft[layer] or {}).get("colour", next(iter(self.options["colours"])))
            self.push({**cleared, layer: {"style": option, "colour": colour}})
        else:
            self.push({**cleared, layer: option})

    def swatch(self, tab: str, colour: str) -> None:
        if tab == "face":
            self.push({**self.draft, "skin": colour})
        elif self.draft[tab]:
            self.push({**self.draft, tab: {**self.draft[tab], "colour": colour}})

    def undo(self) -> None:
        if self.past:
            self.future.append(self.draft)
            self.draft = self.past.pop()

    def redo(self) -> None:
        if self.future:
            self.past.append(self.draft)
            self.draft = self.future.pop()

    def pressed(self, tab: str) -> str:
        value = next((self.draft[name] for name in field_of(tab) if self.draft.get(name)), None)
        return (value["style"] if isinstance(value, dict) else value) or ""


def same_as_model(page: Page, model: Model, what: str) -> None:
    counts["presses"] += 1
    page.wait_for_timeout(40)
    seen = (page.locator("#stars svg.on").count(), page.is_enabled('[data-act="undo"]'),
            page.is_enabled('[data-act="redo"]'), page.is_enabled("#primary"))
    wanted = (model.stars(), bool(model.past), bool(model.future), model.stars() == 3)
    if seen != wanted:
        expect(False, f"{what}: stars, undo, redo, save are {seen}, should be {wanted}")
    tab = page.get_attribute('#tabs [aria-selected="true"]', "data-tab")
    if "surprise" not in model.draft and tab != "face":
        pressed = page.eval_on_selector_all('#tiles .tile[aria-pressed="true"]', "tiles => tiles.map(t => t.dataset.id)")
        if pressed != [model.pressed(tab)]:
            expect(False, f"{what}: pressed tile is {pressed}, should be {[model.pressed(tab)]}")


def line(page: Page) -> str:
    page.wait_for_timeout(1300)
    return page.inner_text("#botSay .bot-text")


def tool(page: Page, model: Model, name: str) -> None:
    if page.is_enabled(f'[data-act="{name}"]'):
        page.click(f'[data-act="{name}"]')
        getattr(model, name)()
    same_as_model(page, model, name)


def check_in(page: Page, room: str, code: str) -> None:
    page.click('[data-go="checkin"]')
    page.fill("#room", room)
    page.fill("#code", code)
    page.click("#primary")
    page.wait_for_selector("#skipCam")
    page.click("#skipCam")
    page.wait_for_selector("#avbox .av.on")
    page.wait_for_timeout(600)


def every_tile_and_colour(page: Page, model: Model, options: dict) -> None:
    before = len(ui_smoke.problems)
    for tab in TABS:
        page.click(f'#tabs [data-tab="{tab}"]')
        for option, layer in page.eval_on_selector_all("#tiles .tile", "tiles => tiles.map(t => [t.dataset.id, t.dataset.layer])"):
            page.click(f'#tiles [data-id="{option}"]')
            if tab == "face":
                model.push({**model.draft, "face": option})
            else:
                model.tile(tab, layer, option)
            same_as_model(page, model, f"{tab} tile {option or 'none'}")
            for colour in page.eval_on_selector_all("#swatches .swatch:enabled", "all => all.map(s => s.dataset.id)")[:3]:
                page.click(f'#swatches [data-id="{colour}"]')
                model.swatch(tab, colour)
                same_as_model(page, model, f"{tab} colour {colour}")
        if options["layers"][tab]["has_colour"]:
            page.click('#tiles [data-id=""]')
            model.tile(tab, tab, "")
            same_as_model(page, model, f"{tab} none again")
            expect(page.locator("#swatches .swatch:enabled").count() == 0, f"{tab}: colours are off while nothing is chosen")
    expect(len(ui_smoke.problems) == before, f"every tile and colour keeps stars, pressed tile, Undo and Redo right ({counts['presses']} presses)")


def undo_and_redo_all(page: Page, model: Model) -> None:
    before, steps = len(ui_smoke.problems), len(model.past)
    for name in ("undo", "redo", "undo"):
        for _ in range(steps + 1):
            tool(page, model, name)
    expect(len(ui_smoke.problems) == before and model.stars() == 0,
           f"Undo and Redo walk the whole history ({steps} steps) and the stars follow")


def line_follows_stars(page: Page, model: Model, words: dict) -> None:
    for tab, layer, option in (("hair", "hat", "crown"), ("scarf", "scarf", "green_scarf"), ("background", "background", "space")):
        page.click(f'#tabs [data-tab="{tab}"]')
        page.click(f'#tiles [data-id="{option}"]')
        model.tile(tab, layer, option)
        same_as_model(page, model, f"{tab} {option}")
    expect(page.locator("#avbox .scarf.on").count() == 1 and page.locator("#swatches .swatch:enabled").count() == 0,
           "the scarf is drawn on the twin, and with a hat on the hair colours are off")
    expect(line(page) == words["d3"], "three stars: the robot says the three-star line")
    tool(page, model, "undo")
    expect(line(page) == words["d2"], "Undo to two stars: the robot's line goes down with them")
    page.click('[data-act="reset_draft"]')
    model.push(dict(model.start))
    same_as_model(page, model, "Start again")
    expect(line(page) == words["d0"], "Start again: no stars and the robot asks for items again")


def surprise(page: Page, model: Model) -> None:
    before = len(ui_smoke.problems)
    picture = page.get_attribute("#avbox .av.on", "src")
    for n in range(SURPRISES):
        page.click("#surprise")
        model.push({"surprise": n})
        same_as_model(page, model, f"Surprise me, press {n + 1}")
    for n in range(6):
        page.click("#surprise", no_wait_after=True)
        model.push({"surprise": SURPRISES + n})
    same_as_model(page, model, "Surprise me, six fast presses")
    expect(len(ui_smoke.problems) == before, f"Surprise me gives three stars on each of {SURPRISES + 6} presses")
    page.wait_for_function("was => document.querySelector('#avbox .av.on')?.src !== was", arg=picture, timeout=20000)
    expect(True, "Surprise me changes the picture")
    for _ in range(3):
        tool(page, model, "undo")
    page.click('[data-act="reset_draft"]')
    model.push(dict(model.start))
    same_as_model(page, model, "Start again after Surprise me")
    tool(page, model, "undo")
    expect(len(ui_smoke.problems) == before, "Undo and Start again work after Surprise me")


def memorise(page: Page, close: str) -> float:
    page.click("#primary")
    page.wait_for_selector("#memo:not([hidden])")
    opened = time.perf_counter()
    if close == "cross":
        page.wait_for_timeout(700)
        page.click("#memoClose")
    elif close == "escape":
        page.wait_for_timeout(700)
        page.keyboard.press("Escape")
    page.wait_for_selector(".builder[data-outcome='saved']", timeout=9000)
    shown = time.perf_counter() - opened
    expect(page.locator("#memo:not([hidden])").count() == 0 and page.get_attribute("body", "data-screen") == "result",
           f"memorise view closed by {close} after {shown:.1f} s and the saved screen follows")
    page.click("#primary")
    page.wait_for_selector('body[data-mode="face"]')
    return shown


def puzzle(page: Page, options: dict) -> None:
    page.click('[data-go="lockout"]')
    page.fill("#firstName", "Li")
    page.fill("#birthYear", "1990")
    page.click("#primary")
    page.wait_for_selector("#avbox .av.on")
    missing = page.eval_on_selector_all("#tabs [role=tab]", "tabs => tabs.map(t => t.dataset.tab)")
    expect(len(missing) == 2 and page.locator("#meter:not([hidden])").count() == 0 and page.locator("#surprise:not([hidden])").count() == 0,
           f"puzzle shows two tabs {missing}, no stars and no Surprise me")
    ok = True
    for tab in missing:
        page.click(f'#tabs [data-tab="{tab}"]')
        tiles = page.eval_on_selector_all("#tiles .tile", "tiles => tiles.map(t => t.dataset.id)")
        ok = ok and len(tiles) == sum(len(options["layers"][name]["options"]) for name in field_of(tab)) + 1
        for option in tiles:
            page.click(f'#tiles [data-id="{option}"]')
            page.wait_for_timeout(40)
            ok = ok and page.get_attribute(f'#tiles [data-id="{option}"]', "aria-pressed") == "true"
    expect(ok, "every puzzle tile can be pressed and shows as chosen")
    page.fill("#typed", "give me a round face")
    page.press("#typed", "Enter")
    page.wait_for_timeout(300)
    page.click("#primary")
    page.wait_for_selector("#tries svg.lost")
    expect(page.locator("#tries svg.lost").count() == 1, "a wrong puzzle costs one key")
    page.click("#cancel")
    page.wait_for_selector('body[data-mode="face"]')


def run(page: Page, base: str, out: Path) -> None:
    options = httpx.get(f"{base}api/options", timeout=5).json()
    page.goto(base)
    page.wait_for_function("document.querySelector('#greet').textContent.length > 0")
    words = page.evaluate("import('/i18n.js').then(m => m.STRINGS.en)")
    check_in(page, "112", "LI1990")
    model = Model(options, page.get_attribute('#tiles .tile[aria-pressed="true"]', "data-id"))
    same_as_model(page, model, "fresh builder")
    tool(page, model, "undo")
    tool(page, model, "redo")
    page.click('[data-act="reset_draft"]')
    same_as_model(page, model, "Start again on a fresh twin")
    expect(not ui_smoke.problems, "fresh builder: no stars, Undo, Redo and Save are off, Start again changes nothing")

    every_tile_and_colour(page, model, options)
    undo_and_redo_all(page, model)
    line_follows_stars(page, model, words)
    surprise(page, model)
    page.click("#langs [data-lang=de]")
    page.wait_for_timeout(300)
    german = page.inner_text('#tabs [data-tab="background"]') == "Szene" and page.locator("#stars svg.on").count() == model.stars()
    page.click("#langs [data-lang=en]")
    expect(german, "language switch renames the tabs and keeps the stars")
    page.screenshot(path=str(out / "buttons-builder.png"))

    page.click("#surprise")
    shown = memorise(page, "itself")
    expect(4.5 <= shown <= 6.5, f"memorise view stays about five seconds ({shown:.1f} s)")
    for room, code, close in (("305", "JURG1985", "cross"), ("214", "RANJ1998", "escape")):
        check_in(page, room, code)
        page.click("#surprise")
        expect(memorise(page, close) < 3, f"{close} closes the memorise view early")
    puzzle(page, options)


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hoteltwin-buttons-"))
    out.mkdir(parents=True, exist_ok=True)
    port = free_port()
    with tempfile.TemporaryDirectory() as tmp:
        server = start_backend(port, Path(tmp) / "buttons.db")
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="msedge")
                page = browser.new_page(viewport={"width": 1280, "height": 800})
                errors: list[str] = []
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append(str(e)))
                try:
                    run(page, f"http://127.0.0.1:{port}/", out)
                finally:
                    page.screenshot(path=str(out / "buttons-last.png"))
                    expect(not errors, f"no browser errors {errors[:3] if errors else ''}")
                    browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)
    print(f"\n{counts['presses']} presses compared\n{'all good' if not ui_smoke.problems else f'{len(ui_smoke.problems)} problem(s)'}")
    return 1 if ui_smoke.problems else 0


if __name__ == "__main__":
    sys.exit(main())
