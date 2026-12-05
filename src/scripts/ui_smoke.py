"""Drive the real page in a browser against a real backend and save screenshots.

Starts the backend on a spare port with a throwaway database, runs check-in, a wrong and
a right lockout rebuild, and a typed voice request (live Apertus, if .env is set), then
prints what it saw. Needs network (Bitmoji) and: pip install playwright (uses the installed
Edge or Chrome, no browser download).

Usage (repo root):  .venv/Scripts/python src/scripts/ui_smoke.py [output folder]
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

SRC = Path(__file__).resolve().parents[1]
TWIN = [("hat", "crown"), ("glasses", "heart_shades")]
problems: list[str] = []


def expect(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        problems.append(what)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_backend(port: int, db: Path) -> subprocess.Popen:
    env = {**os.environ, "HOTELTWIN_DB": str(db)}
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port),
                               "--log-level", "warning"], cwd=SRC, env=env)
    for _ in range(60):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/options", timeout=1).status_code == 200:
                return server
        except httpx.HTTPError:
            time.sleep(0.25)
    server.terminate()
    raise RuntimeError("backend did not start")


def tile_order(page: Page) -> list[str]:
    return page.eval_on_selector_all("#tiles .tile", "tiles => tiles.map(t => t.dataset.id)")


def pick(page: Page, tab: str, option: str) -> None:
    page.click(f'#tabs [data-tab="{tab}"]')
    page.click(f'#tiles [data-id="{option}"]')


def build_twin(page: Page, face: str) -> None:
    pick(page, "face", face)
    for tab, option in TWIN:
        pick(page, tab, option)
    page.click('#tabs [data-tab="hair"]')
    page.click('#swatches [data-id="blue"]')
    page.wait_for_timeout(1800)


def lead(page: Page) -> str:
    page.wait_for_timeout(1200)
    return page.inner_text("#botSay .bot-text")


def run(page: Page, base: str, out: Path) -> None:
    shot = lambda name: page.screenshot(path=str(out / f"{name}.png"))
    page.goto(base)
    page.wait_for_function("document.querySelector('#greet').textContent.length > 0")
    page.wait_for_timeout(700)
    expect(page.get_attribute("body", "data-mode") == "face", "idle screen is the robot face")
    shot("01-face")
    page.wait_for_timeout(6200)
    shot("02-face-other-mood")

    page.click('[data-go="checkin"]')
    page.wait_for_timeout(450)
    shot("03-zoom-out-midway")
    expect("room" in lead(page).lower(), "mascot asks for the room and code")
    shot("04-checkin")
    page.click("#room")
    page.keyboard.type("214")
    page.wait_for_timeout(900)
    shot("05-field-tip")
    page.fill("#code", "p4r8m1")
    page.click("#primary")
    page.wait_for_selector("#guests .guest")
    page.wait_for_timeout(900)
    shot("06-guests")
    page.click("#guests .guest >> text=Priya")
    page.wait_for_selector("#skipCam")
    page.wait_for_timeout(900)
    shot("07-face-question")
    page.click("#skipCam")
    page.wait_for_selector("#avbox .av.on")
    page.wait_for_timeout(1500)
    shot("08-builder")
    natural = tile_order(page)
    face = page.get_attribute('#tiles .tile[aria-pressed="true"]', "data-id")

    build_twin(page, face)
    expect(page.locator("#stars svg.on").count() == 3, "three changed items light three stars")
    shot("09-builder-edited")
    page.click('#tabs [data-tab="beard"]')
    page.wait_for_timeout(1500)
    shot("10-beard-tab")

    page.fill("#typed", "give me a red beret and no glasses")
    page.press("#typed", "Enter")
    page.wait_for_timeout(400)
    thinking = page.inner_text("#botSay .bot-text")
    page.wait_for_function("was => document.querySelector('#botSay .bot-text').textContent !== was", arg=thinking,
                           timeout=40000)
    page.wait_for_timeout(1500)
    page.click('#tabs [data-tab="hat"]')
    said = page.inner_text("#botSay .bot-text")
    beret = page.get_attribute('#tiles [data-id="red_beret"]', "aria-pressed") == "true"
    print(f"note voice reply: {said!r}; beret applied: {beret}")
    shot("11-after-voice")
    pick(page, "hat", "crown")
    pick(page, "glasses", "heart_shades")
    page.wait_for_timeout(1500)

    page.click("#primary")
    page.wait_for_selector(".builder[data-outcome='saved']")
    page.wait_for_timeout(500)
    shot("12-saved-confetti")
    page.wait_for_timeout(1500)
    shot("13-saved")
    page.click("#primary")
    page.wait_for_timeout(1300)
    expect(page.get_attribute("body", "data-mode") == "face", "Done returns to the robot face")

    page.click('[data-go="lockout"]')
    expect("name" in lead(page).lower(), "mascot asks for first name and birth year")
    page.fill("#firstName", "Priya")
    page.fill("#birthYear", "2000")
    shot("14-lockout")
    page.click("#primary")
    page.wait_for_selector("#avbox .av.on")
    page.wait_for_timeout(1500)
    first = tile_order(page)
    expect(sorted(first) == sorted(natural) and first != natural, "lockout tiles are shuffled, same options")
    shot("15-lockout-builder")
    page.click("#primary")
    page.wait_for_selector("#tries svg.lost")
    second = tile_order(page)
    expect(second != first and sorted(second) == sorted(first), "order changes after a failed attempt (T13)")
    page.wait_for_timeout(700)
    shot("16-retry")
    build_twin(page, face)
    page.click("#primary")
    page.wait_for_selector(".builder[data-outcome='granted']")
    expect(page.inner_text("#roomNo") == "214", "right twin shows room 214")
    page.wait_for_timeout(2200)
    shot("17-granted")
    page.click("#primary")
    page.wait_for_timeout(1300)

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    shot("18-phone-face")
    page.click('[data-go="lockout"]')
    page.fill("#firstName", "Nobody")
    page.fill("#birthYear", "1990")
    page.click("#primary")
    page.wait_for_selector("#avbox .av.on")
    page.wait_for_timeout(1500)
    shot("19-phone-builder")
    for _ in range(3):
        page.click("#primary")
        page.wait_for_timeout(1300)
    expect(page.locator(".staff:not([hidden])").count() == 1, "unknown key reaches the staff screen after 3 tries")
    shot("20-phone-staff")


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hoteltwin-ui-"))
    out.mkdir(parents=True, exist_ok=True)
    port = free_port()
    with tempfile.TemporaryDirectory() as tmp:
        server = start_backend(port, Path(tmp) / "smoke.db")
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
                    page.screenshot(path=str(out / "99-last.png"))
                    expect(not errors, f"no browser errors {errors[:3] if errors else ''}")
                    browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)
    print(f"\nscreenshots: {out}\n{'all good' if not problems else f'{len(problems)} problem(s)'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
