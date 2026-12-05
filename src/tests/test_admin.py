"""Admin page API (user decision 2026-12-05): manage expected and registered people."""
from __future__ import annotations

import pytest

from tests.conftest import load_case
from tests.helpers import CODES, TWIN_PRIYA, TWIN_RANJITH, WRONG, attempt, enrol, lockout_start


def people(client):
    return client.get("/api/admin/guests").json()["guests"]


def person(client, first_name):
    return next(p for p in people(client) if p["first_name"] == first_name)


@pytest.mark.case("T19")
def test_added_person_is_expected_and_can_check_in(make_client):
    case = load_case("T19")
    expected = case["expected"]
    client = make_client()
    added = client.post("/api/admin/guests", json=case["input"]).json()
    assert added["code"] == expected["code"] and added["status"] == expected["status_before"]
    assert enrol(client, case["input"]["room"], added["code"], 0, TWIN_PRIYA) == expected["enrol"]
    assert person(client, case["input"]["first_name"])["status"] == expected["status_after"]


def test_list_shows_seeded_people_with_code_and_status(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    seen = {p["first_name"]: (p["room"], p["code"], p["status"]) for p in people(client)}
    assert seen == {"Ranjith": ("214", "RANJ1998", "registered"), "Priya": ("214", "PRIY2000", "expected"),
                    "Jürg": ("305", "JURG1985", "expected"), "Li": ("112", "LI1990", "expected"),
                    "Marta": ("401", "MART1979", "checked_out")}


def test_list_never_contains_a_twin(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    assert "mohawk" not in client.get("/api/admin/guests").text
    assert all("avatar" not in p for p in people(client))


def test_added_person_joins_the_active_booking_of_the_room(make_client):
    client = make_client()
    added = client.post("/api/admin/guests", json={"room": "305", "first_name": "Anna", "last_name": "Meier",
                                                   "birth_date": "1988-03-02"}).json()
    assert added["booking_id"] == person(client, "Jürg")["booking_id"]


@pytest.mark.parametrize("change", [{"room": "21 4"}, {"first_name": "1234"}, {"last_name": ""},
                                    {"birth_date": "1850-01-01"}, {"birth_date": "tomorrow"}])
def test_add_rejects_bad_data(make_client, change):
    client = make_client()
    body = {"room": "118", "first_name": "Anna", "last_name": "Meier", "birth_date": "1988-03-02", **change}
    assert client.post("/api/admin/guests", json=body).status_code == 422


def test_edit_changes_the_name_and_with_it_the_code(make_client):
    client = make_client()
    li = person(client, "Li")
    out = client.put(f"/api/admin/guests/{li['id']}", json={"room": "112", "first_name": "Lina",
                                                              "last_name": "Wang", "birth_date": "1991-11-30"}).json()
    assert (out["first_name"], out["code"]) == ("Lina", "LINA1991")
    assert enrol(client, "112", "LINA1991", 0, TWIN_PRIYA) == {"ok": True}


def test_edit_of_a_registered_person_keeps_the_twin_under_the_new_key(make_client):
    client = make_client()
    enrol(client, "112", CODES["112"], 0, TWIN_PRIYA)
    li = person(client, "Li")
    client.put(f"/api/admin/guests/{li['id']}", json={"room": "120", "first_name": "Lina",
                                                        "last_name": "Wang", "birth_date": "1990-11-30"})
    assert person(client, "Lina")["status"] == "registered"
    assert attempt(client, "Lina", 1990, TWIN_PRIYA) == {"result": "granted", "room": "120"}
    assert attempt(client, "Li", 1990, TWIN_PRIYA) == {"result": "retry"}


def test_edit_and_delete_of_an_unknown_person_is_404(make_client):
    client = make_client()
    body = {"room": "112", "first_name": "Lina", "last_name": "Wang", "birth_date": "1990-11-30"}
    assert client.put("/api/admin/guests/999", json=body).status_code == 404
    assert client.delete("/api/admin/guests/999").status_code == 404
    assert client.post("/api/admin/guests/999/reset").status_code == 404


def test_delete_removes_the_person_and_the_twin(make_client):
    client = make_client()
    enrol(client, "214", CODES["214b"], 1, TWIN_PRIYA)
    assert client.delete(f"/api/admin/guests/{person(client, 'Priya')['id']}").json() == {"ok": True}
    assert "Priya" not in [p["first_name"] for p in people(client)]
    assert attempt(client, "Priya", 2000, TWIN_PRIYA) == {"result": "retry"}


def test_reset_deletes_the_twin_gives_a_new_code_and_unlocks_the_key(make_client):
    client = make_client()
    enrol(client, "214", CODES["214a"], 0, TWIN_RANJITH)
    for _ in range(3):
        attempt(client, "Ranjith", 1998, WRONG)
    assert lockout_start(client, "Ranjith", 1998) == {"result": "staff"}
    ranjith = person(client, "Ranjith")
    assert ranjith["locked"] is True
    out = client.post(f"/api/admin/guests/{ranjith['id']}/reset").json()
    assert (out["status"], out["code_valid"], out["locked"]) == ("expected", True, False)
    assert "session_id" in lockout_start(client, "Ranjith", 1998)
    assert enrol(client, "214", CODES["214a"], 0, TWIN_PRIYA) == {"ok": True}


def test_expired_code_is_shown_and_reset_renews_it(make_client, clock):
    client = make_client()
    clock.advance(hours=25)
    li = person(client, "Li")
    assert (li["status"], li["code_valid"]) == ("expected", False)
    assert client.post(f"/api/admin/guests/{li['id']}/reset").json()["code_valid"] is True
    assert enrol(client, "112", CODES["112"], 0, TWIN_PRIYA) == {"ok": True}
