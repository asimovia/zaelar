"""The voice picker's ▶ (`POST /api/test-voice`): a fixed short phrase in the chosen voice, synthesised ONCE per
provider·voice·phrase and served from the disk cache ever after (the one phrase cache, `speech/ready_word.py`); a
miss is capped per device and reports its characters through the metering hook; the sample is made by a TTS of its
own, never the live session's, so it is never inside a voice turn. Before: a 501 that said «not available yet».

No network, no audio: the provider plugin is a fake that yields frames, the cache lives in a temp folder.
"""
from __future__ import annotations

import wave

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


class _Frame:
    def __init__(self):
        self.data, self.sample_rate, self.num_channels = b"\x01\x00" * 240, 24000, 1


class _Ev:
    frame = _Frame()


class _Stream:
    def __init__(self, text):
        self.text = text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def __aiter__(self):
        async def gen():
            yield _Ev()
        return gen()


class _FakeTTS:
    made: list = []

    def __init__(self, **kw):
        self.kw, self.voice, self.said = kw, None, []
        _FakeTTS.made.append(self)

    def update_options(self, *, voice=None, language=None):
        self.voice = voice

    def synthesize(self, text):
        self.said.append((self.voice, text))
        return _Stream(text)

    async def aclose(self):
        pass


@pytest.fixture()
def app(monkeypatch, tmp_path):
    from voice.engine.speech import live_tts, ready_word, voices
    from voice.engine.speech import tts as tts_pkg
    from nucleo.energy import meter_report
    from server import voice_api
    _FakeTTS.made = []
    rows = [{"voice": f"v{i}", "label": f"V{i}", "gender": "f"} for i in range(20)]
    monkeypatch.setattr(voices, "voices_for", lambda p=None, lang=None: rows)
    monkeypatch.setattr(voices, "tts_provider", lambda: "inworld")
    monkeypatch.setattr(ready_word, "cache_dir", lambda: tmp_path)
    monkeypatch.setattr(tts_pkg.registry, "create", lambda name, **kw: _FakeTTS(name=name, **kw))
    billed: list = []
    monkeypatch.setattr(meter_report, "report_tts_usage", lambda **kw: billed.append(kw))
    voice_api._previews.clear()
    live = _FakeTTS()
    live_tts.attach(live, "inworld")
    a = FastAPI()
    a.include_router(voice_api.router)
    yield TestClient(a), billed, live, tmp_path
    live_tts.detach(live)


def test_a_sample_is_synthesised_once_then_served_from_the_cache(app):
    client, billed, live, tmp = app
    r = client.post("/api/test-voice", json={"voice": "v3", "dev": "phone:a"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav", r.text
    made = [t for t in _FakeTTS.made if t is not live]
    assert len(made) == 1 and made[0].said and made[0].said[0][0] == "v3", "the sample is the chosen voice"
    assert "http_session" in made[0].kw, "a sample's TTS brings its own HTTP session (no voice job here)"
    assert len(billed) == 1 and billed[0]["provider"] == "inworld" and billed[0]["characters"] > 0
    with wave.open(str(next(tmp.glob("*.wav"))), "rb") as w:
        assert w.getframerate() == 24000
    r2 = client.post("/api/test-voice", json={"voice": "v3", "dev": "phone:a"})
    assert r2.status_code == 200 and r2.content == r.content
    assert len([t for t in _FakeTTS.made if t is not live]) == 1, "a cached sample is never synthesised again"
    assert len(billed) == 1, "a cached sample costs nothing"


def test_misses_are_capped_per_device_and_the_cache_still_serves(app):
    from server import voice_api
    client, billed, _, _ = app
    for i in range(voice_api.PREVIEW_CAP):
        assert client.post("/api/test-voice", json={"voice": f"v{i}", "dev": "phone:a"}).status_code == 200
    assert client.post("/api/test-voice", json={"voice": "v19", "dev": "phone:a"}).status_code == 429
    assert client.post("/api/test-voice", json={"voice": "v0", "dev": "phone:a"}).status_code == 200, "cached"
    assert client.post("/api/test-voice", json={"voice": "v19", "dev": "desk:b"}).status_code == 200, "another device"
    assert len(billed) == voice_api.PREVIEW_CAP + 1


def test_the_live_voice_is_never_touched(app):
    client, _, live, _ = app
    client.post("/api/test-voice", json={"voice": "v5", "dev": "phone:a"})
    assert live.voice is None and not live.said, "the preview used the live session's TTS"


def test_a_voice_the_provider_does_not_offer_is_refused(app):
    client, billed, _, _ = app
    assert client.post("/api/test-voice", json={"voice": "nope", "dev": "phone:a"}).status_code == 404
    assert not billed
