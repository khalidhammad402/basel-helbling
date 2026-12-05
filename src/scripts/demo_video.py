"""Record the presentation walkthrough of the kiosk, with the robot's voice and a guest voiceover.

Run from the repo root:  .venv/Scripts/python src/scripts/demo_video.py [folder] [--mute] [--takes N]

Starts the backend on a spare port with a throwaway database, drives the page in Edge and
captures every frame the browser draws. Each take gets its own folder: `frames/` (the
picture), `timeline.json` (when each frame was drawn and when every sound starts), `clips/`
(the robot's lines as the page played them) and `stills/`. The guest's lines are read by
the voice in ELEVENLABS_VOICE_USER and kept in `guest-voice/`. The first take warms up the
robot's lines, so use the last one. `demo_video_join.py` turns a take into one MP4. `--mute` records without ElevenLabs, for rehearsing the script at no cost.
Needs a dev-only install: pip install playwright (the script drives the installed Edge).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

from ui_smoke import SRC, free_port

SIZE = {"width": 1280, "height": 720}
TWIN = {"hair": ("mohawk", "blue"), "glasses": "heart_shades", "scarf": "red_scarf", "background": "alps"}
THINKING = ("", "Let me think…", "Einen Moment…")
HUD = (Path(__file__).parent / "demo_video_hud.js").read_text(encoding="utf-8")


def start_backend(port: int, db: Path, mute: bool) -> subprocess.Popen:
    """The kiosk's own server on a spare port, with a database nobody else uses."""
    env = {**os.environ, "HOTELTWIN_DB": str(db)}
    if mute:
        env["ELEVENLABS_API_KEY"] = ""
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


class Guest:
    """The guest's voice: one clip per line, kept on disk so a line is paid for once."""

    def __init__(self, folder: Path, mute: bool):
        sys.path.insert(0, str(SRC))
        from backend import config, tts

        env = {**config.read_env_file(SRC.parent / ".env"), **os.environ}
        voice = env.get("ELEVENLABS_VOICE_USER", "")
        self.folder, self.speak = folder, tts.synthesise
        self.settings = None if mute or not voice else replace(
            config.Settings.load(), elevenlabs_voices={"en": voice, "de": voice})
        folder.mkdir(parents=True, exist_ok=True)

    def clip(self, words: str, language: str) -> tuple[Path | None, float]:
        if self.settings is None:
            return None, len(words) * 0.065
        path = self.folder / (hashlib.sha1(f"{language}|{words}".encode()).hexdigest()[:16] + ".mp3")
        if not path.exists():
            path.write_bytes(self.speak(words, language, self.settings))
        return path, path.stat().st_size * 8 / 64000


class Stage:
    """One take: the page, the cursor, and a log of every sound with its wall-clock time."""

    def __init__(self, page: Page, out: Path, guest: Guest):
        self.page, self.out, self.guest = page, out, guest
        self.events: list[dict] = []
        self.clips: dict[str, str] = {}
        self.notes: list[str] = []
        self.at = (SIZE["width"] / 2, SIZE["height"] / 2)
        self.shots = 0
        (out / "clips").mkdir(parents=True, exist_ok=True)
        (out / "stills").mkdir(exist_ok=True)

    def note(self, kind: str, what: str, wall: float, extra: float) -> None:
        self.events.append({"kind": kind, "what": what, "wall": wall, "extra": extra})

    def keep(self, url: str, data: str) -> None:
        name = f"robot-{len(self.clips):03d}.mp3"
        (self.out / "clips" / name).write_bytes(base64.b64decode(data))
        self.clips[url] = name

    def pause(self, ms: int) -> None:
        self.page.wait_for_timeout(ms)

    def still(self, name: str) -> None:
        self.shots += 1
        self.page.screenshot(path=str(self.out / "stills" / f"{self.shots:02d}-{name}.png"))

    def talking(self) -> bool:
        last = next((e["kind"] for e in reversed(self.events) if e["kind"] in ("playing", "pause", "ended")), "ended")
        return last == "playing"

    def settle(self, lead: int = 1100, tail: int = 450) -> None:
        """Let the robot finish her line before the next thing happens."""
        self.pause(lead)
        for _ in range(250):
            if not self.talking():
                break
            self.pause(100)
        self.pause(tail)

    def glide(self, x: float, y: float) -> None:
        x0, y0 = self.at
        for step in range(1, 25):
            ease = 1 - (1 - step / 24) ** 3
            self.page.mouse.move(x0 + (x - x0) * ease, y0 + (y - y0) * ease)
            self.pause(8)
        self.at = (x, y)

    def tap(self, selector: str, after: int = 350) -> None:
        target = self.page.locator(selector).first
        target.scroll_into_view_if_needed()
        box = target.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self.glide(x, y)
        self.pause(160)
        self.page.mouse.click(x, y)
        self.pause(after)

    def caption(self, words: str) -> None:
        self.page.evaluate("words => window.__hud.caption(words)", words)

    def card(self, title: str | None, lines: tuple[str, ...] = (), hold: int = 0) -> None:
        self.page.evaluate("([title, lines]) => window.__hud.card(title, lines)", [title, list(lines)])
        self.pause(hold)

    def line(self) -> str:
        return self.page.evaluate(
            "document.body.dataset.mode === 'face' ? document.querySelector('#greet').textContent"
            " : (document.querySelector('#botSay .bot-text')?.textContent ?? '')")

    def write(self, selector: str, words: str, seconds: float = 0) -> None:
        self.tap(selector, after=200)
        delay = min(120, max(45, seconds * 1000 / max(1, len(words))))
        started = time.perf_counter()
        self.page.keyboard.type(words, delay=delay)
        self.pause(max(0, int((seconds - (time.perf_counter() - started)) * 1000)))

    def ask(self, typed: str, spoken: str | None = None, language: str = "en") -> None:
        """The guest types a request while the voiceover reads it, then sends it."""
        path, seconds = self.guest.clip(spoken or typed, language)
        before = self.line()
        self.tap("#typed", after=250)
        self.events.append({"kind": "guest", "what": str(path or ""), "wall": time.time() * 1000, "extra": seconds})
        delay = min(120, max(45, seconds * 1000 / len(typed)))
        started = time.perf_counter()
        self.page.keyboard.type(typed, delay=delay)
        self.pause(max(0, int((seconds - (time.perf_counter() - started)) * 1000)) + 350)
        self.page.keyboard.press("Enter")
        try:
            self.page.wait_for_function(
                """([was, waiting]) => {
                  const face = document.body.dataset.mode === 'face';
                  const now = face ? document.querySelector('#greet').textContent
                    : (document.querySelector('#botSay .bot-text')?.textContent ?? '');
                  return now !== was && !waiting.includes(now);
                }""", arg=[before, list(THINKING)], timeout=40000)
        except Exception:
            self.notes.append(f"no answer to: {typed}")

    def reached(self, selector: str, what: str, timeout: int = 9000) -> bool:
        try:
            self.page.wait_for_selector(selector, timeout=timeout)
            return True
        except Exception:
            self.notes.append(f"fallback used: {what}")
            return False

    def pick(self, tab: str, option: str, colour: str | None = None) -> None:
        self.tap(f'#tabs [data-tab="{tab}"]')
        self.tap(f'#tiles [data-id="{option}"]', after=500)
        if colour:
            self.tap(f'#swatches [data-id="{colour}"]', after=500)

    def wears(self, tab: str) -> bool:
        wanted = TWIN[tab]
        style, colour = wanted if isinstance(wanted, tuple) else (wanted, None)
        self.page.click(f'#tabs [data-tab="{tab}"]')
        self.pause(300)
        tile = self.page.get_attribute(f'#tiles [data-id="{style}"]', "aria-pressed") == "true"
        return tile and (colour is None or self.page.get_attribute(f'#swatches [data-id="{colour}"]', "aria-pressed") == "true")

    def wear(self, tab: str, what: str) -> None:
        if not self.wears(tab):
            self.notes.append(f"fallback used: {what}")
            wanted = TWIN[tab]
            self.pick(tab, *(wanted if isinstance(wanted, tuple) else (wanted,)))


def check_in(st: Stage) -> None:
    page = st.page
    st.caption("Hemi, the concierge robot in the lobby")
    st.pause(2200)
    st.still("face")
    st.ask("Hello! I would like to check in.")
    if not st.reached('body[data-screen="checkin"]', "check-in opened by hand"):
        st.tap('[data-go="checkin"]')
    st.settle()
    st.caption("Apertus turns plain language into actions on the screen")
    st.ask("Room 214, my code is RANJ1998", "Room two one four. My code is R, A, N, J, nineteen ninety-eight.")
    if not st.reached("#skipCam", "room and code typed into the fields", 12000):
        page.fill("#room", "214")
        page.fill("#code", "RANJ1998")
        st.tap("#primary")
        page.wait_for_selector("#skipCam")
    st.settle()
    st.still("face-question")
    st.tap("#skipCam")
    page.wait_for_selector("#avbox .av.on")
    st.caption("Check-in: design a twin that only you will remember")
    st.settle()
    st.pick("hair", *TWIN["hair"])
    st.settle()
    st.caption("Saving stays off until the twin has three memorable items")
    st.glide(1150, 660)
    st.pause(1800)
    st.still("one-item")
    st.caption("One sentence, two changes: Apertus picks the matching options")
    st.ask("Give me red heart glasses and a red scarf, please.")
    st.settle()
    st.wear("glasses", "glasses picked by hand")
    st.wear("scarf", "scarf picked by hand")
    st.still("three-items")
    st.caption("German, French, Italian or English")
    st.tap('#langs [data-lang="de"]', after=1500)
    st.ask("Im Hintergrund hätte ich gern die Schweizer Alpen.", language="de")
    st.settle()
    st.wear("background", "scene picked by hand")
    st.still("german")
    st.tap('#langs [data-lang="en"]', after=1200)
    st.caption("")
    st.tap("#primary")
    page.wait_for_selector("#memo:not([hidden])")
    st.pause(2500)
    st.still("memorise")
    page.wait_for_selector(".builder[data-outcome='saved']", timeout=15000)
    st.caption("The twin is kept for this stay only")
    st.settle()
    st.still("saved")
    st.tap("#primary", after=1500)


def locked_out(st: Stage) -> None:
    page = st.page
    st.card("Later that evening", ("The room card is gone. So is the phone.",), hold=3200)
    st.card(None, hold=900)
    st.caption("Layer 1: first name and birth year")
    st.ask("I forgot my key card.")
    if not st.reached('body[data-screen="lockout"]', "lockout opened by hand"):
        st.tap('[data-go="lockout"]')
    st.settle()
    st.ask("I am Ranjith, born in 1998.")
    if not st.reached('body[data-screen="lockout_builder"]', "name and year typed into the fields", 12000):
        page.fill("#firstName", "Ranjith")
        page.fill("#birthYear", "1998")
        st.tap("#primary")
        page.wait_for_selector('body[data-screen="lockout_builder"]')
    page.wait_for_selector("#avbox .av.on")
    st.caption("Layer 2: put back the two missing pieces of the twin")
    st.settle()
    st.still("puzzle")
    missing = page.eval_on_selector_all("#tabs [role=tab]", "tabs => tabs.map(t => t.dataset.tab)")
    other = next(tab for tab in missing if tab != "hair")
    st.pick("hair", "afro")
    st.pick(other, TWIN[other])
    st.tap("#primary")
    page.wait_for_selector("#tries svg.lost")
    st.caption("Wrong guess: one key is lost and the tiles are shuffled")
    st.settle()
    st.still("wrong")
    st.ask("Give me a blue mohawk.")
    st.settle()
    st.wear("hair", "hair picked by hand")
    st.tap("#primary")
    page.wait_for_selector(".builder[data-outcome='granted']")
    st.caption("Code decides on access. The language model never does")
    st.settle()
    st.pause(1800)
    st.still("granted")
    st.tap("#primary", after=1500)


def stranger(st: Stage) -> None:
    page = st.page
    st.card("And a stranger?", ("Someone who knows the name and the birth year, but not the twin.",), hold=3400)
    st.card(None, hold=900)
    st.caption("")
    st.tap('[data-go="lockout"]')
    st.settle()
    st.write("#firstName", "Ranjith")
    st.write("#birthYear", "1998")
    st.tap("#primary")
    page.wait_for_selector("#avbox .av.on")
    st.settle()
    for guess, tries in (("afro", 1), ("cowboy_hat", 2), ("long", 3)):
        st.tap('#tabs [data-tab="hair"]')
        st.tap(f'#tiles [data-id="{guess}"]', after=500)
        st.tap("#primary")
        if tries == 1:
            st.caption("Three tries, then the key is locked")
        if tries < 3:
            page.wait_for_selector(f"#tries svg.lost >> nth={tries - 1}")
            st.settle(lead=900, tail=200)
    page.wait_for_selector(".staff:not([hidden])")
    st.caption("Staff takes over. Nothing was revealed about what was wrong")
    st.settle()
    st.pause(2000)
    st.still("staff")


def story(st: Stage) -> None:
    st.card("Hotel Twin", ("Locked out of your room, with no card and no phone?",
                           "The concierge robot knows you by the twin you designed."), hold=4200)
    st.card(None, hold=900)
    check_in(st)
    locked_out(st)
    stranger(st)
    st.caption("")
    st.card("Hotel Twin", ("Apertus understands the guest, in four languages.",
                           "Code makes every access decision."), hold=4500)


def take(browser, base: str, out: Path, guest: Guest) -> list[str]:
    context = browser.new_context(viewport=SIZE, locale="en-GB")
    page = context.new_page()
    st = Stage(page, out, guest)
    frames: list[float] = []
    (out / "frames").mkdir(exist_ok=True)
    cast = context.new_cdp_session(page)

    def frame(event: dict) -> None:
        frames.append(event["metadata"]["timestamp"] * 1000)
        (out / "frames" / f"{len(frames):06d}.jpg").write_bytes(base64.b64decode(event["data"]))
        cast.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

    cast.on("Page.screencastFrame", frame)
    context.expose_function("__note", st.note)
    context.expose_function("__clip", st.keep)
    page.add_init_script(HUD)
    page.on("pageerror", lambda problem: st.notes.append(f"page error: {problem}"))
    try:
        page.goto(base)
        page.wait_for_function("window.__hud && document.querySelector('#greet').textContent.length > 0")
        st.pause(800)
        cast.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "everyNthFrame": 1})
        st.pause(400)
        story(st)
        st.pause(300)
        cast.send("Page.stopScreencast")
    finally:
        context.close()
    if any(e["kind"] == "fallback" for e in st.events):
        st.notes.append("the browser voice spoke a line, so that line is missing from the sound")
    (out / "timeline.json").write_text(json.dumps({
        "frames": frames, "clips": st.clips, "events": st.events, "notes": st.notes,
    }, indent=1), encoding="utf-8")
    return st.notes


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    mute = "--mute" in sys.argv
    takes = int(sys.argv[sys.argv.index("--takes") + 1]) if "--takes" in sys.argv else 1
    if "--takes" in sys.argv:
        args.remove(str(takes))
    out = Path(args[0] if args else tempfile.mkdtemp(prefix="hoteltwin-video-"))
    out.mkdir(parents=True, exist_ok=True)
    guest = Guest(out / "guest-voice", mute)
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        server = start_backend(port, Path(tmp) / "video.db", mute)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="msedge", headless=True,
                                            args=["--autoplay-policy=no-user-gesture-required"])
                for number in range(1, takes + 1):
                    httpx.post(f"http://127.0.0.1:{port}/api/admin/reset", timeout=10)
                    folder = out / f"take-{number}"
                    notes = take(browser, f"http://127.0.0.1:{port}/", folder, guest)
                    print(f"take {number}: {folder}")
                    for line in notes:
                        print(f"  note: {line}")
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)
    return 0


if __name__ == "__main__":
    sys.exit(main())
