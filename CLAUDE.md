# Instructions for AI assistants working in this repo

1. **Before doing anything, read [docs/BUILD_LOG.md](docs/BUILD_LOG.md).** It holds the full project context, the open decisions, and every step taken so far.
2. The specs in [docs/specs/](docs/specs/) are the source of truth. Do not invent features. Where something is unspecified, keep it simple and add a `TODO` comment.
3. Work step by step: run only the step the user asks for in the current prompt.
4. After every step, **append an entry to docs/BUILD_LOG.md** covering what was done, which files changed, the decisions made, how to run and test the result, and any open issues. Name the model used and give the date.
5. Do not rename or move README.md, technical_report.md, challenge_description.md or LICENSE. All code goes in `src/`.

## Nothing is done until a check says so

Run `python src/checks/all.py` (basic CI, slop scan, real cases). The Claude Code hooks in
`.claude/settings.json` run it after every edit and before you finish. The pipeline
(`.github/workflows/pipeline.yml`) runs it on every push and PR. The local git pre-commit
hook runs it too (install: `cp src/checks/pre-commit .git/hooks/pre-commit`).

Confirmed cases live in `src/tests/cases/acceptance_cases.json` (spec §13, T1–T13). Every
case needs a pytest test marked `@pytest.mark.case("T<n>")`. A new rule starts as a new case.

**Three things the AI may not do:**
1. **Move the goalposts.** Do not change an expected answer or delete a case to get to green.
2. **Make things up.** Do not invent rules, option IDs, endpoints or sources. If the specs,
   `src/backend/avatar_options.json` or the BUILD_LOG do not say it, ask the user.
3. **Switch off the alarm.** Do not weaken a check, the hooks, the pre-commit hook or the
   pipeline. Add checks; never remove them.

**Anti-slop code checker (pull requests).** Write code, commits and PR text with the
`anti-slop-pr` skill. Work on a feature branch, never on `main`. Before opening a PR, run
`python src/checks/all.py --pr-title "<title>" --pr-body-file <file>` and fix every FAIL.
The pipeline runs the same checker on every PR. Its limits are: at most 50 files,
10,000 lines and 10 added comment lines per PR; a final newline in every file; no edits to
README.md or LICENSE; commit messages of at most 500 characters, all from one author; and
a short PR description (at most 2 emoji and 5 code references).

## Tools and skills available

- **Project skills** (`.claude/skills/`, sources and versions pinned in `skills-lock.json`):
  frontend-design, web-design-guidelines, animate, review-animations, animation-performance
  (frontend and avatar motion); test-driven-development, systematic-debugging,
  verification-before-completion (backend work); webapp-testing (Playwright end-to-end);
  pdf, pptx (technical report and pitch deck); anti-slop-pr (code checker for PRs); graphify.
- **Playwright MCP** (`.mcp.json`): drive the real page in a browser to verify flows.
- **GitHub CLI** `gh` at `C:\Program Files\GitHub CLI\gh.exe` for PRs and pipeline runs
  (`gh run list`). It needs `gh auth login` once.
- **Parallel work:** `claude --worktree <name>` gives each session its own branch, for
  example one for the backend and one for the frontend.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
