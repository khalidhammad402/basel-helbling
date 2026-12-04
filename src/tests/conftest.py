"""Pytest setup: makes src/ importable and reports @pytest.mark.case outcomes.

src/checks/run_cases.py sets HOTELTWIN_CASE_REPORT to a file path; this plugin writes
{case_id: "passed" | "failed"} there so each confirmed case can be shown as right or wrong.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

CASES_FILE = SRC / "tests" / "cases" / "acceptance_cases.json"
_outcomes: dict[str, str] = {}


def load_case(case_id: str) -> dict:
    """Return one confirmed case by id, for use inside tests."""
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))["cases"]
    return next(c for c in cases if c["id"] == case_id)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "case(id): links a test to a confirmed acceptance case")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    outcome = yield
    report = outcome.get_result()
    marker = item.get_closest_marker("case")
    if marker is None or report.when not in ("setup", "call"):
        return
    case_id = marker.args[0]
    if report.failed:
        _outcomes[case_id] = "failed"
    elif report.when == "call" and report.passed:
        _outcomes.setdefault(case_id, "passed")


def pytest_sessionfinish(session: pytest.Session) -> None:
    target = os.environ.get("HOTELTWIN_CASE_REPORT")
    if target:
        Path(target).write_text(json.dumps(_outcomes), encoding="utf-8")
