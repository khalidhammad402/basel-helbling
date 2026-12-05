"""Drive the real page in a browser against a real backend and save screenshots.

Starts the backend on a spare port with a throwaway database, speaks to the robot through
a stand-in for the browser's speech recogniser, runs check-in with a scarf and a scene, the
memorise view, a wrong and a right puzzle lockout, and a typed and a spoken request (live
Apertus, if .env is set), then prints what it saw. The ElevenLabs key is blanked for the
run, so no credits are used. Needs network (Bitmoji) and: pip install playwright (uses the
installed Edge or Chrome, no browser download).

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
TWIN = {"hair": "crown", "beard": None, "glasses": "heart_shades", "scarf": "red_scarf", "background": "alps"}
FAKE_EAR = """
class FakeRecognition {
  start() { window.__ear = this; }
  stop() { if (window.__ear === this) window.__ear = null; setTimeout(() => this.onend?.(), 0); }
  abort() { this.stop(); }
}
window.SpeechRecognition = FakeRecognition;
window.webkitSpeechRecognition = FakeRecognition;
window.__drop = (error) => {
  const ear = window.__ear;
  window.__ear = null;
  if (error) ear.onerror?.({ error });
  ear.onend?.();
};
window.__say = (text) => {
  if (!window.__ear) return false;
  const result = [{ transcript: text }];
  result.isFinal = true;
  window.__ear.onresult({ resultIndex: 0, results: [result] });
  return true;
};
"""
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
    env = {**os.environ, "HOTELTWIN_DB": str(db), "ELEVENLABS_API_KEY": ""}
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


def natural_order(options: dict, tab: str) -> list[str]:
    layers = [name for name, layer in options["layers"].items() if layer.get("field", name) == tab]
    return [""] + [o["id"] for name in layers for o in options["layers"][name]["options"]]


def pick(page: Page, tab: str, option: str) -> None:
    page.click(f'#tabs [data-tab="{tab}"]')
    page.click(f'#tiles [data-id="{option}"]')


def place(page: Page, tab: str) -> None:
    wanted = TWIN[tab]
    if isinstance(wanted, tuple):
        pick(page, tab, wanted[0])
        page.click(f'#swatches [data-id="{wanted[1]}"]')
    else:
        pick(page, tab, wanted or "")


def build_twin(page: Page, face: str) -> None:
    pick(page, "face", face)
    for tab in TWIN:
        place(page, tab)
    page.wait_for_timeout(1800)


def lead(page: Page) -> str:
    page.wait_for_timeout(1200)
    return page.inner_text("#botSay .bot-text")


def speak(page: Page, words: str) -> None:
    page.click("#mic")
    page.wait_for_function("window.__ear")
    page.evaluate("words => window.__say(words)", words)
    page.click("#mic")


def reply_after(page: Page, send) -> str:
    before = page.inner_text("#botSay .bot-text")
    send()
    page.wait_for_function("was => !['', was, 'Let me think…'].includes(document.querySelector('#botSay .bot-text').textContent)",
                           arg=before, timeout=40000)
    page.wait_for_timeout(1500)
    return page.inner_text("#botSay .bot-text")


def press_to_talk(page: Page, shot) -> None:
    quiet = page.get_attribute("#mic", "aria-pressed") == "false" and not page.evaluate("window.__say('I forgot my card')")
    expect(quiet, "the microphone is off until its button is pressed")
    page.click("#mic")
    page.wait_for_function("window.__ear")
    expect(page.get_attribute("#mic", "aria-pressed") == "true" and "listening" in page.inner_text("#greet").lower(),
           "the microphone button starts listening")
    shot("02-listening")
    page.evaluate("window.__say('I forgot')")
    page.wait_for_timeout(2000)
    still = page.get_attribute("#mic", "aria-pressed") == "true"
    page.evaluate("window.__say('I forgot my card')")
    spoken = time.perf_counter()
    page.wait_for_timeout(2000)
    still = still and page.get_attribute("body", "data-screen") == "start"
    page.wait_for_selector('body[data-screen="lockout"]')
    waited = time.perf_counter() - spoken
    expect(still and 2.5 <= waited <= 4.5, f"a pause of two seconds does not end the listening; it ends after {waited:.1f} s of silence")
    expect(page.get_attribute("#mic", "aria-pressed") == "false" and not page.evaluate("window.__say('create my twin')"),
           "after the request the microphone is off again")
    page.click("#cancel")
    page.wait_for_selector('body[data-mode="face"]')
    page.click("#mic")
    page.wait_for_function("window.__ear")
    page.click("#mic")
    page.wait_for_selector('#mic[aria-pressed="false"]')
    expect(not page.evaluate("window.__say('create my twin')"), "a second press stops the listening")
    page.click("#mic")
    page.wait_for_function("window.__ear")
    page.evaluate("window.__drop('no-speech')")
    page.wait_for_function("window.__ear")
    page.evaluate("window.__say('')")
    page.wait_for_timeout(3600)
    expect(page.get_attribute("#mic", "aria-pressed") == "true",
           "the microphone stays on when the browser ends the listening early or hears only noise")
    page.evaluate("window.__drop('not-allowed')")
    page.wait_for_selector('#mic[aria-pressed="false"]')
    expect("blocked" in page.inner_text("#greet").lower() and not page.evaluate("Boolean(window.__ear)"),
           "a blocked microphone is named on the screen")
    page.click('[data-go="checkin"]')
    page.wait_for_selector('body[data-screen="checkin"]')


def run(page: Page, base: str, out: Path) -> None:
    shot = lambda name: page.screenshot(path=str(out / f"{name}.png"))
    options = httpx.get(f"{base}api/options", timeout=5).json()
    page.goto(base)
    page.wait_for_function("document.querySelector('#greet').textContent.length > 0")
    page.wait_for_timeout(700)
    expect(page.get_attribute("body", "data-mode") == "face", "idle screen is the robot face")
    shot("01-face")

    press_to_talk(page, shot)
    page.wait_for_timeout(450)
    shot("03-zoom-out-midway")
    expect("first 4 letters" in lead(page).lower(), "mascot explains how the code is built")
    expect("RANJ1998" in page.inner_text(".help"), "code field shows the pattern with an example")
    shot("04-checkin")
    page.click("#room")
    page.keyboard.type("214")
    page.wait_for_timeout(900)
    shot("05-field-tip")
    page.fill("#code", "priy2000")
    page.click("#primary")
    page.wait_for_selector("#skipCam")
    expect(page.locator("#guests .guest").count() == 0, "the code names the guest, so nobody has to be picked")
    page.wait_for_timeout(900)
    shot("07-face-question")
    page.click("#skipCam")
    page.wait_for_selector("#avbox .av.on")
    page.wait_for_timeout(1500)
    shot("08-builder")
    face = page.get_attribute('#tiles .tile[aria-pressed="true"]', "data-id")
    pick(page, "hair", "crown")
    pick(page, "glasses", "heart_shades")
    two = page.locator("#stars svg.on").count() == 2 and page.is_disabled("#primary")
    page.fill("#typed", "save it")
    page.press("#typed", "Enter")
    page.wait_for_timeout(6000)
    expect(two and page.get_attribute("body", "data-screen") == "checkin_builder" and page.locator("#memo:not([hidden])").count() == 0,
           "with two items the save button is off and asking to save does not save")

    build_twin(page, face)
    expect(page.locator("#stars svg.on").count() == 3 and page.is_enabled("#primary"), "three items light three stars and switch the save button on")
    page.click('#tabs [data-tab="hair"]')
    expect(page.locator("#swatches .swatch:enabled").count() == 0 and page.locator("#tiles .tile").count() == 13,
           "hair and hats share one tab, and a hat has no hair colour")
    expect(page.locator("#avbox .scene.on").count() == 1 and page.locator("#avbox .scarf.on").count() == 1,
           "the scarf and the scene are drawn with the twin")
    shot("09-builder-edited")
    page.click('#tabs [data-tab="beard"]')
    page.wait_for_timeout(1500)
    shot("10-beard-tab")

    def typed():
        page.fill("#typed", "give me a red beret and no glasses")
        page.press("#typed", "Enter")

    said = reply_after(page, typed)
    page.click('#tabs [data-tab="hair"]')
    beret = page.get_attribute('#tiles [data-id="red_beret"]', "aria-pressed") == "true"
    print(f"note typed request: reply {said!r}; beret applied: {beret}")
    shot("11-after-typed-request")
    said = reply_after(page, lambda: speak(page, "I would like the beach in the background"))
    page.click('#tabs [data-tab="background"]')
    beach = page.get_attribute('#tiles [data-id="beach"]', "aria-pressed") == "true"
    print(f"note spoken request: reply {said!r}; beach applied: {beach}")
    shot("12-after-spoken-request")
    for tab in ("hair", "glasses", "background"):
        place(page, tab)
    page.wait_for_timeout(1500)
    saved_picture = page.get_attribute("#avbox .av.on", "src")

    page.click("#primary")
    page.wait_for_selector("#memo:not([hidden])")
    page.wait_for_timeout(900)
    words = page.inner_text("#memoList")
    expect(all(name in words for name in ("Swiss Alps", "Golden crown", "Red heart shades", "Red scarf")),
           "memorise view lists the twin in words")
    expect(page.locator("#memo .av.on").count() == 1 and page.locator("#memo .scene.on").count() == 1,
           "memorise view shows the twin with its scene")
    shot("13-memorise")
    page.click("#memoClose")
    page.wait_for_selector(".builder[data-outcome='saved']")
    page.wait_for_timeout(500)
    shot("14-saved-confetti")
    page.wait_for_timeout(1500)
    page.click("#primary")
    page.wait_for_timeout(1300)
    expect(page.get_attribute("body", "data-mode") == "face", "Done returns to the robot face")

    page.click('[data-go="lockout"]')
    expect("name" in lead(page).lower(), "mascot asks for first name and birth year")
    page.fill("#firstName", "Priya")
    page.fill("#birthYear", "2000")
    shot("15-lockout")
    page.evaluate("""(saved) => {
      window.__looks = [];
      const look = () => {
        if (document.body.dataset.screen !== 'lockout_builder') return;
        const shown = [...document.querySelectorAll('#avbox .av.on')].map((img) => img.getAttribute('src'));
        window.__looks.push(shown.includes(saved) ? 'saved twin' : shown.length ? 'puzzle' : 'empty');
      };
      new MutationObserver(look).observe(document.body, { attributes: true, subtree: true, attributeFilter: ['data-screen', 'class', 'src'] });
    }""", saved_picture)
    page.click("#primary")
    page.wait_for_selector("#avbox .av.on")
    seen = page.evaluate("window.__looks")
    expect(seen[:1] == ["empty"] and "saved twin" not in seen and seen[-1] == "puzzle",
           "the puzzle opens with an empty frame and the saved twin is never shown")
    page.wait_for_selector("#avbox .av.on")
    page.wait_for_timeout(1500)
    missing = page.eval_on_selector_all("#tabs [role=tab]", "tabs => tabs.map(t => t.dataset.tab)")
    expect(len(missing) == 2 and "hair" in missing, f"puzzle offers only the two missing pieces {missing}")
    expect("two pieces are missing" in lead(page), "mascot names the missing pieces")
    first = tile_order(page)
    natural = natural_order(options, missing[0])
    expect(sorted(first) == sorted(natural) and first != natural, "lockout tiles are shuffled, same options")
    shot("16-puzzle")
    page.click("#primary")
    page.wait_for_selector("#tries svg.lost")
    second = tile_order(page)
    expect(second != first and sorted(second) == sorted(first), "order changes after a failed attempt (T13)")
    page.wait_for_timeout(700)
    shot("17-retry")
    for tab in missing:
        place(page, tab)
    page.wait_for_timeout(1500)
    shot("18-puzzle-filled")
    page.click("#primary")
    page.wait_for_selector(".builder[data-outcome='granted']")
    expect(page.inner_text("#roomNo") == "214", "right pieces show room 214")
    expect("granted access" in lead(page), "the robot says that access is granted")
    page.wait_for_timeout(2200)
    shot("19-granted")
    page.click("#primary")
    page.wait_for_timeout(1300)

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    shot("20-phone-face")
    page.click('[data-go="lockout"]')
    page.fill("#firstName", "Nobody")
    page.fill("#birthYear", "1990")
    page.click("#primary")
    page.wait_for_selector("#avbox .av.on")
    page.wait_for_timeout(1500)
    expect(page.locator("#tabs [role=tab]").count() == 2, "an unknown key gets a puzzle too")
    shot("21-phone-puzzle")
    for _ in range(3):
        page.click("#primary")
        page.wait_for_timeout(1300)
    expect(page.locator(".staff:not([hidden])").count() == 1, "unknown key reaches the staff screen after 3 tries")
    shot("22-phone-staff")


def desk_row(page: Page, name: str) -> str:
    rows = page.locator("#rows tr", has_text=name)
    return rows.first.inner_text() if rows.count() else ""


def front_desk(page: Page, base: str, out: Path, errors: list[str]) -> None:
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(f"{base}admin/")
    page.wait_for_selector("#rows tr")
    expect(page.locator("#rows tr").count() == 5, "front desk lists the five seeded people")
    expect("Registered" in desk_row(page, "Priya") and "Expected" in desk_row(page, "Ranjith"),
           "front desk shows who is registered and who is expected")
    expect("crown" not in page.content().lower(), "front desk never shows a twin")
    page.fill('[name="room"]', "118")
    page.fill('[name="first_name"]', "Noémie")
    page.fill('[name="last_name"]', "Favre")
    page.fill('[name="birth_date"]', "1994-07-21")
    page.click("#submit")
    page.wait_for_selector("#rows tr >> text=Noémie")
    added = desk_row(page, "Noémie")
    expect("NOEM1994" in added and "Expected" in added and "118" in added, "added person is expected, with the code NOEM1994")
    page.screenshot(path=str(out / "23-front-desk.png"))
    page.locator("#rows tr", has_text="Noémie").locator('[data-act="edit"]').click()
    page.fill('[name="birth_date"]', "1995-07-21")
    page.fill('[name="room"]', "x")
    page.click("#submit")
    page.wait_for_selector("#error:not([hidden])")
    refused = [e for e in errors if "422" in e]
    expect("room" in page.inner_text("#error") and len(refused) == 1, "a wrong field is refused with a reason")
    errors.remove(refused[0])
    page.fill('[name="room"]', "119")
    page.click("#submit")
    page.wait_for_selector("#rows tr >> text=NOEM1995")
    expect("119" in desk_row(page, "Noémie"), "edit changes room and birth year, and the code follows")
    page.locator("#rows tr", has_text="Priya").locator('[data-act="reset"]').click()
    page.click('#ask [value="no"]')
    page.wait_for_timeout(600)
    expect("Registered" in desk_row(page, "Priya"), "Cancel in the question box changes nothing")
    page.locator("#rows tr", has_text="Priya").locator('[data-act="reset"]').click()
    page.click('#ask [value="yes"]')
    page.wait_for_function("[...document.querySelectorAll('#rows tr')].some(r => r.textContent.includes('Priya') && r.textContent.includes('Expected'))")
    expect(True, "Reset twin makes a registered person expected again")
    page.locator("#rows tr", has_text="Noémie").locator('[data-act="remove"]').click()
    page.click('#ask [value="yes"]')
    page.wait_for_function("![...document.querySelectorAll('#rows tr')].some(r => r.textContent.includes('Noémie'))")
    expect(page.locator("#rows tr").count() == 5, "Remove takes the person off the list")
    with page.expect_response(lambda reply: reply.url.endswith("/api/admin/reset")) as reset:
        page.click("#resetAll")
        page.click('#ask [value="yes"]')
    page.wait_for_timeout(600)
    expect(reset.value.ok and page.locator("#rows tr").count() == 5, "Reset demo data reaches the hotel system and the list is back")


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
                page.add_init_script(FAKE_EAR)
                errors: list[str] = []
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append(str(e)))
                try:
                    run(page, f"http://127.0.0.1:{port}/", out)
                    front_desk(page, f"http://127.0.0.1:{port}/", out, errors)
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
