"""Booking system interface (spec §9). The mock reads the seeded SQLite tables; a real PMS
connector can replace it by implementing BookingProvider.
"""
from __future__ import annotations

import re
import sqlite3
from abc import ABC, abstractmethod
from dataclasses import dataclass

from backend import db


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


class BookingProvider(ABC):
    @abstractmethod
    def find_enrolment(self, conn: sqlite3.Connection, room: str, code: str) -> int | None:
        """Booking id if the room has an active booking and the code is its unused, unexpired code."""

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
    def mark_code_used(self, conn: sqlite3.Connection, code: str) -> None:
        """Make the enrolment code unusable."""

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
        row = conn.execute(
            "SELECT b.id FROM enrolment_codes c JOIN bookings b ON b.id = c.booking_id "
            "WHERE c.code = ? AND b.room = ? AND c.used = 0 AND c.expires_at > ?",
            (normalise_code(code), str(room).strip(), db.iso(db.utcnow()))).fetchone()
        if row is None or not self.is_active(conn, row["id"]):
            return None
        return row["id"]

    def guests(self, conn, booking_id):
        found = conn.execute("SELECT first_name, last_name, birth_date FROM booking_guests "
                             "WHERE booking_id = ? ORDER BY id", (booking_id,)).fetchall()
        return [BookingGuest(r["first_name"], r["last_name"], int(r["birth_date"][:4])) for r in found]

    def room_of(self, conn, booking_id):
        row = conn.execute("SELECT room FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        return row["room"] if row else None

    def mark_code_used(self, conn, code):
        conn.execute("UPDATE enrolment_codes SET used = 1 WHERE code = ?", (normalise_code(code),))

    def checkout(self, conn, booking_id):
        conn.execute("UPDATE bookings SET status = 'checked_out' WHERE id = ?", (booking_id,))
