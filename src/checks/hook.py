"""Claude Code hook: keeps the AI honest by running the checks.

  post  (PostToolUse on Edit|Write): run the checks after an edit to project files; on
        failure exit 2 so Claude is told what broke.
  stop  (Stop): when Claude tries to finish while a check is red, send it back to work.
        After 3 consecutive blocks it lets the stop through with a loud warning so a
        problem that needs the user (e.g. no network) cannot loop forever.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from all import run_all  # noqa: E402
from common import ROOT  # noqa: E402

COUNTER = ROOT / ".claude" / ".stop_hook_blocks"
MAX_BLOCKS = 3
NOT_DONE = ("You are not done: the checks are failing.\n"
            "Fix the cause, do not change the expected answers, and do not weaken a check.\n\n")
WATCHED = ("src/", ".claude/settings.json", ".github/", "CLAUDE.md")


def read_event() -> dict:
    try:
        return json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return {}


def post(event: dict) -> int:
    path = str((event.get("tool_input") or {}).get("file_path", "")).replace("\\", "/")
    rel = path.split(ROOT.as_posix() + "/", 1)[-1] if path else ""
    if rel and not rel.startswith(WATCHED):
        return 0
    ok, text = run_all()
    if ok:
        return 0
    print(f"Checks failed after this edit:\n{text}", file=sys.stderr)
    return 2


def stop(event: dict) -> int:
    ok, text = run_all()
    blocks = int(COUNTER.read_text()) if COUNTER.exists() else 0
    if ok:
        COUNTER.unlink(missing_ok=True)
        return 0
    if blocks >= MAX_BLOCKS:
        COUNTER.unlink(missing_ok=True)
        print(json.dumps({"systemMessage": "WARNING: checks are still failing after "
                          f"{MAX_BLOCKS} attempts. Tell the user exactly what is red.\n{text}"}))
        return 0
    COUNTER.write_text(str(blocks + 1))
    print(json.dumps({"decision": "block", "reason": NOT_DONE + text}))
    return 0


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "post"
    sys.exit({"post": post, "stop": stop}[mode](read_event()))
