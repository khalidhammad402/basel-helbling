"""HTTP API flows: enrolment, lockout, checkout, expiry, voice, options, avatar proxy."""
from __future__ import annotations

import json
import sqlite3

import pytest

from backend import bitmoji
from tests.conftest import load_case
from tests.helpers import (CODES, TWIN_PRIYA, TWIN_RANJITH, WRONG, attempt, enrol,
                           lockout_start, verify)


def rows(client, sql, *args):
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        return conn.execute(sql, args).fetchall()


def execute(client, sql, *args):
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute(sql, args)


@pytest.mark.case("T7")
def test_enrolment_code_cannot_be_reused(make_client):
    case = load_case("T7")
    client = make_client()
    assert enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH) == {"ok": True}
    second = client.post("/api/enrol/start", json={"room": "214", "code": CODES["214a"]}).json()
    assert second == case["expected"]["second_use"]


@pytest.mark.case("T11")
def test_checkout_deletes_every_guest_of_the_booking(make_client):
    case = load_case("T11")
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    enrol(client, "214", CODES["214b"], 1, TWIN_PRIYA)
    booking_id = rows(client, "SELECT id FROM bookings WHERE room = ?", case["input"]["checkout_room"])[0][0]
    out = client.post("/api/pms/checkout", json={"booking_id": booking_id}).json()
    assert out == {"deleted": case["expected"]["deleted"]}
    remaining = rows(client, "SELECT COUNT(*) FROM guests WHERE booking_id = ?", booking_id)[0][0]
    assert remaining == case["expected"]["remaining_guests_for_booking"]
    assert attempt(client, "Ranjith", 1998, TWIN_RANJITH)["result"] == "retry"


@pytest.mark.case("T12")
def test_touch_flows_work_with_apertus_offline(make_client):
    case = load_case("T12")
    client = make_client()
    voice = client.post("/api/voice", json={"transcript": "blue hair", "screen": "checkin_builder",
                                            "draft": TWIN_RANJITH, "language": "en"}).json()
    assert (voice["actions"] == [] and voice["reply"] != "") is case["expected"]["voice_reply_is_fallback"]
    assert (enrol(client, "305", CODES["305"], 0, TWIN_PRIYA) == {"ok": True}) is case["expected"]["enrol_ok"]
    assert attempt(client, "Jürg", 1985, TWIN_PRIYA)["result"] == case["expected"]["lockout_result"]


@pytest.mark.case("T14")
def test_enrolment_code_is_first_four_letters_plus_birth_year(make_client):
    case = load_case("T14")
    client = make_client()
    inp = case["input"]
    old = client.post("/api/enrol/start", json={"room": inp["room"], "code": inp["old_random_code"]}).json()
    assert old == case["expected"]["old_random_code"]
    out = client.post("/api/enrol/start", json={"room": inp["room"], "code": inp["typed_code"]}).json()
    assert [g["display_name"] for g in out["guests"]] == case["expected"]["guests"]


def test_enrol_start_lists_only_the_guest_who_owns_the_code(make_client):
    client = make_client()
    out = client.post("/api/enrol/start", json={"room": "214", "code": "priy 2000"}).json()
    assert out["guests"] == [{"guest_index": 1, "display_name": "Priya G."}]


def test_enrol_start_lists_every_guest_sharing_the_code(make_client):
    client = make_client()
    execute(client, "INSERT INTO booking_guests (booking_id, first_name, last_name, birth_date, "
                    "code_expires_at) SELECT booking_id, 'Ranja', 'Gopalan', '1998-01-01', code_expires_at "
                    "FROM booking_guests WHERE first_name = 'Ranjith'")
    out = client.post("/api/enrol/start", json={"room": "214", "code": CODES["214a"]}).json()
    assert [g["guest_index"] for g in out["guests"]] == [0, 2]


def test_enrol_select_rejects_a_guest_with_another_code(make_client):
    client = make_client()
    sid = client.post("/api/enrol/start", json={"room": "214", "code": CODES["214a"]}).json()["session_id"]
    assert client.post("/api/enrol/select", json={"session_id": sid, "guest_index": 1}).status_code == 422


def test_one_guest_enrolling_leaves_the_other_code_open(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    assert enrol(client, "214", CODES["214b"], 1, TWIN_PRIYA) == {"ok": True}


@pytest.mark.parametrize("room,code", [("214", "WRONG1"), ("305", CODES["214a"]),
                                       ("999", CODES["214a"]), ("401", CODES["401"])])
def test_enrol_start_rejects_bad_room_code_or_inactive_booking(make_client, room, code):
    client = make_client()
    assert client.post("/api/enrol/start", json={"room": room, "code": code}).json() == {"error": "ask_staff"}


def test_expired_enrolment_code_is_rejected(make_client, clock):
    client = make_client()
    clock.advance(hours=25)
    out = client.post("/api/enrol/start", json={"room": "112", "code": CODES["112"]}).json()
    assert out == {"error": "ask_staff"}


def test_enrol_select_rejects_unknown_guest_index(make_client):
    client = make_client()
    sid = client.post("/api/enrol/start", json={"room": "112", "code": CODES["112"]}).json()["session_id"]
    assert client.post("/api/enrol/select", json={"session_id": sid, "guest_index": 5}).status_code == 422


def test_enrol_save_requires_a_selected_guest(make_client):
    client = make_client()
    sid = client.post("/api/enrol/start", json={"room": "112", "code": CODES["112"]}).json()["session_id"]
    assert client.post("/api/enrol/save", json={"session_id": sid, "avatar": TWIN_PRIYA}).status_code == 409


def test_enrol_save_rejects_invalid_avatar(make_client):
    client = make_client()
    sid = client.post("/api/enrol/start", json={"room": "112", "code": CODES["112"]}).json()["session_id"]
    client.post("/api/enrol/select", json={"session_id": sid, "guest_index": 0})
    bad = {**TWIN_PRIYA, "hat": "top_hat"}
    assert client.post("/api/enrol/save", json={"session_id": sid, "avatar": bad}).status_code == 422


def test_unknown_session_is_rejected(make_client):
    client = make_client()
    assert client.post("/api/enrol/select", json={"session_id": "nope", "guest_index": 0}).status_code == 404
    assert client.post("/api/lockout/verify", json={"session_id": "nope", "avatar": WRONG}).status_code == 404


def test_same_key_and_same_twin_is_already_taken(make_client):
    client = make_client()
    execute(client, "INSERT INTO booking_guests (booking_id, first_name, last_name, birth_date, "
                    "code_expires_at) SELECT booking_id, 'Ranja', 'Gopalan', '1998-01-01', code_expires_at "
                    "FROM booking_guests WHERE first_name = 'Ranjith'")
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    assert enrol(client, "214", CODES["214a"], 2, TWIN_RANJITH) == {"error": "already_taken"}
    assert enrol(client, "214", CODES["214a"], 2, TWIN_PRIYA) == {"ok": True}


def test_different_key_may_reuse_a_twin(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    assert enrol(client, "214", CODES["214b"], 1, TWIN_RANJITH) == {"ok": True}


def test_granted_shows_the_room(make_client):
    client = make_client()
    enrol(client, "214", CODES["214b"], 1, TWIN_PRIYA)
    rebuilt = {**TWIN_PRIYA, "skin": "skin_6"}
    assert attempt(client, "Priya", 2000, rebuilt) == {"result": "granted", "room": "214"}


def test_no_grant_when_booking_is_no_longer_active(make_client):
    client = make_client()
    enrol(client, "112", CODES["112"], 0, TWIN_PRIYA)
    execute(client, "UPDATE bookings SET status = 'checked_out' WHERE room = '112'")
    assert attempt(client, "Li", 1990, TWIN_PRIYA)["result"] == "staff"


def test_same_session_allows_another_try_after_retry(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    sid = lockout_start(client, "Ranjith", 1998)["session_id"]
    assert verify(client, sid, WRONG) == {"result": "retry"}
    assert verify(client, sid, TWIN_RANJITH) == {"result": "granted", "room": "214"}


def test_lockout_start_rejects_impossible_birth_year(make_client):
    client = make_client()
    r = client.post("/api/lockout/start", json={"first_name": "Li", "birth_year": 1850})
    assert r.status_code == 422


def test_audit_log_records_events_without_room_on_failure(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    attempt(client, "Ranjith", 1998, WRONG)
    attempt(client, "Ranjith", 1998, TWIN_RANJITH)
    events = rows(client, "SELECT type, room FROM audit_events ORDER BY id")
    assert events == [("enrolled", "214"), ("failed", None), ("granted", "214")]


def test_expiry_job_deletes_expired_guest_records(make_client, clock):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    clock.advance(days=30)
    from backend.main import run_expiry
    assert run_expiry(client.app.state.settings) == 1
    assert rows(client, "SELECT COUNT(*) FROM guests")[0][0] == 0
    assert ("deleted", "214") in rows(client, "SELECT type, room FROM audit_events")


def test_admin_reset_reseeds_and_clears_guests(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    assert client.post("/api/admin/reset").json() == {"ok": True}
    assert rows(client, "SELECT COUNT(*) FROM guests")[0][0] == 0
    assert enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH) == {"ok": True}


def test_options_endpoint_serves_the_option_set(make_client):
    body = make_client().get("/api/options").json()
    assert [o["id"] for o in body["layers"]["face"]["options"]] == \
        ["oval", "round", "square", "heart", "diamond", "long"]
    assert "_about" not in body and "bitmoji_base" in body


def test_voice_endpoint_returns_validated_actions(make_client):
    class Scripted:
        def complete(self, messages):
            return json.dumps({"actions": [{"type": "set_style", "layer": "hat", "value": "crown"},
                                           {"type": "grant_access"}],
                               "reply": "Crown on.", "clarify": None, "confidence": 0.9})

    client = make_client(llm=Scripted())
    out = client.post("/api/voice", json={"transcript": "a crown", "screen": "checkin_builder",
                                          "draft": TWIN_RANJITH, "language": "en"}).json()
    assert out["actions"] == [{"type": "set_style", "layer": "hat", "value": "crown"}]


def test_avatar_proxy_returns_png(make_client, monkeypatch):
    seen = {}

    def fake_fetch(query):
        seen["query"] = query
        return b"\x89PNG fake"

    monkeypatch.setattr(bitmoji, "fetch_png", fake_fetch)
    r = make_client().get("/avatar?scale=3&hair=1303")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert seen["query"] == "scale=3&hair=1303"


def test_avatar_proxy_returns_502_when_bitmoji_fails(make_client, monkeypatch):
    def failing(query):
        raise bitmoji.BitmojiError("Could not reach Bitmoji: ConnectError")

    monkeypatch.setattr(bitmoji, "fetch_png", failing)
    r = make_client().get("/avatar?scale=3")
    assert r.status_code == 502 and r.text


def test_avatar_with_a_scene_is_saved_and_needed_for_access(make_client):
    client = make_client()
    twin = {**TWIN_PRIYA, "background": "alps"}
    assert enrol(client, "214", CODES["214b"], 1, twin) == {"ok": True}
    assert attempt(client, "Priya", 2000, TWIN_PRIYA) == {"result": "retry"}
    assert attempt(client, "Priya", 2000, twin) == {"result": "granted", "room": "214"}


def test_database_from_an_older_version_is_rebuilt(make_client):
    client = make_client()
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA user_version = 1")
        conn.execute("DROP TABLE booking_guests")
    again = make_client(db_path=path)
    assert enrol(again, "214", CODES["214a"], 0, TWIN_RANJITH) == {"ok": True}
