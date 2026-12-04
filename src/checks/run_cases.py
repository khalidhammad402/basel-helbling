"""Real cases: run the test suite and report every confirmed case as right, wrong or pending.

Also guards the goalposts: every case in the baseline (default: last commit) must still
exist with an identical `expected` value. Adding cases is fine; changing or deleting them
fails the check.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile

from common import ROOT, SRC, Result, git, python_with_pytest

CASES_REL = "src/tests/cases/acceptance_cases.json"


def load_cases() -> list[dict]:
    return json.loads((ROOT / CASES_REL).read_text(encoding="utf-8"))["cases"]


def check_goalposts(baseline: str) -> Result:
    r = Result(f"Confirmed answers unchanged since {baseline}")
    old_text = git("show", f"{baseline}:{CASES_REL}")
    if not old_text:
        r.info("not compared (no earlier version of the cases file)")
        return r
    old = {c["id"]: c for c in json.loads(old_text)["cases"]}
    new = {c["id"]: c for c in load_cases()}
    for cid, case in old.items():
        if cid not in new:
            r.fail(f"{cid} was deleted")
        elif new[cid]["expected"] != case["expected"]:
            r.fail(f"{cid} expected answer was changed")
    r.info(f"{len(old)} cases compared")
    return r


def run_tests() -> Result:
    r = Result("Real cases")
    cases = load_cases()
    py = python_with_pytest()
    if py is None:
        r.fail("pytest not available: create .venv and pip install -r src/requirements.txt")
        return r
    with tempfile.TemporaryDirectory() as tmp:
        report = os.path.join(tmp, "cases.json")
        env = {**os.environ, "HOTELTWIN_CASE_REPORT": report}
        proc = subprocess.run([py, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=SRC,
                              env=env, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        outcomes = json.loads(open(report, encoding="utf-8").read()) if os.path.exists(report) else {}
    if proc.returncode not in (0, 5):  # 5 = no tests collected
        tail = [l for l in proc.stdout.splitlines() if l.strip()][-15:]
        r.fail("pytest reported failures:")
        r.lines.extend(f"  {l}" for l in tail)
    right = sum(1 for c in cases if outcomes.get(c["id"]) == "passed")
    pending = [c["id"] for c in cases if c["id"] not in outcomes]
    for c in cases:
        if outcomes.get(c["id"]) == "failed":
            r.fail(f"WRONG {c['id']} {c['name']}")
    r.info(f"{right} of {len(cases)} confirmed cases correct")
    if pending:
        r.info(f"pending (no test yet): {', '.join(pending)}")
    return r


def run(baseline: str = "HEAD") -> list[Result]:
    return [check_goalposts(baseline), run_tests()]
