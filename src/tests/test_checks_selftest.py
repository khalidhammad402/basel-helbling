"""Self-test: the checks can still fail. If these pass, a planted problem is caught."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "checks"))

import basic_ci  # noqa: E402
import run_cases  # noqa: E402
import slop_scan  # noqa: E402

FAKE_KEY = "sk-" + "a1B2c3D4e5F6g7H8i9J0k1L2m3"


@pytest.mark.parametrize("text", [FAKE_KEY, "keera" + "_sk_" + "Ab1_Cd2-Ef3Gh4Ij5Kl6Mn7Op8", "sk" + "_" + "0a1b2c3d4e5f" * 4, 'api_key = "' + "Z" * 24 + '"',
                                  "-----BEGIN RSA " + "PRIVATE KEY-----"])
def test_secret_patterns_catch_planted_secret(text):
    assert any(p.search(text) for p in basic_ci.SECRET_PATTERNS)


def test_secret_patterns_ignore_normal_code():
    assert not any(p.search('token = request.headers.get("x")') for p in basic_ci.SECRET_PATTERNS)


@pytest.mark.parametrize("planted,suffix", [("console" + ".log('x')", ".js"), ("debug" + "ger;", ".js"),
                                            ("break" + "point()", ".py"), ("Lorem " + "ipsum dolor", ".md")])
def test_slop_rules_catch_planted_leftover(planted, suffix):
    hits = [d for d, pat, sfx in slop_scan.RULES if (not sfx or suffix in sfx) and pat.search(planted)]
    assert hits


def test_goalpost_guard_flags_changed_expected_answer(monkeypatch):
    cases = run_cases.load_cases()
    old = {"cases": cases}
    changed = json.loads(json.dumps(cases))
    changed[0]["expected"] = ["WRONG"]
    monkeypatch.setattr(run_cases, "git", lambda *a: json.dumps(old))
    monkeypatch.setattr(run_cases, "load_cases", lambda: changed)
    assert not run_cases.check_goalposts("HEAD").ok


def test_goalpost_guard_flags_deleted_case(monkeypatch):
    cases = run_cases.load_cases()
    monkeypatch.setattr(run_cases, "git", lambda *a: json.dumps({"cases": cases}))
    monkeypatch.setattr(run_cases, "load_cases", lambda: cases[1:])
    assert not run_cases.check_goalposts("HEAD").ok
