"""Lockout limits and same-response rules (spec §5.2, §11.2-11.5)."""
from __future__ import annotations

import time

import pytest

from tests.conftest import load_case
from tests.helpers import CODES, TWIN_RANJITH, WRONG, attempt, enrol, lockout_start, verify


@pytest.mark.case("T4")
def test_unknown_key_behaves_like_wrong_avatar(make_client):
    case = load_case("T4")
    client = make_client()
    assert enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH) == {"ok": True}
    wrong_avatar_body = attempt(client, "Ranjith", 1998, WRONG)
    inp = case["input"]
    responses = [attempt(client, inp["first_name"], inp["birth_year"], TWIN_RANJITH)
                 for _ in range(inp["attempts"])]
    assert [r["result"] for r in responses] == case["expected"]["responses"]
    assert (responses[0] == wrong_avatar_body) is case["expected"]["same_body_as_wrong_avatar"]


@pytest.mark.case("T5")
def test_three_wrong_rebuilds_lock_that_key(make_client):
    case = load_case("T5")
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    results = [attempt(client, "Ranjith", 1998, WRONG)["result"]
               for _ in range(case["input"]["wrong_attempts"])]
    results.append(attempt(client, "Ranjith", 1998, TWIN_RANJITH)["result"])
    assert results == case["expected"]["responses"]


@pytest.mark.case("T6")
def test_five_wrong_rebuilds_across_keys_lock_the_robot(make_client):
    case = load_case("T6")
    client = make_client()
    names = ["Anna", "Bert", "Carl", "Dora", "Emil"]
    assert case["input"]["wrong_attempts_on_different_keys"] == len(names)
    results = [attempt(client, name, 1980, WRONG)["result"] for name in names]
    assert results == ["retry"] * 4 + ["staff"]
    assert lockout_start(client, "Ranjith", 1998)["result"] == case["expected"]["result_after_limit"]


def test_robot_limit_lifts_after_the_rolling_hour(make_client, clock):
    client = make_client()
    for name in ["Anna", "Bert", "Carl", "Dora", "Emil"]:
        attempt(client, name, 1980, WRONG)
    assert lockout_start(client, "Fritz", 1980) == {"result": "staff"}
    clock.advance(seconds=3601)
    assert "session_id" in lockout_start(client, "Fritz", 1980)


def test_open_session_gets_staff_once_robot_limit_is_reached(make_client):
    client = make_client()
    sid = lockout_start(client, "Ranjith", 1998)["session_id"]
    for name in ["Anna", "Bert", "Carl", "Dora", "Emil"]:
        attempt(client, name, 1980, WRONG)
    assert verify(client, sid, TWIN_RANJITH) == {"result": "staff"}


def test_success_resets_the_key_counter(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    assert attempt(client, "Ranjith", 1998, WRONG)["result"] == "retry"
    assert attempt(client, "Ranjith", 1998, WRONG)["result"] == "retry"
    assert attempt(client, "Ranjith", 1998, TWIN_RANJITH) == {"result": "granted", "room": "214"}
    assert attempt(client, "Ranjith", 1998, WRONG)["result"] == "retry"


def test_locked_key_stays_locked_until_admin_reset(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    for _ in range(3):
        attempt(client, "Ranjith", 1998, WRONG)
    assert lockout_start(client, "Ranjith", 1998) == {"result": "staff"}
    client.post("/api/admin/reset")
    assert "session_id" in lockout_start(client, "Ranjith", 1998)


def test_lockout_start_always_returns_a_session_for_unknown_keys(make_client):
    client = make_client(lockout_mode="full")
    known, unknown = lockout_start(client, "Ranjith", 1998), lockout_start(client, "Nobody", 1970)
    assert set(known) == set(unknown) == {"session_id"}


def test_responses_have_a_minimum_duration(make_client):
    client = make_client(min_response_s=0.2)
    t0 = time.perf_counter()
    attempt(client, "Nobody", 1970, WRONG)
    assert time.perf_counter() - t0 >= 0.4
