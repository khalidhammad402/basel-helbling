"""Booking system interface (spec §9). The mock reads the seeded SQLite tables; a real PMS
connector can replace it by implementing BookingProvider.

A guest's enrolment code is the Layer 1 key: first 4 letters of the first name plus the
birth year (user decision 2026-12-05). It is single use and expires, per guest.
"""
from __future__ import annotations

import re
import sqlite3
from abc import ABC, abstractmethod
from dataclasses import dataclass

from backend import db
from backend.keys import build_key


@dataclass(frozen=True)
class BookingGuest:
    first_name: str
    last_name: str
    birth_year: int

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name[:1]}."


def normalise_code(code: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", code or "").upper()


def enrolment_code(first_name: str, birth_year: int) -> str:
    try:
        return build_key(first_name, birth_year)
    except ValueError:
        return ""


class BookingProvider(ABC):
    @abstractmethod
    def find_enrolment(self, conn: sqlite3.Connection, room: str, code: str) -> int | None:
        """Booking id if the room has an active booking with a guest whose open code this is."""

    @abstractmethod
    def code_holders(self, conn: sqlite3.Connection, booking_id: int, code: str) -> list[int]:
        """guest_index of every guest of the booking whose unused, unexpired code this is."""

    @abstractmethod
    def guests(self, conn: sqlite3.Connection, booking_id: int) -> list[BookingGuest]:
        """Guests of the booking, in a stable order (index = guest_index)."""

    @abstractmethod
    def is_active(self, conn: sqlite3.Connection, booking_id: int) -> bool:
        """True while the booking is checked in and today is within its stay."""

    @abstractmethod
    def room_of(self, conn: sqlite3.Connection, booking_id: int) -> str | None:
        """Room number of the booking."""

    @abstractmethod
    def mark_code_used(self, conn: sqlite3.Connection, booking_id: int, guest_index: int) -> None:
        """Make the enrolment code of that guest unusable."""

    @abstractmethod
    def checkout(self, conn: sqlite3.Connection, booking_id: int) -> None:
        """Mark the booking as checked out."""


class MockBookingProvider(BookingProvider):
    def is_active(self, conn, booking_id):
        row = conn.execute("SELECT checkin_date, checkout_date, status FROM bookings WHERE id = ?",
                           (booking_id,)).fetchone()
        if row is None or row["status"] != "active":
            return False
        today = db.utcnow().date().isoformat()
        return row["checkin_date"] <= today <= row["checkout_date"]

    def find_enrolment(self, conn, room, code):
        found = conn.execute("SELECT id FROM bookings WHERE room = ? ORDER BY id", (str(room).strip(),)).fetchall()
        for row in found:
            if self.is_active(conn, row["id"]) and self.code_holders(conn, row["id"], code):
                return row["id"]
        return None

    def code_holders(self, conn, booking_id, code):
        wanted, now = normalise_code(code), db.iso(db.utcnow())
        found = conn.execute("SELECT first_name, birth_date, code_expires_at, code_used FROM booking_guests "
                             "WHERE booking_id = ? ORDER BY id", (booking_id,)).fetchall()
        return [i for i, r in enumerate(found)
                if wanted and not r["code_used"] and r["code_expires_at"] > now
                and enrolment_code(r["first_name"], int(r["birth_date"][:4])) == wanted]

    def guests(self, conn, booking_id):
        found = conn.execute("SELECT first_name, last_name, birth_date FROM booking_guests "
                             "WHERE booking_id = ? ORDER BY id", (booking_id,)).fetchall()
        return [BookingGuest(r["first_name"], r["last_name"], int(r["birth_date"][:4])) for r in found]

    def room_of(self, conn, booking_id):
        row = conn.execute("SELECT room FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        return row["room"] if row else None

    def mark_code_used(self, conn, booking_id, guest_index):
        conn.execute("UPDATE booking_guests SET code_used = 1 WHERE id = (SELECT id FROM booking_guests "
                     "WHERE booking_id = ? ORDER BY id LIMIT 1 OFFSET ?)", (booking_id, guest_index))

    def checkout(self, conn, booking_id):
        conn.execute("UPDATE bookings SET status = 'checked_out' WHERE id = ?", (booking_id,))
