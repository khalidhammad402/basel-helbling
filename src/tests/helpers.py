"""Shared request helpers for API tests (seed data: src/backend/seed.json)."""
from __future__ import annotations

CODES = {"214a": "RANJ1998", "214b": "PRIY2000", "305": "JURG1985", "112": "LI1990", "401": "MART1979"}

TWIN_RANJITH = {"face": "round", "skin": "skin_4", "hair": {"style": "mohawk", "colour": "blue"},
                "beard": {"style": "handlebar", "colour": "black"}, "glasses": "heart_shades",
                "hat": None}
TWIN_PRIYA = {"face": "heart", "skin": "skin_3", "hair": {"style": "long", "colour": "red"},
              "beard": None, "glasses": None, "hat": "crown"}
WRONG = {"face": "square", "skin": "skin_1", "hair": None, "beard": None, "glasses": None,
         "hat": "hard_hat"}


def enrol(client, room, code, guest_index, avatar):
    start = client.post("/api/enrol/start", json={"room": room, "code": code}).json()
    assert "session_id" in start, start
    sid = start["session_id"]
    assert client.post("/api/enrol/select", json={"session_id": sid, "guest_index": guest_index}).json() == {"ok": True}
    return client.post("/api/enrol/save", json={"session_id": sid, "avatar": avatar}).json()


def lockout_start(client, first_name, birth_year):
    return client.post("/api/lockout/start", json={"first_name": first_name, "birth_year": birth_year}).json()


def verify(client, session_id, avatar):
    return client.post("/api/lockout/verify", json={"session_id": session_id, "avatar": avatar}).json()


def attempt(client, first_name, birth_year, avatar):
    """One full lockout attempt: start + verify. Returns the final result body."""
    start = lockout_start(client, first_name, birth_year)
    if "session_id" not in start:
        return start
    return verify(client, start["session_id"], avatar)
