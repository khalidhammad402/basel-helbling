"""Staff console for the mock booking tables (user decision 2026-12-05: demo only, no PIN).

Lists every person of every booking as expected, registered or checked out, and lets staff
add, edit, delete and reset them. Nothing here returns a saved twin.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from backend import db, limits
from backend.booking_provider import BookingProvider, enrolment_code
from backend.config import Settings
from backend.keys import build_key

PERSON = ("SELECT g.id, g.booking_id, g.first_name, g.last_name, g.birth_date, g.code_expires_at, "
          "g.code_used, b.room, b.checkin_date, b.checkout_date FROM booking_guests g "
          "JOIN bookings b ON b.id = g.booking_id")


class AdminError(ValueError):
    """The submitted person data is not usable."""


def clean(room: str, first_name: str, last_name: str, birth_date: str) -> tuple[str, str, str, str]:
    room, first_name, last_name = room.strip(), first_name.strip(), last_name.strip()
    if not room.isdigit():
        raise AdminError("room must be a number")
    if not last_name:
        raise AdminError("last name is required")
    try:
        born = date.fromisoformat(birth_date)
        build_key(first_name, born.year)
    except ValueError as e:
        raise AdminError(str(e)) from e
    return room, first_name, last_name, born.isoformat()


def _view(conn: sqlite3.Connection, row: sqlite3.Row, provider: BookingProvider, settings: Settings) -> dict:
    year = int(row["birth_date"][:4])
    code = enrolment_code(row["first_name"], year)
    active = provider.is_active(conn, row["booking_id"])
    registered = conn.execute("SELECT 1 FROM guests WHERE booking_id = ? AND first_name = ? AND birth_year = ?",
                              (row["booking_id"], row["first_name"], year)).fetchone() is not None
    status = "checked_out" if not active else "registered" if registered else "expected"
    return {"id": row["id"], "booking_id": row["booking_id"], "room": row["room"],
            "first_name": row["first_name"], "last_name": row["last_name"], "birth_date": row["birth_date"],
            "checkin_date": row["checkin_date"], "checkout_date": row["checkout_date"], "code": code,
            "code_valid": active and not row["code_used"] and row["code_expires_at"] > db.iso(db.utcnow()),
            "status": status, "locked": limits.key_locked(conn, code, settings.key_max_failures)}


def _row(conn: sqlite3.Connection, person_id: int) -> sqlite3.Row:
    row = conn.execute(f"{PERSON} WHERE g.id = ?", (person_id,)).fetchone()
    if row is None:
        raise LookupError("unknown person")
    return row


def _booking_for(conn: sqlite3.Connection, room: str, provider: BookingProvider, settings: Settings) -> int:
    found = conn.execute("SELECT id FROM bookings WHERE room = ? ORDER BY id", (room,)).fetchall()
    for row in found:
        if provider.is_active(conn, row["id"]):
            return row["id"]
    today = db.utcnow().date()
    # TODO: the stay length of a booking made here is fixed (admin_stay_days); a real PMS sets it.
    return conn.execute("INSERT INTO bookings (room, checkin_date, checkout_date, status) VALUES (?, ?, ?, 'active')",
                        (room, today.isoformat(), (today + timedelta(days=settings.admin_stay_days)).isoformat())).lastrowid


def _code_expiry(settings: Settings) -> str:
    return db.iso(db.utcnow() + timedelta(hours=settings.enrol_code_ttl_h))


def list_people(conn, provider, settings) -> list[dict]:
    found = conn.execute(f"{PERSON} ORDER BY b.room, g.id").fetchall()
    return [_view(conn, row, provider, settings) for row in found]


def add_person(conn, provider, settings, room, first_name, last_name, birth_date) -> dict:
    room, first_name, last_name, birth_date = clean(room, first_name, last_name, birth_date)
    booking_id = _booking_for(conn, room, provider, settings)
    person_id = conn.execute(
        "INSERT INTO booking_guests (booking_id, first_name, last_name, birth_date, code_expires_at) "
        "VALUES (?, ?, ?, ?, ?)", (booking_id, first_name, last_name, birth_date, _code_expiry(settings))).lastrowid
    return _view(conn, _row(conn, person_id), provider, settings)


def edit_person(conn, provider, settings, person_id, room, first_name, last_name, birth_date) -> dict:
    old = _row(conn, person_id)
    room, first_name, last_name, birth_date = clean(room, first_name, last_name, birth_date)
    booking_id = old["booking_id"] if room == old["room"] else _booking_for(conn, room, provider, settings)
    year = int(birth_date[:4])
    conn.execute("UPDATE booking_guests SET booking_id = ?, first_name = ?, last_name = ?, birth_date = ? WHERE id = ?",
                 (booking_id, first_name, last_name, birth_date, person_id))
    conn.execute("UPDATE guests SET booking_id = ?, room = ?, first_name = ?, birth_year = ?, key = ? "
                 "WHERE booking_id = ? AND first_name = ? AND birth_year = ?",
                 (booking_id, room, first_name, year, build_key(first_name, year),
                  old["booking_id"], old["first_name"], int(old["birth_date"][:4])))
    return _view(conn, _row(conn, person_id), provider, settings)


def _forget_twin(conn: sqlite3.Connection, row: sqlite3.Row) -> None:
    deleted = conn.execute("DELETE FROM guests WHERE booking_id = ? AND first_name = ? AND birth_year = ?",
                           (row["booking_id"], row["first_name"], int(row["birth_date"][:4]))).rowcount
    if deleted:
        db.audit(conn, "deleted", row["room"])


def delete_person(conn, person_id) -> None:
    row = _row(conn, person_id)
    _forget_twin(conn, row)
    conn.execute("DELETE FROM booking_guests WHERE id = ?", (person_id,))


def reset_person(conn, provider, settings, person_id) -> dict:
    """Delete the saved twin, open a new code and clear the failed tries of the key."""
    row = _row(conn, person_id)
    _forget_twin(conn, row)
    conn.execute("UPDATE booking_guests SET code_used = 0, code_expires_at = ? WHERE id = ?",
                 (_code_expiry(settings), person_id))
    limits.reset_key(conn, enrolment_code(row["first_name"], int(row["birth_date"][:4])))
    return _view(conn, _row(conn, person_id), provider, settings)
