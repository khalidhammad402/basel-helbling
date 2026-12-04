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
| D4 | Apertus endpoint: the user will paste `LLM_BASE_URL` in chat and put the token in `.env` (`LLM_API_KEY`). `.env` is git-ignored. Do not print or commit it. Until it arrives, voice tests use a mocked LLM. | WAITING FOR USER |
| D5 | Spec says "staff action" can reset a key's lockout; no staff endpoint is specified, so only `/api/admin/reset` resets it (TODO in code). | PROPOSED |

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
