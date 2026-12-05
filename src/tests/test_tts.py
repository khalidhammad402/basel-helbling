"""Robot voice through ElevenLabs (user decision 2026-12-05). No test calls the real service."""
from __future__ import annotations

import httpx
import pytest

from backend import tts
from backend.config import Settings

VOICES = {"en": "voice-en", "de": "voice-de"}


@pytest.fixture(autouse=True)
def empty_cache():
    tts.clear_cache()


def settings(**changes) -> Settings:
    return Settings(elevenlabs_api_key="test-key", elevenlabs_voices=dict(VOICES), **changes)


class FakePost:
    def __init__(self, status=200, content=b"ID3 audio", ctype="audio/mpeg", error=None):
        self.calls, self.status, self.content, self.ctype, self.error = [], status, content, ctype, error

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise self.error
        return httpx.Response(self.status, content=self.content, headers={"content-type": self.ctype})


def test_speech_uses_the_voice_of_the_language():
    post = FakePost()
    assert tts.synthesise("Guten Tag", "de", settings(), post=post) == b"ID3 audio"
    url, sent = post.calls[0]
    assert url.endswith("/text-to-speech/voice-de")
    assert sent["headers"]["xi-api-key"] == "test-key"
    assert sent["json"] == {"text": "Guten Tag", "model_id": "eleven_flash_v2_5"}


def test_same_line_is_fetched_once():
    post = FakePost()
    for _ in range(3):
        tts.synthesise("Hello", "en", settings(), post=post)
    tts.synthesise("Hello", "de", settings(), post=post)
    assert len(post.calls) == 2


@pytest.mark.parametrize("config", [Settings(), Settings(elevenlabs_api_key="k"),
                                    Settings(elevenlabs_api_key="k", elevenlabs_voices={"en": "v"})])
def test_missing_key_or_voice_is_not_configured(config):
    with pytest.raises(tts.NotConfigured):
        tts.synthesise("Bonjour", "fr", config, post=FakePost())


@pytest.mark.parametrize("post", [FakePost(status=401), FakePost(ctype="application/json"),
                                  FakePost(error=httpx.ConnectError("down"))])
def test_upstream_problem_raises_without_caching(post):
    with pytest.raises(tts.TTSError):
        tts.synthesise("Hello", "en", settings(), post=post)
    assert tts.synthesise("Hello", "en", settings(), post=FakePost()) == b"ID3 audio"


def test_error_text_never_contains_the_key():
    post = FakePost(error=httpx.ConnectError("failed with test-key"))
    with pytest.raises(tts.TTSError) as caught:
        tts.synthesise("Hello", "en", settings(), post=post)
    assert "test-key" not in str(caught.value)


def test_settings_read_key_and_voices_from_the_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text("ELEVENLABS_API_KEY=abc\nELEVENLABS_VOICE_DE=v-de\nELEVENLABS_VOICE_IT=v-it\n", encoding="utf-8")
    loaded = Settings.load(env)
    assert loaded.elevenlabs_api_key == "abc"
    assert {lang: loaded.elevenlabs_voices[lang] for lang in ("de", "it")} == {"de": "v-de", "it": "v-it"}
    assert "abc" not in repr(loaded)


def test_route_returns_audio(make_client, monkeypatch):
    monkeypatch.setattr(tts, "synthesise", lambda text, language, settings: b"ID3 " + text.encode())
    r = make_client().post("/api/tts", json={"text": "Hello", "language": "en"})
    assert (r.status_code, r.headers["content-type"], r.content) == (200, "audio/mpeg", b"ID3 Hello")


def test_route_is_503_without_a_key_and_502_when_the_service_fails(make_client, monkeypatch):
    client = make_client()
    assert client.post("/api/tts", json={"text": "Hello", "language": "en"}).status_code == 503

    def failing(text, language, settings):
        raise tts.TTSError("ElevenLabs returned 500")

    monkeypatch.setattr(tts, "synthesise", failing)
    assert client.post("/api/tts", json={"text": "Hello", "language": "en"}).status_code == 502


def test_page_can_ask_which_languages_have_a_voice(make_client):
    assert make_client().get("/api/tts").json() == {"languages": []}
    ready = make_client(elevenlabs_api_key="k", elevenlabs_voices={"fr": "v1", "de": "v2"})
    assert ready.get("/api/tts").json() == {"languages": ["de", "fr"]}
    assert make_client(elevenlabs_voices={"fr": "v1"}).get("/api/tts").json() == {"languages": []}


@pytest.mark.parametrize("body", [{"text": "", "language": "en"}, {"text": "x" * 401, "language": "en"},
                                  {"text": "Hello", "language": "xx"}])
def test_route_rejects_empty_long_or_unknown_language(make_client, body):
    assert make_client().post("/api/tts", json=body).status_code == 422
