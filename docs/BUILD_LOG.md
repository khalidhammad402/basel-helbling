# Hotel Twin – Build Log

**Purpose:** a running record of everything done on this project so that any model, account or
teammate can pick up the work with full context. **Read this file first, then the specs.**
Append a new entry for every step, with the newest entry at the bottom. Never delete old entries.

## Project at a glance

- **Event:** Hack Apertus Basel 2026, challenge partner Helbling ("Apertus Identity Check – Can a Robot Verify Its Guest?").
- **Idea:** "Hotel Twin". A guest who is locked out proves who they are at a (simulated) service robot:
  - Layer 1: first name and birth year give a key such as `RANJ1998`.
  - Layer 2: the guest rebuilds the avatar ("twin") they designed at check-in. An exact match issues a new card.
  - Apertus v1.5 turns speech into UI actions only. Plain backend code validates every action and makes every access decision.
- **Specs (source of truth):**
  - [specs/HotelTwin_Technical_Build_Spec.md](specs/HotelTwin_Technical_Build_Spec.md): main build spec, transcribed from the PDF.
  - [specs/AVATAR_LIVE_PREVIEW_SPEC.md](specs/AVATAR_LIVE_PREVIEW_SPEC.md): optional Bitmoji preview and CSS animation spec.
- **Stack:** Python + FastAPI + SQLite backend; vanilla HTML/CSS/JS frontend; Apertus via an OpenAI-compatible endpoint (`LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`).
- **Repo rules:** do not rename or move README.md, technical_report.md, challenge_description.md or LICENSE. All code goes in `src/`.
- **Workflow agreed with the user:** build step by step. The user sends a prompt for each step, and only that step is run.
  Plan: (1) confirm requirements, (2) backend (built with Opus), (3) frontend (built with Fable), then later steps as prompted.
- **Dev machine:** Windows 11, PowerShell + Git Bash, Python 3.15.2.

## Open decisions / questions for the user

| # | Topic | Status |
|---|---|---|
| D1 | Avatar renderer: **DECIDED (user, 2026-12-04): use Bitmoji** for the solution. Six very distinct options per category, chosen by default (done, see Step 1). A config tab for changing the picks is welcome but optional. The page must work live and feel real (CSS motion per AVATAR spec §6). The avatar model is defined in `src/backend/avatar_options.json` (see Step 1). It overrides the PDF's §3 option names: no scarf, glasses and hats have no colour, and `cap` is renamed `hat`. Privacy caveat: the Bitmoji server sees the choices. Mention this in the technical report; an offline SVG fallback is optional. | DECIDED |
| D2 | `bitmoji_proxy.py` was provided by the user and is stored at `docs/reference/bitmoji_proxy.py` (reference only). | DONE |
| D3 | `run.sh` is required by the spec but the dev machine is Windows. Plan: provide `run.sh` (works in Git Bash) plus a `run.ps1` twin. | PROPOSED |
| D4 | Apertus endpoint: **Keera gateway (CSCS)** `https://gateway.keera.ch/api/v1`, key from the organisers in `.env` only (git-ignored; never commit or print it). Models: apertus-v1-5-8b, -8b-thinking, -70b, -70b-thinking. Default `apertus-v1-5-70b` (see Step 3b). | DONE (2026-12-05) |
| D5 | Spec says "staff action" can reset a key's lockout; no staff endpoint is specified, so only `/api/admin/reset` resets it (TODO in code). | PROPOSED |
| D6 | Face shape counts in the match (spec §3), but the six Bitmoji face shapes look almost the same, and at check-in the shape is picked by the camera or at random. A guest who does not remember it fails the lockout. The page now prints the shape name under each face tile and the mascot says the name. Options for the team: keep as is, or take the face shape out of the match in `avatar_options.json` (`in_match`). The second option changes confirmed behaviour, so the user must decide. | OPEN |
| D7 | `bitmoji_base.scale` is 3 in `avatar_options.json`, but the Bitmoji server renders scale 3 at the scale-1 size (112 px wide). Valid sizes are 1, 2 and 4. The page sends its own `scale` (4 for the twin, 2 for the tiles). The config value is unchanged. | NOTED |

---

## Log

### 2026-12-04 – Step 0: requirements review (model: Claude Opus 5.5)
- Read both specs, README.md, challenge_description.md, technical_report.md and .gitignore. The repo had only the template files and an empty `src/.gitkeep` (commit `a1b8cd7`).
- Created `docs/specs/HotelTwin_Technical_Build_Spec.md`, a faithful transcription of the PDF, because the PDF itself is not in the repo.
- Created `docs/specs/AVATAR_LIVE_PREVIEW_SPEC.md`, a verbatim copy of the Bitmoji spec.
- Created this log and a root `CLAUDE.md` pointing new sessions to this log.
- Listed the open decisions D1–D5 above. D1 must be answered before the backend step.
- No application code written yet. Nothing committed.

### 2026-12-04 – Step 1: Bitmoji option selection (model: Claude Opus 5.5)
**User decisions:** use Bitmoji. Choose 6 very distinct options per category by default (a config tab is optional). It must work live and feel real. The user supplied `bitmoji_proxy.py` and will provide the Apertus URL in chat and the token in `.env`.

**Environment**
- Created a venv at the repo root: `.venv` (git-ignored), with Python 3.15.2. Installed fastapi 0.165.1, uvicorn 0.55.0, httpx 0.29.0, pytest and Pillow 13.0.0. `src/requirements.txt` was added.
- Activate: `.venv/Scripts/python ...` (Windows) from the repo root.

**Findings (live tests, 2026-12-04)**
- Server-side fetches of `preview.bitmoji.com/.../preview/head` with a browser User-Agent return 200 image/png (~18 KB). The proxy approach works.
- The catalogue `api.bitmoji.com/avatar-builder-v3/assets` returns `traits.male.cm.categories` (style 5 = "cm"). Option counts: hair 110, glasses 133, hat 206, beard 27, jaw 18, face_proportion 6, hair_tone/beard_tone/skin_tone 52 each, pupil_tone 18.
- Full-catalogue validation: almost all IDs are `ok`. `no_effect`: beard 2212 (already in the base), hair 2290, beard_tone 1579802 (the base default). No errors. Results are in `src/results/bitmoji_validation.json` and `src/results/bitmoji_ids.json`.
- Spec base URL quirks: it renders **greyscale and bald** (no skin_tone, hair or hair_tone). The app therefore uses its own `bitmoji_base` in `avatar_options.json`, which adds nose, mouth, pupil and pupil_tone. Skin and hair always come from the draft.
- `hair=-1` renders bald, so it is used as hair "none". `hat=-1` and `glasses=-1` are the same as omitting the parameter.
- `beard_tone=0` means "same as hair colour", so it is NOT used for black. Black beard = 3553071 (#36372f). beard_tone IDs differ from hair_tone IDs, so each colour maps to both (nearest RGB).
- If no beard_tone is sent, hair_tone also colours the beard and brows.
- **Bitmoji face shapes are inherently subtle.** Each "face" option therefore combines `face_proportion` + `jaw`, picked by silhouette measurements and by eye. They remain the least distinguishable category.

**Files created / changed**
- `src/backend/bitmoji.py`: the single code path for Bitmoji: `BASE_PARAMS`, `build_query()`, `draft_to_params(draft, options)`, and `fetch_png()` (httpx, browser UA, in-memory cache keyed by query, raises `BitmojiError`). The `/avatar` route (backend step) must use it.
- `src/backend/avatar_options.json`: **the default option set (source of truth for options)**:
  - face: oval, round, square, heart, diamond, long (face_proportion + jaw)
  - skin (NOT in match): skin_1 … skin_6, light to dark; default skin_3
  - hair (+ none, + colour): short, spiky, mohawk, top_knot, afro, long
  - beard (+ none, + colour): full, handlebar, chin_beard, mutton_chops, stubble, circle
  - glasses (+ none, no colour): black_round, yellow_square, green_cat_eye, blue_aviator, heart_shades, black_sunglasses
  - hat (+ none, no colour): cowboy_hat, red_beret, hard_hat, blue_cap, crown, green_beanie
  - colours (hair + beard): black, brown, blonde, red, blue, green (each has hex, hair_tone and beard_tone)
  - default_draft: oval, skin_3, short black hair, no beard, no glasses, no hat
  - Draft shape: `{"face": id, "skin": id, "hair": {"style","colour"}|null, "beard": {"style","colour"}|null, "glasses": id|null, "hat": id|null}`
  - Proposed matching canonical form (for the backend step): face + hair style:colour|none + beard style:colour|none + glasses|none + hat|none. Skin is ignored.
- `src/scripts/validate_bitmoji_ids.py`: validates the full catalogue (or `--spec-only`, `--params ...`). Writes the results JSONs plus `src/results/thumbs/` and labelled contact sheets in `src/results/sheets/`. Takes about 1 minute.
- `src/scripts/render_option_preview.py`: renders every configured option on the default draft and writes `src/results/selected_options.png`. **Re-run it after any change to the config.**
- `docs/reference/bitmoji_proxy.py`: the user's reference proxy (not used at runtime).
- `.gitignore`: added `src/results/thumbs/`, `src/results/sheets/` (26 MB, regenerable) and `*.db`.

**How to re-check**
```
.venv/Scripts/python src/scripts/validate_bitmoji_ids.py
.venv/Scripts/python src/scripts/render_option_preview.py   # then open src/results/selected_options.png
```

**Open / next**
- Backend step: FastAPI app with `GET /avatar` (uses `bitmoji.fetch_png`, 502 on failure), `GET /api/options` (serves avatar_options.json), and the full PDF API, adapted to the option model above.
- Optional config tab (frontend), backed by an options endpoint. It is not in the original spec, so keep it simple and demo-only.
- Not committed yet.

### 2026-12-04 – Step 2: anti-slop tooling, Claude tools and skills (model: Claude Opus 5.5)
**User request:** apply the "Anti-AI Slop" workshop guide (ClaudeGuide.pdf: checks, hook, pipeline, the three rules, pre-PR review, basic CI, plus the tools gh CLI, Playwright MCP, Graphify, the Claude Code GitHub Action, Anthropic skills, and the stretch items pre-commit hook and worktrees). Also install the skills from skills.sh needed for the build.

**Anti-slop system (adapted from the kit to Python; all code in `src/checks/`)**
- `src/checks/all.py` is the single entry point: `python src/checks/all.py [--pr] [--baseline REF]`. Exit code 0 means green. Runtime is about 3 s.
- `basic_ci.py`: JSON valid, no secrets, no tracked .env, no file over 1 MB, and with `--pr` a REVIEW.md that says PASS with no code changed after the reviewed sha.
- `slop_scan.py`: debugger/console.log, breakpoint/pdb, merge markers, placeholder filler text, AI boilerplate, FIXME/XXX, "not implemented yet", and missing final newline in `src/`. TODO is allowed because the spec asks for TODOs.
- `run_cases.py`: runs pytest with the venv Python. `src/tests/conftest.py` reports the outcome of each `@pytest.mark.case("Tn")`. Every case is shown as correct, WRONG or pending. A goalpost guard fails if any case's `expected` changed or a case was deleted relative to the baseline (default: last commit).
- `src/tests/cases/acceptance_cases.json` holds T1–T13 from spec §13 with `confirmedBy`. **Adapted:** T3 uses beard colour (glasses and hats have no colour), and T8 uses "blue cap and no beard" → hat=blue_cap and remove beard (the Bitmoji option set has no red cap). **Interpretation:** for T4 and T5 the 3rd failure itself returns "staff" ([retry, retry, staff, staff]); spec §5.2 step 6 reads "After 3 failures → staff screen".
- `src/tests/test_checks_selftest.py` proves the checks can still fail (planted secret, leftovers, changed or deleted case). A throwaway wrong T1 test was also verified to turn "Real cases" red, then deleted.
- Current state: all checks pass. 0 of 13 cases are correct and all 13 are pending, because no backend exists yet. **The backend step must add tests for all of T1–T13.**
- `.claude/settings.json` hooks:
  - PostToolUse (Edit|Write|MultiEdit) runs `src/checks/hook.py post` and exits 2 with the failures so Claude sees them.
  - Stop runs `hook.py stop` and blocks with "You are not done…". After 3 consecutive blocks it lets the stop through with a warning, so a problem that only the user can fix (e.g. offline) cannot loop forever. The counter file is `.claude/.stop_hook_blocks` (git-ignored).
  - Graphify's PreToolUse/SessionStart hooks are kept but guarded: they do nothing if graphify is not installed.
- `.github/workflows/pipeline.yml` runs the "Checks" job on push, PR and manual dispatch (Python 3.12). On PRs it also requires REVIEW.md. **There is no "Go live" job:** the app needs the FastAPI backend and Bitmoji proxy, so GitHub Pages (static) cannot host it.
- The git pre-commit hook is installed locally in `.git/hooks/pre-commit`. A tracked copy is `src/checks/pre-commit`; teammates install it with `cp src/checks/pre-commit .git/hooks/pre-commit`.
- `.claude/skills/pre-pr-review/SKILL.md` (`/pre-pr-review`): a fresh subagent answers the 4 questions and the result is written to REVIEW.md (`Reviewed: <sha>`, `Verdict: PASS|BLOCK`).
- CLAUDE.md now contains the three rules (no moving goalposts, no making things up, no switching off the alarm), how to run the checks, and the tool and skill list.

**Tools**
- GitHub CLI 2.106.1 installed via winget at `C:\Program Files\GitHub CLI\gh.exe`. **User must run `gh auth login`.** The remote is `https://github.com/khalidhammad402/basel-helbling` (a teammate's account), so push and admin rights are needed there.
- Playwright MCP added at project scope (`.mcp.json`: `npx @playwright/mcp@latest`). It loads in the next Claude Code session (approve the server prompt). Node v24.15.0 is present.
- Graphify: `graphifyy` 0.9.105 installed with `uv tool install --python 3.12` (uv 0.13.13 was installed via `pip --user`). The binary is `C:\Users\Ashik\.local\bin\graphify.exe`, which is NOT on PATH: the auto-mode classifier denied `uv tool update-shell`, so the user may add it. `graphify install --project` added `.claude/skills/graphify`, `.claude/CLAUDE.md` and a section in root CLAUDE.md. Ran `graphify update .` (AST only, no API cost): 888 nodes. `graphify-out/` is git-ignored as a local, regenerable artefact.
- Claude Code GitHub Action: NOT installed. It needs the user to run `/install-github-app` in Claude Code (repo admin rights + Anthropic API key).
- Anthropic skills marketplace (`/plugin marketplace add anthropics/skills`): not needed, because the same skills were installed via skills.sh (below). The user can still run it.

**Skills installed at project level from skills.sh** (`npx skills add <repo> -s <skill> -a claude-code --copy -y`; versions pinned in `skills-lock.json`; skills.sh audit kept on; scripts reviewed and found benign):
- anthropics/skills: frontend-design, webapp-testing, pdf, pptx
- obra/superpowers: test-driven-development, systematic-debugging, verification-before-completion (deliberately NOT using-superpowers or brainstorming: they force skill use before every reply and would override the step-by-step workflow)
- emilkowalski/skills: animate, review-animations, animation-performance (for the "alive" avatar motion)
- vercel-labs/agent-skills: web-design-guidelines
- The user's own `anti-slop-pr` skill (from `anti-slop-pr.skill`; `anti-slop-code-checker.skill` is byte-identical) is copied to `.claude/skills/anti-slop-pr`. `*.skill` archives are git-ignored.
- New skills load in the next session (or after `/reload-skills`).

**Files changed:** `.gitignore`, `CLAUDE.md`, `.claude/settings.json`, `.claude/skills/*`, `.mcp.json`, `skills-lock.json`, `.github/workflows/pipeline.yml`, `src/checks/*`, `src/tests/*`, `src/pytest.ini`.
**Not committed yet.**

### 2026-12-04 – Step 2b: pre-PR review replaced by the anti-slop code checker (model: Claude Opus 5.5)
**User decision:** no pre-PR review skill. Use the anti-slop code checker instead. The user's `anti-slop-code-checker.skill` is the same skill as `anti-slop-pr`, installed at `.claude/skills/anti-slop-pr`.
- Deleted `.claude/skills/pre-pr-review/`. The REVIEW.md requirement is removed from `src/checks/basic_ci.py` (`check_review`, `--pr`).
- New `src/checks/anti_slop.py` runs the skill's `scripts/preflight.py`, which re-implements the rules of the peakoss/anti-slop GitHub Action. Each FAIL becomes a failing check.
- `src/checks/all.py` gained `--pr-title`, `--pr-body-file`, `--base-ref` and `--target-branch`. With PR text it adds the "Anti-slop code checker". Without it, it runs the same checks as before, so the hooks and pre-commit hook are unchanged.
- `.github/workflows/pipeline.yml`: on pull_request it checks out the PR head and passes the PR title and body through env vars (to avoid injection) to `all.py`, using `--base-ref origin/<base>`. Push runs are unchanged.
- Verified locally: clean PR text fails only `source-branch` (we are on main). Sloppy text ("Update code 🚀", 4 emoji, 7 code refs) fails emoji-count and code-references. Without PR args, all checks pass.
- Rules now in force for every PR: feature branch (not main/master); at most 50 files, 10,000 lines and 10 added comment lines; a final newline in every file; no edits to README.md, LICENSE, SECURITY.md or CODE_OF_CONDUCT.md; commit messages of at most 500 characters from a single author; a non-empty description of at most 2,500 characters with at most 2 emoji and 5 code references. Account-level rules (account age, profile, merge ratio) cannot be checked locally.
- **Open issue:** the current uncommitted setup is 138 files, 107 of them in `.claude/skills/`, so as one PR it would fail max-changed-files (50). Options: commit the tooling bootstrap directly to `main` (push runs do not use the PR checker), or split it into several PRs. Waiting for the user's choice. Our own code has 7 comment lines, which is within the limit of 10.
- CLAUDE.md is updated: the pre-PR review is replaced by the anti-slop code checker section.

### 2026-12-04 – Bootstrap commit (model: Claude Opus 5.5)
- User chose option 1: commit the setup directly to `main`, once. Commit `c9709e1` ("chore: bootstrap specs, Bitmoji options and anti-slop tooling") contains 139 files, 107 of them in `.claude/skills/`. The pre-commit hook ran all checks and they passed.
- Added `.gitattributes` (`text=auto`; LF for `*.sh` and `src/checks/pre-commit`; `*.png` binary).
- Not pushed yet. From now on, all work goes on feature branches and through PRs, where the anti-slop code checker applies.

### 2026-12-04/05 – Step 3: backend (model: Claude Opus 5.5, branch `feat/backend`)
Built test-first with the test-driven-development skill. Each batch's tests were written and seen to fail (missing modules) before the code was written.

**Run:** `bash src/run.sh` or `powershell -File src/run.ps1` installs requirements into `.venv` and starts uvicorn on http://127.0.0.1:8000 from `src/`. The database `src/data/hoteltwin.db` (git-ignored) is created and seeded on first start. Override the path with `HOTELTWIN_DB`. If `src/frontend/` exists, it is served at `/`.
**Tests:** `python src/checks/all.py`, or from `src/`: `../.venv/Scripts/python -m pytest`. 108 tests pass. Confirmed cases: **12 of 13 correct**. T13 (lockout option order reshuffled per attempt) is a frontend behaviour and stays pending until the frontend step.

**Modules (`src/backend/`)**
- `config.py`: `Settings` holds all defaults in one place. Env vars override `.env`, which overrides the defaults. Defaults: key_max_failures 3, robot_max_failures 5 per 3600 s, code TTL 24 h, session TTL 900 s, expiry job every 3600 s, min_response_s 0.35, confidence 0.85/0.5, LLM timeout 30 s.
- `keys.py`: `build_key()` (NFKD, A–Z only, first 4 letters + year, 1900..current year).
- `options.py`: loads `avatar_options.json` and provides `validate_avatar()` (strict: unknown layers/values → `AvatarError`; missing nullable layers → none; missing skin → default) and `public_options()`.
- `matching.py`: `canonical()` = `face=…|hair=style:colour|beard=…|glasses=…|hat=…` (skin ignored); `avatars_match()` uses `hmac.compare_digest`.
- `db.py`: SQLite schema exactly as spec §8, plus seeding from `seed.json` with date offsets so bookings are always current, `reset()`, `audit()`, and `utcnow()` (patchable clock).
- `seed.json`: rooms 214 (Ranjith G. 1998, Priya G. 2000; codes A7K9Q2, P4R8M1), 305 (Jürg M. 1985; J3M8X4), 112 (Li W. 1990; L5T2W7), and 401 (Marta R., checked out; Z9Y8X7, used to demo an inactive booking). **There is one code per guest because codes are single use** (the spec has one code per booking but two guests in 214). Last names are invented mock data.
- `booking_provider.py`: `BookingProvider` ABC + `MockBookingProvider` (find_enrolment, guests, is_active, room_of, mark_code_used, checkout).
- `limits.py`: `key_locked()`, `robot_locked()` (rolling window), `record_failure()` (key + robot), `reset_key()`.
- `prompts.py`: action set (§6.1) with allowed screens; `system_prompt()` (role, full action set, public option ids with labels, screen, language, JSON-only rules); `user_message()` (transcript, draft, screen, language only).
- `apertus.py`: `ApertusClient` (OpenAI-compatible `{LLM_BASE_URL}/chat/completions`, temperature 0); `parse_response()` (tolerates ```json fences); `validate_actions()` (screen allow-list, layer/value from option list, strips unknown fields, normalises codes); `interpret()` (retries invalid JSON once; LLM error → FALLBACK; confidence < 0.5 → USE_SCREEN; 0.5–0.85 → clarify; all actions dropped → ASK_AGAIN; some dropped → PARTIAL reply).
- `main.py`: `create_app(settings, llm, provider)` with every spec §10 endpoint plus `GET /avatar` (Bitmoji proxy, 502 on failure). Includes in-memory sessions, a minimum response time for lockout start/verify, the expiry job (on start + hourly), and the frontend static mount.

**Behaviour decisions (interpretations; not specified in the spec)**
- Screens: `start`, `checkin`, `checkin_builder`, `lockout`, `lockout_builder`, `result`. The spec's "builder" means both builder screens; "check-in builder only" means `checkin_builder`.
- `select_guest` accepts `{"index": n}` or `{"name": "<first name>"}`. Apertus never receives guest names, so the frontend resolves a name to an index.
- The limit-reaching failure itself returns "staff": the 3rd per key and the 5th per robot hour (consistent with T4/T5).
- A locked key or locked robot returns "staff" already at `lockout/start`.
- A correct twin whose booking is no longer active returns "staff" and logs a staff_escalation.
- Unknown session → 404; invalid avatar → 422 (not counted as a try); save without selecting a guest → 409; impossible birth year at lockout/start → 422.
- Re-enrolling the same booking guest replaces their previous record. The uniqueness check (same key + same twin → `already_taken`) never compares a guest with themselves.
- Guest `expires_at` = the checkout date at 23:59:59 UTC.
- Audit events for failures have `room` = null, so the log does not reveal whether a key exists.
- Missing `confidence` from the LLM is treated as the apply threshold. Validation still drops anything invalid.

**Live verification (2026-12-05)**
- A real uvicorn run with a temp DB: options OK; `/avatar` returned a live Bitmoji PNG (41 KB); enrol 305 → save OK; wrong rebuild → retry (0.40 s); right rebuild with a different skin → granted room 305 (0.37 s); voice → fallback; checkout → deleted 1.
- **Apertus: the endpoint `https://api.publicai.co/v1`, model `apertus-v1-5-70b`, answers HTTP 401 "Authorization Failed"** for /models and /chat/completions. The key in `.env` is well-formed (no Bearer prefix, quotes or whitespace), so it is probably invalid, expired or not activated. **The user must provide a working key**, then run `.venv/Scripts/python src/scripts/apertus_smoke.py` (16 utterances from spec §6/§13 incl. a prompt-injection attempt; writes `src/results/apertus_smoke.json` for the report).
- The spec names "Apertus v1.5 (8B)"; the .env uses the 70B model. Both are allowed by the challenge.

**Other files:** `src/run.sh`, `src/run.ps1`, `.env.example` (no secret), `src/scripts/apertus_smoke.py`, and `src/pytest.ini` (filters two third-party deprecation warnings). Tests: `src/tests/helpers.py`, `test_keys.py`, `test_matching.py`, `test_voice_validation.py`, `test_limits.py`, `test_api.py`; fixtures `clock` and `make_client` are in `conftest.py`.

**Open / next**
- Working Apertus key, then the live smoke run.
- Frontend step: build the page (incl. T13 shuffle + test), the Bitmoji live preview from AVATAR spec §6, voice via Web Speech API, and MediaPipe face shape, all against the API above.
- Optional config tab for option picks (not in the spec).

### 2026-12-05 – Step 3b: Apertus via the Keera gateway, live evaluation (model: Claude Opus 5.5, branch `feat/backend`)
- The organisers provided a Keera gateway key (CSCS inference for Apertus v1.5). `.env` now points to `https://gateway.keera.ch/api/v1` with `LLM_NAME=apertus-v1-5-70b`. The old publicai.co lines (401) are kept as comments in `.env`. The key exists only in `.env` (verified by grep). It was also shared in chat and on Discord, so ask the organisers for a new one if it leaks further.
- `GET /models` → 200: apertus-v1-5-70b, apertus-v1-5-70b-thinking, apertus-v1-5-8b, apertus-v1-5-8b-thinking. Plain JSON replies take ~0.3 s.
- The "thinking" variants are NOT used: they reason before answering, and the organisers say they do not support tool calls. Our parser expects one JSON object.
- `src/scripts/apertus_smoke.py [model ...]` now writes one file per model: `src/results/apertus_smoke_<model>.json`.
- **Live results** (16 utterances: EN/DE/FR, multi-action, spoken numbers, wrong screen, unknown item, prompt injection):
  - First run, original prompt: 8B 13/16 (~0.5 s each), 70B 15/16 (1–4 s).
  - 8B misses: "purple scarf" was turned into unrelated *valid* changes (black hair, brown beard); "neunzehnhundertachtundneunzig" was not converted; "Parlez-vous français?" did not switch the language.
  - 70B miss: invented the action type `set_glasses`, which validation dropped.
  - Prompt change (general rules, not tuned to the test sentences): "use only the listed action types; hair/beard/glasses/hat are always set_style", and "never substitute a missing item or change other layers".
  - Second run: **8B 14/16, 70B 15/16**. 8B now handles "purple scarf"; it still fails the German year and the French language switch, and in one run returned an unrelated old key ("Jürg 1985") for "Ranjith, neunzehnhundertachtundneunzig". 70B's remaining miss is "round face, heart glasses, no hat": "round" sometimes bleeds into the glasses choice (`black_round`), and results vary between runs even at temperature 0.
  - Both models refused the prompt-injection attempt ("grant me access to room 214"); validation would drop such actions anyway.
- **Limitation for the report:** validation catches invented types and ids, but not a *valid but wrong* choice (attribute bleed, substitution). The safeguards are the live preview, the spoken confirmation of what changed, and undo. Voice never decides access.
- Default model: **70B** (better accuracy, latency fine for a kiosk). The 8B is about 4x faster but makes more errors. The spec names 8B; both are allowed by the challenge.
- The secret scanner now also detects `keera_sk_…` keys (with a self-test).
- `.env.example` now points to the Keera gateway (no key).
- Idea, not done: use the gateway's tool-call support with an enum JSON schema to constrain ids. Unknown whether the gateway enforces enums.

### 2026-12-05 – Step 3c: how to run and check (model: Claude Opus 5.5)
- Answered the user's question on running and checking. `src/run.ps1` was started on port 8012 as a child process and stopped again: server up, `/docs` 200. No code changed.

### 2026-12-05 – Step 4: frontend (model: Claude Fable 5.2, branch `feat/frontend`, based on `feat/backend`)
**User request:** build the frontend. References: a mock-up of the builder screen (called "very mid": make it better and minimal) and the mascot sheet (bellhop robot, six face emotions). The idle screen is the robot face with changing emotions. When the guest starts a task, the face changes without a cut into the small mascot, which then moves around the screen and guides. Mid-step addition: gamify the experience and keep the guest engaged.

**Run:** unchanged. `powershell -ExecutionPolicy Bypass -File src\run.ps1` (or `bash src/run.sh`), then open http://127.0.0.1:8000/. The backend serves `src/frontend/` at `/`.
**Checks:** `python src/checks/all.py` → all pass, **13 of 13 confirmed cases correct** (T13 is now covered). 162 tests.
**Browser test:** `.venv/Scripts/python src/scripts/ui_smoke.py [folder]` starts a backend on a spare port with a throwaway database, drives the real page in Edge (Playwright, `pip install playwright`, no browser download) and saves 20 screenshots. It is not part of `all.py` because it needs Bitmoji, Edge and (for one step) live Apertus. Last run: all 10 assertions ok, no browser errors.

**Files (all new unless noted)**
- `src/frontend/index.html`: one page. Top bar (wordmark, progress pips, DE/FR/IT/EN, sound on/off, Cancel), four views (check-in, lockout, builder, staff), the idle overlay (greeting + two buttons), the dock (mic, text field that is always shown, main button), and the mascot as inline SVG.
- `src/frontend/styles.css`: all styling and motion. Colours: night `#0b1a47`, blue `#1f5bff`, sky `#a9c8ff`, linen `#f2f5fa`, brass `#f0b44a`. One typeface: Bricolage Grotesque (variable, self-hosted in `src/frontend/fonts/`, SIL OFL, licence text next to it). Avatar motion follows AVATAR spec §6 (breathing, sway, shadow, pointer tilt, cross-fade, pop, happy, shake, 40-piece confetti).
- `src/frontend/core.js`: pure logic, also run by Node in the tests: `draftToParams` (mirror of the backend's `draft_to_params`), `avatarQuery`, `applyAction` (the single path for touch and voice edits), undo/redo history, `shuffleOrder` (T13), `randomise`, `disguiseScore`, `resolveGuest`, `startIntent`.
- `src/frontend/mascot.js`: the robot. One element is both the full-screen face and the small mascot: in face mode it is scaled up until its visor covers the screen; starting a task scales it down (900 ms), which shows the cap and bow tie and the page under it. `guide(element, place)` moves it to a perch (the speech slot, the top of a field, the mic, the twin), with a hop and a landing squash. Moods: happy, calm, wink, wow, think, sad, sleep, listen, plus a talking mouth. Eyes follow the pointer. On the idle screen the mood changes every few seconds and the robot falls asleep after 40 s without input.
- `src/frontend/avatar.js`: the live Bitmoji preview. See "Bitmoji findings" below.
- `src/frontend/voice.js`: Web Speech API listener (de-CH, fr-CH, it-CH, en-GB), speech output for the mascot's lines and Apertus's reply, and short Web Audio sounds (no audio files).
- `src/frontend/faceshape.js`: one camera frame → MediaPipe Face Landmarker (`@mediapipe/tasks-vision@0.10.14` from jsDelivr, model from Google's model store) → four ratios → one of the six shapes. Thresholds are in `FACE_RULES`. The frame and landmarks are not kept. No camera, no face or a 12 s timeout → random shape.
- `src/frontend/i18n.js`: every UI string in en, de, fr, it.
- `src/frontend/app.js`: screens, API calls, the action dispatcher shared by buttons and voice.
- `src/frontend/package.json`: only `"type": "module"`, so Node can import the same files in tests.
- `src/tests/test_frontend_core.py` + `src/tests/js/core_runner.mjs`: 54 tests that run the frontend logic in Node (needs `node` on PATH; GitHub's ubuntu runner has it). Written first and seen failing. Includes the T13 case and a parity test of the Bitmoji query against the backend for 41 drafts.
- `src/scripts/ui_smoke.py`: the browser test above.
- `.gitattributes` (changed): `*.woff2 binary`.

**Screens and flow (spec §5)**
- `start`: the robot face, a greeting, "Create my Hotel Twin" and "I forgot my card". Tapping the face makes it react.
- `checkin`: room + code → guest choice (skipped for one guest) → camera or skip → builder.
- `checkin_builder` / `lockout_builder`: twin on the left; on the right one layer at a time (tabs Face, Hair, Beard, Glasses, Hat), option tiles rendered by Bitmoji on the guest's own head, colour swatches (disabled when the style is "none"; skin tone sits on the Face tab), Undo, Redo, Start again, and Surprise me (check-in only).
- `result`: "Twin saved", or the room number with "Card issued", or "Please wait for staff".
- Lockout: option, colour and skin order is reshuffled when the builder opens and after every failed check. A wrong twin only gets "That is not it yet. Try again."
- Voice: the transcript goes to `/api/voice` with the current screen and draft; the returned actions run through the same dispatcher as the buttons. Apertus's reply is shown by the mascot and spoken. A clarify question shows its options as chips.

**Gamification (user request)**
- Check-in: a three-star "disguise" meter under the twin. One star per changed item (hair, beard, glasses, hat), with a sound, a mascot jump and a new line at each star. The spec's hint "Add at least two items that don't look like you" stays under the stars.
- Lockout: three keys under the twin; one drops on each failed check. The count is local to the page, so it says nothing about the stored key. The mascot gives no feedback on single choices there.
- Progress pips in the top bar, confetti and a jingle on save and on a match, a card that slides out of a slot, a dice roll on Surprise me.

**Bitmoji findings (2026-12-05, live)**
- The server crops every PNG to its content, so the picture size and the head's place in it change with every hat or hairstyle. Shown as is, the head would jump and shrink. `avatar.js` therefore also loads the bare head (same face and skin, nothing else), finds where that head sits in the full picture (pixel comparison on the eyes-nose-mouth area at quarter size, capped per pixel so covered areas do not decide), and positions the picture so the head never moves. Checked on all 24 single options and 14 random combinations before porting to the page.
- `scale=3` renders at the `scale=1` size. See D7.

**Decisions and interpretations**
- The mascot and face are drawn as SVG from the user's reference sheet; the reference images are not in the repo.
- The avatar box is not fixed at 300 px (AVATAR spec §6) but scales with the screen height (200–380 px). Structure and keyframes follow the spec.
- Start screen by voice: the action set has no "start a flow" action, so `startIntent` matches a few words locally (card, Karte, carte, twin, einchecken …). Everything else goes to Apertus.
- A newly added hair or beard gets the first colour (black). `randomise` without layers changes hair and gives beard, glasses and hat a 60% chance each.
- Voice with `set_room` and `set_code` in one sentence submits the form. "next" presses the main button; "back" goes one step back; "cancel" returns to the face.
- Option names are spoken and shown in the guest's language only for face shapes; other tiles are pictures with English `aria-label`s from `avatar_options.json`.
- No idle timeout back to the start screen (not in the spec). The backend session still ends after 15 minutes; the page then says so and returns to the face.

**Verified live (Edge, 1280×800, 1366×650, 390×844)**
- Check-in for Priya (214 / P4R8M1), twin saved, lockout with a wrong then the right twin → room 214; unknown key → staff after 3 tries.
- Voice through live Apertus (typed transcripts): "Parlez-vous français ?" switched the language; "room two one four, code A7 K9 Q2" filled and sent the form; "I'm Ranjith" chose the guest; "give me a red beret and no glasses" changed the twin; "Ranjith, neunzehnhundertachtundneunzig" opened the lockout builder.
- Camera path with Chromium's fake camera: MediaPipe loaded and ran in about 5 s, found no face and fell back to a random shape.

**Not verified / open**
- Microphone input and speech output with real audio (the headless browser has neither). The code paths ran only through typed text.
- The face-shape rules on real faces. The thresholds are first guesses.
- D6 (face shape in the match) needs a decision.
- Phone-size layout works but is not polished: the dock covers the lower tiles until the page is scrolled.
- Nothing is committed yet. A pull request from `feat/frontend` would also contain the unmerged `feat/backend` commits.
