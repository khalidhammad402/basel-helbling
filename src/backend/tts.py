"""Robot voice through ElevenLabs (user decision 2026-12-05).

The line the robot speaks is sent to ElevenLabs, so it leaves the hotel. Audio is cached in
memory by voice and text. Without a key or a voice for the language the page falls back to
the browser voice.
"""
from __future__ import annotations

import threading

import httpx

from backend.config import Settings

URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice}"
OUTPUT_FORMAT = "mp3_44100_64"
CACHE_SIZE = 300


class TTSError(Exception):
    """ElevenLabs could not deliver audio."""


class NotConfigured(TTSError):
    """No API key, or no voice for this language."""


_cache: dict[tuple[str, str, str], bytes] = {}
_lock = threading.Lock()


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def languages(settings: Settings) -> list[str]:
    return sorted(settings.elevenlabs_voices) if settings.elevenlabs_api_key else []


def synthesise(text: str, language: str, settings: Settings, post=httpx.post) -> bytes:
    voice = settings.elevenlabs_voices.get(language)
    if not settings.elevenlabs_api_key or not voice:
        raise NotConfigured("no ElevenLabs key or voice for this language")
    cache_key = (voice, settings.elevenlabs_model, text)
    with _lock:
        if cache_key in _cache:
            return _cache[cache_key]
    try:
        r = post(URL.format(voice=voice), params={"output_format": OUTPUT_FORMAT},
                 headers={"xi-api-key": settings.elevenlabs_api_key},
                 json={"text": text, "model_id": settings.elevenlabs_model},
                 timeout=settings.tts_timeout_s)
    except httpx.HTTPError as e:
        raise TTSError(f"Could not reach ElevenLabs: {e.__class__.__name__}") from e
    if r.status_code != 200:
        raise TTSError(f"ElevenLabs returned {r.status_code}")
    if not r.headers.get("content-type", "").startswith("audio/"):
        raise TTSError("ElevenLabs returned no audio")
    with _lock:
        if len(_cache) >= CACHE_SIZE:
            _cache.pop(next(iter(_cache)))
        _cache[cache_key] = r.content
    return r.content
