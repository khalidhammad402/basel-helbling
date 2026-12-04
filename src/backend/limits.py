"""Try limits (spec §11.3-11.4): per key, and per rolling hour across the whole robot.

Failures are counted for unknown keys exactly like for known keys, so the responses never
reveal whether a key exists.
"""
from __future__ import annotations

import sqlite3
from datetime import timedelta

from backend import db


def key_locked(conn: sqlite3.Connection, key: str, max_failures: int) -> bool:
    row = conn.execute("SELECT failed_count FROM lockout_tries WHERE key = ?", (key,)).fetchone()
    return row is not None and row["failed_count"] >= max_failures


def robot_locked(conn: sqlite3.Connection, max_failures: int, window_s: int) -> bool:
    since = db.iso(db.utcnow() - timedelta(seconds=window_s))
    count = conn.execute("SELECT COUNT(*) FROM robot_failures WHERE failed_at > ?", (since,)).fetchone()[0]
    return count >= max_failures


def record_failure(conn: sqlite3.Connection, key: str) -> None:
    now = db.iso(db.utcnow())
    conn.execute(
        "INSERT INTO lockout_tries (key, failed_count, last_failed_at) VALUES (?, 1, ?) "
        "ON CONFLICT(key) DO UPDATE SET failed_count = failed_count + 1, last_failed_at = excluded.last_failed_at",
        (key, now))
    conn.execute("INSERT INTO robot_failures (failed_at) VALUES (?)", (now,))


def reset_key(conn: sqlite3.Connection, key: str) -> None:
    conn.execute("DELETE FROM lockout_tries WHERE key = ?", (key,))
