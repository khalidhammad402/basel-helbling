"""SQLite storage (spec §8). Never stores photos, frames, landmarks, audio, transcripts or
Apertus conversations.

All timestamps are ISO-8601 UTC strings from utcnow(); tests replace utcnow with a clock.
A database written by an older SCHEMA_VERSION is dropped and seeded again on start (demo data).
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS guests (
    id INTEGER PRIMARY KEY, booking_id INTEGER NOT NULL, room TEXT NOT NULL,
    first_name TEXT NOT NULL, birth_year INTEGER NOT NULL, key TEXT NOT NULL,
    avatar_json TEXT NOT NULL, expires_at TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS guests_key ON guests (key);
CREATE TABLE IF NOT EXISTS lockout_tries (
    key TEXT PRIMARY KEY, failed_count INTEGER NOT NULL, last_failed_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS robot_failures (id INTEGER PRIMARY KEY, failed_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY, type TEXT NOT NULL, room TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY, room TEXT NOT NULL, checkin_date TEXT NOT NULL,
    checkout_date TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS booking_guests (
    id INTEGER PRIMARY KEY, booking_id INTEGER NOT NULL, first_name TEXT NOT NULL,
    last_name TEXT NOT NULL, birth_date TEXT NOT NULL, code_expires_at TEXT NOT NULL,
    code_used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
SCHEMA_VERSION = 2
TABLES = ("guests", "lockout_tries", "robot_failures", "audit_events", "bookings",
          "booking_guests", "enrolment_codes", "meta")
AUDIT_TYPES = frozenset({"enrolled", "granted", "failed", "staff_escalation", "deleted"})


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.isoformat()


@contextmanager
def connect(path: Path):
    """One transaction: commit on success, roll back on error, always close."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def seed(conn: sqlite3.Connection, seed_path: Path, code_ttl_h: int) -> None:
    data = json.loads(Path(seed_path).read_text(encoding="utf-8"))
    now = utcnow()
    for b in data["bookings"]:
        checkin = (now + timedelta(days=b["checkin_offset_days"])).date().isoformat()
        checkout = (now + timedelta(days=b["checkout_offset_days"])).date().isoformat()
        conn.execute("INSERT INTO bookings (id, room, checkin_date, checkout_date, status) "
                     "VALUES (?, ?, ?, ?, ?)", (b["id"], b["room"], checkin, checkout, b["status"]))
        for g in b["guests"]:
            conn.execute("INSERT INTO booking_guests (booking_id, first_name, last_name, birth_date, "
                         "code_expires_at) VALUES (?, ?, ?, ?, ?)",
                         (b["id"], g["first_name"], g["last_name"], g["birth_date"],
                          iso(now + timedelta(hours=code_ttl_h))))


def ensure_seeded(conn: sqlite3.Connection, seed_path: Path, code_ttl_h: int) -> None:
    if conn.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
        reset(conn, seed_path, code_ttl_h)
        return
    init_schema(conn)
    if conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0:
        seed(conn, seed_path, code_ttl_h)


def reset(conn: sqlite3.Connection, seed_path: Path, code_ttl_h: int) -> None:
    for table in TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    init_schema(conn)
    seed(conn, seed_path, code_ttl_h)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def secret(conn: sqlite3.Connection) -> bytes:
    """Random value kept with the data; it decides which puzzle pieces are hidden."""
    row = conn.execute("SELECT value FROM meta WHERE name = 'secret'").fetchone()
    if row is None:
        value = secrets.token_hex(32)
        conn.execute("INSERT INTO meta (name, value) VALUES ('secret', ?)", (value,))
        return bytes.fromhex(value)
    return bytes.fromhex(row["value"])


def audit(conn: sqlite3.Connection, event_type: str, room: str | None = None) -> None:
    if event_type not in AUDIT_TYPES:
        raise ValueError(f"unknown audit event {event_type}")
    conn.execute("INSERT INTO audit_events (type, room, created_at) VALUES (?, ?, ?)",
                 (event_type, room, iso(utcnow())))
