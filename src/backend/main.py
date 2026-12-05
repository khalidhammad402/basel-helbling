"""Hotel Twin backend (spec §10). Plain code makes every access decision; Apertus only
proposes UI actions through /api/voice and has no endpoint that grants access.

Run from src/:  uvicorn backend.main:app --port 8000
"""
from __future__ import annotations

import asyncio
import json
import secrets
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, time as dtime, timedelta, timezone

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import admin, apertus, bitmoji, db, limits, puzzle, tts
from backend.booking_provider import BookingProvider, MockBookingProvider
from backend.config import Settings
from backend.keys import build_key
from backend.matching import avatars_match
from backend.options import AvatarError, load_options, public_options, validate_avatar
from backend.prompts import LANGUAGES

STAFF = {"result": "staff"}
RETRY = {"result": "retry"}
ASK_STAFF = {"error": "ask_staff"}
DECOY = {"face": "oval", "skin": "skin_1", "hair": None, "beard": None, "glasses": None, "hat": None}


class EnrolStart(BaseModel):
    room: str = Field(max_length=10)
    code: str = Field(max_length=20)


class EnrolSelect(BaseModel):
    session_id: str
    guest_index: int


class AvatarBody(BaseModel):
    session_id: str
    avatar: dict


class LockoutStart(BaseModel):
    first_name: str = Field(min_length=1, max_length=60)
    birth_year: int


class VoiceBody(BaseModel):
    transcript: str = Field(max_length=1000)
    screen: str
    draft: dict | None = None
    language: str = "en"


class Checkout(BaseModel):
    booking_id: int


class Speak(BaseModel):
    text: str = Field(min_length=1, max_length=400)
    language: str = Field(pattern=f"^({'|'.join(LANGUAGES)})$")


class Person(BaseModel):
    room: str = Field(max_length=5)
    first_name: str = Field(max_length=60)
    last_name: str = Field(max_length=60)
    birth_date: str = Field(max_length=10)


class Sessions:
    """Short-lived in-memory sessions for the enrol and lockout flows (never persisted)."""

    def __init__(self, ttl_s: int):
        self.ttl = timedelta(seconds=ttl_s)
        self._data: dict[str, dict] = {}
        self._lock = threading.Lock()

    def create(self, kind: str, **values) -> str:
        sid = secrets.token_urlsafe(24)
        with self._lock:
            self._data[sid] = {"kind": kind, "expires": db.utcnow() + self.ttl, **values}
        return sid

    def get(self, sid: str, kind: str) -> dict:
        with self._lock:
            session = self._data.get(sid)
            if session is None or session["kind"] != kind or session["expires"] < db.utcnow():
                self._data.pop(sid, None)
                raise HTTPException(404, "unknown or expired session")
            return session

    def drop(self, sid: str) -> None:
        with self._lock:
            self._data.pop(sid, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


def run_expiry(settings: Settings) -> int:
    """Delete guest records whose expires_at has passed (spec §5.3). Returns the count."""
    with db.connect(settings.db_path) as conn:
        expired = conn.execute("SELECT id, room FROM guests WHERE expires_at < ?",
                               (db.iso(db.utcnow()),)).fetchall()
        for row in expired:
            conn.execute("DELETE FROM guests WHERE id = ?", (row["id"],))
            db.audit(conn, "deleted", row["room"])
    return len(expired)


def guest_expiry(checkout_date: str) -> str:
    day = datetime.fromisoformat(checkout_date).date()
    return db.iso(datetime.combine(day, dtime(23, 59, 59), tzinfo=timezone.utc))


def create_app(settings: Settings | None = None, llm=None,
               provider: BookingProvider | None = None) -> FastAPI:
    settings = settings or Settings.load()
    options = load_options()
    provider = provider or MockBookingProvider()
    sessions = Sessions(settings.session_ttl_s)
    llm = llm or apertus.ApertusClient(settings)

    async def expiry_loop():
        while True:
            await asyncio.sleep(settings.expiry_job_interval_s)
            await run_in_threadpool(run_expiry, settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        with db.connect(settings.db_path) as conn:
            db.ensure_seeded(conn, settings.seed_path, settings.enrol_code_ttl_h)
        run_expiry(settings)
        task = asyncio.create_task(expiry_loop())
        yield
        task.cancel()

    app = FastAPI(title="Hotel Twin", lifespan=lifespan)
    app.state.settings = settings

    async def with_floor(func, *args):
        """Run blocking work, then pad to min_response_s so timings look alike (spec §10)."""
        started = time.perf_counter()
        result = await run_in_threadpool(func, *args)
        await asyncio.sleep(max(0.0, settings.min_response_s - (time.perf_counter() - started)))
        return result

    @app.get("/api/options")
    def get_options():
        return public_options(options)

    @app.post("/api/enrol/start")
    def enrol_start(body: EnrolStart):
        with db.connect(settings.db_path) as conn:
            booking_id = provider.find_enrolment(conn, body.room, body.code)
            if booking_id is None:
                return ASK_STAFF
            guests = provider.guests(conn, booking_id)
            holders = provider.code_holders(conn, booking_id, body.code)
        sid = sessions.create("enrol", booking_id=booking_id, code=body.code, guest=None, index=None,
                              holders=holders)
        return {"session_id": sid,
                "guests": [{"guest_index": i, "display_name": guests[i].display_name} for i in holders]}

    @app.post("/api/enrol/select")
    def enrol_select(body: EnrolSelect):
        session = sessions.get(body.session_id, "enrol")
        with db.connect(settings.db_path) as conn:
            guests = provider.guests(conn, session["booking_id"])
        if body.guest_index not in session["holders"] or body.guest_index >= len(guests):
            raise HTTPException(422, "unknown guest_index")
        session["guest"], session["index"] = guests[body.guest_index], body.guest_index
        return {"ok": True}

    @app.post("/api/enrol/save")
    def enrol_save(body: AvatarBody):
        session = sessions.get(body.session_id, "enrol")
        guest = session["guest"]
        if guest is None:
            raise HTTPException(409, "select a guest first")
        try:
            avatar = validate_avatar(body.avatar, options)
        except AvatarError as e:
            raise HTTPException(422, str(e)) from e
        key = build_key(guest.first_name, guest.birth_year)
        booking_id = session["booking_id"]
        with db.connect(settings.db_path) as conn:
            if (not provider.is_active(conn, booking_id)
                    or session["index"] not in provider.code_holders(conn, booking_id, session["code"])):
                return ASK_STAFF
            others = conn.execute(
                "SELECT avatar_json FROM guests WHERE key = ? AND NOT "
                "(booking_id = ? AND first_name = ? AND birth_year = ?)",
                (key, booking_id, guest.first_name, guest.birth_year)).fetchall()
            if any(avatars_match(json.loads(r["avatar_json"]), avatar, options) for r in others):
                return {"error": "already_taken"}
            room = provider.room_of(conn, booking_id)
            checkout = conn.execute("SELECT checkout_date FROM bookings WHERE id = ?",
                                    (booking_id,)).fetchone()["checkout_date"]
            conn.execute("DELETE FROM guests WHERE booking_id = ? AND first_name = ? AND birth_year = ?",
                         (booking_id, guest.first_name, guest.birth_year))
            conn.execute(
                "INSERT INTO guests (booking_id, room, first_name, birth_year, key, avatar_json, "
                "expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (booking_id, room, guest.first_name, guest.birth_year, key, json.dumps(avatar),
                 guest_expiry(checkout), db.iso(db.utcnow())))
            provider.mark_code_used(conn, booking_id, session["index"])
            db.audit(conn, "enrolled", room)
        sessions.drop(body.session_id)
        return {"ok": True}

    def lockout_start_sync(body: LockoutStart):
        try:
            key = build_key(body.first_name, body.birth_year)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        with db.connect(settings.db_path) as conn:
            if (limits.robot_locked(conn, settings.robot_max_failures, settings.robot_window_s)
                    or limits.key_locked(conn, key, settings.key_max_failures)):
                db.audit(conn, "staff_escalation")
                return STAFF
            # TODO: if several guests share a key, the puzzle shows the twin saved first.
            saved = conn.execute("SELECT avatar_json FROM guests WHERE key = ? ORDER BY id LIMIT 1",
                                 (key,)).fetchone()
            secret = db.secret(conn)
        started = {"session_id": sessions.create("lockout", key=key)}
        if settings.lockout_mode == "puzzle":
            started["puzzle"] = puzzle.build(json.loads(saved["avatar_json"]), options, secret, key) \
                if saved else puzzle.decoy(options, secret, key)
        return started

    def lockout_verify_sync(body: AvatarBody):
        session = sessions.get(body.session_id, "lockout")
        key = session["key"]
        try:
            avatar = validate_avatar(body.avatar, options)
        except AvatarError as e:
            raise HTTPException(422, str(e)) from e
        with db.connect(settings.db_path) as conn:
            if (limits.robot_locked(conn, settings.robot_max_failures, settings.robot_window_s)
                    or limits.key_locked(conn, key, settings.key_max_failures)):
                db.audit(conn, "staff_escalation")
                return STAFF
            candidates = conn.execute("SELECT booking_id, room, avatar_json FROM guests WHERE key = ?",
                                      (key,)).fetchall()
            matched = None
            for row in candidates:
                if avatars_match(json.loads(row["avatar_json"]), avatar, options):
                    matched = row
            if not candidates:
                avatars_match(DECOY, avatar, options)
            if matched is not None:
                if not provider.is_active(conn, matched["booking_id"]):
                    db.audit(conn, "staff_escalation", matched["room"])
                    return STAFF
                limits.reset_key(conn, key)
                db.audit(conn, "granted", matched["room"])
                sessions.drop(body.session_id)
                return {"result": "granted", "room": matched["room"]}
            limits.record_failure(conn, key)
            db.audit(conn, "failed")
            if (limits.key_locked(conn, key, settings.key_max_failures)
                    or limits.robot_locked(conn, settings.robot_max_failures, settings.robot_window_s)):
                db.audit(conn, "staff_escalation")
                return STAFF
        return RETRY

    @app.post("/api/lockout/start")
    async def lockout_start(body: LockoutStart):
        return await with_floor(lockout_start_sync, body)

    @app.post("/api/lockout/verify")
    async def lockout_verify(body: AvatarBody):
        return await with_floor(lockout_verify_sync, body)

    @app.post("/api/voice")
    def voice(body: VoiceBody):
        return apertus.interpret(body.transcript, body.screen, body.draft, body.language,
                                 llm=llm, options=options, settings=settings)

    @app.post("/api/pms/checkout")
    def pms_checkout(body: Checkout):
        with db.connect(settings.db_path) as conn:
            deleted = conn.execute("SELECT room FROM guests WHERE booking_id = ?",
                                   (body.booking_id,)).fetchall()
            conn.execute("DELETE FROM guests WHERE booking_id = ?", (body.booking_id,))
            provider.checkout(conn, body.booking_id)
            for row in deleted:
                db.audit(conn, "deleted", row["room"])
        return {"deleted": len(deleted)}

    @app.get("/api/tts")
    def spoken_languages():
        return {"languages": tts.languages(settings)}

    @app.post("/api/tts")
    def speak(body: Speak):
        try:
            audio = tts.synthesise(body.text, body.language, settings)
        except tts.NotConfigured as e:
            raise HTTPException(503, str(e)) from e
        except tts.TTSError as e:
            return PlainTextResponse(f"Voice service unavailable ({e})", status_code=502)
        return Response(audio, media_type="audio/mpeg")

    def admin_call(func, *args):
        try:
            with db.connect(settings.db_path) as conn:
                return func(conn, *args)
        except admin.AdminError as e:
            raise HTTPException(422, str(e)) from e
        except LookupError as e:
            raise HTTPException(404, str(e)) from e

    @app.get("/api/admin/guests")
    def admin_guests():
        return {"guests": admin_call(admin.list_people, provider, settings)}

    @app.post("/api/admin/guests")
    def admin_add(body: Person):
        return admin_call(admin.add_person, provider, settings, body.room, body.first_name,
                          body.last_name, body.birth_date)

    @app.put("/api/admin/guests/{person_id}")
    def admin_edit(person_id: int, body: Person):
        return admin_call(admin.edit_person, provider, settings, person_id, body.room, body.first_name,
                          body.last_name, body.birth_date)

    @app.delete("/api/admin/guests/{person_id}")
    def admin_delete(person_id: int):
        admin_call(admin.delete_person, person_id)
        return {"ok": True}

    @app.post("/api/admin/guests/{person_id}/reset")
    def admin_reset_person(person_id: int):
        return admin_call(admin.reset_person, provider, settings, person_id)

    @app.post("/api/admin/reset")
    def admin_reset():
        """Demo only: reseed the database and clear all sessions and try counters."""
        with db.connect(settings.db_path) as conn:
            db.reset(conn, settings.seed_path, settings.enrol_code_ttl_h)
        sessions.clear()
        return {"ok": True}

    @app.get("/avatar")
    def avatar_proxy(request: Request):
        query = request.url.query
        if len(query) > 2000:
            raise HTTPException(400, "query too long")
        try:
            png = bitmoji.fetch_png(query)
        except bitmoji.BitmojiError as e:
            return PlainTextResponse(f"Avatar service unavailable ({e})", status_code=502)
        return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=86400"})

    if settings.frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
    return app


app = create_app()
