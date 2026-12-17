"""Stories mixes the actual cast into one library file. No network or speakers."""
import asyncio
import wave
from types import SimpleNamespace

import pytest

from library import index, paths
from nucleo.energy import meter_report
from voice.engine.speech.tts import registry
from widgets.stories import audio


class Speech:
    sample_rate = 16000

    def __init__(self):
        self.calls = []
        self.closed = False

    def update_options(self, *, voice, language):
        self.voice, self.language = voice, language

    def synthesize(self, text):
        self.calls.append((self.voice, self.language, text))
        return self

    async def __aenter__(self):
        return self

    async def __aiter__(self):
        if self.calls[-1][-1] != "empty":
            frame = SimpleNamespace(sample_rate=self.sample_rate, num_channels=1, data=bytes(3200))
            yield SimpleNamespace(frame=frame)

    async def __aexit__(self, *args):
        return False

    async def aclose(self):
        self.closed = True


@pytest.fixture
def studio(tmp_path, monkeypatch):
    synth, usage = Speech(), []
    monkeypatch.setattr(audio.shutil, "which", lambda name: None)
    monkeypatch.setenv("ZAELAR_TTS", "inworld")
    monkeypatch.setattr(paths, "root", lambda: tmp_path)
    monkeypatch.setattr(registry, "create", lambda name, http_session: synth)
    monkeypatch.setattr(meter_report, "report_tts_usage", lambda **kw: usage.append(kw))
    return synth, usage


def test_cast_mix_and_shelf(studio):
    synth, usage = studio
    a, b = audio.options("es")["voices"][:2]
    lines = [{"text": "One"}, {"speaker": "guest", "text": "Two", "effect": "chime"}]
    track = asyncio.run(audio.render(lines, "es-ES", {"guest": a}, "journey", "../Test"))
    assert synth.closed and synth.calls == [(b, "es", "One"), (a, "es", "Two")]
    assert usage == [{"provider": "inworld", "characters": 3}] * 2
    rel = track["rel"]
    assert track["src"] == index.stream_url(rel) and track["download"] == index.download_url(rel)
    assert index.entry_for(rel)["kind"] == "audio"
    with wave.open(str(paths.resolve(rel))) as wav:
        assert wav.getframerate() == synth.sample_rate
        assert wav.getnframes() >= 3200 and any(wav.readframes(wav.getnframes()))


def test_no_partial_exports_or_invalid_cast(studio, tmp_path):
    synth, _ = studio
    with pytest.raises(ValueError):
        asyncio.run(audio.render([{"text": "One"}], "en", {"narrator": "invalid"}, ""))
    assert not synth.calls
    with pytest.raises(RuntimeError):
        asyncio.run(audio.render([{"text": "One"}, {"text": "empty"}], "en", {}, ""))
    assert synth.closed and not any(p.is_file() for p in tmp_path.rglob("*"))


@pytest.mark.parametrize("music,effect", [("lullaby", ""), ("", "knock"), ("", "rain")])
def test_each_layer_survives_without_the_other(studio, music, effect):
    synth, _ = studio
    paragraph = "A book about stars. " * 120
    track = asyncio.run(audio.render([{"text": paragraph, "effect": effect}], "en", {}, music))
    phrases = [call[-1] for call in synth.calls]
    assert len(phrases) > 1 and "".join(phrases) == paragraph.strip()
    with wave.open(str(paths.resolve(track["rel"]))) as wav:
        assert any(wav.readframes(wav.getnframes()))


def test_cast_from_book_is_stable_when_a_chapter_reverses_the_roles(studio):
    synth, _ = studio
    lines = [{"speaker": "sky", "text": "Blue"}, {"speaker": "sea", "text": "Green"}]
    cast = audio.cast_for(lines, "en", {}, "")
    assert cast["sky"] != cast["sea"]
    asyncio.run(audio.render(lines[::-1], "en", cast, ""))
    assert [c[0] for c in synth.calls] == [cast["sea"], cast["sky"]]


def test_installed_inworld_plugin_accepts_the_cast_without_sending_prose(monkeypatch):
    import aiohttp
    from voice import speech

    monkeypatch.setenv("INWORLD_API_KEY", "unused-offline-test")
    async def open_plugin():
        async with aiohttp.ClientSession() as session:
            plugin = speech.create_tts("inworld", http_session=session)
            try:
                voices = audio.options("es")["voices"]
                assert len(voices) > 1
                for voice in voices[:2]:
                    assert speech.point_tts(plugin, voice, "es", "inworld")
                assert plugin.sample_rate > 0
            finally:
                await plugin.aclose()
    asyncio.run(open_plugin())


def test_configured_seat_owns_catalog_synthesis_and_meter(studio, monkeypatch):
    from voice import speech
    monkeypatch.setenv("ZAELAR_TTS", "cartesia")
    synth, usage = studio
    voices = audio.options("es")["voices"]
    assert voices and voices == [v["voice"] for v in speech.voices_for("cartesia", "es")]
    track = asyncio.run(audio.render([dict(text="Sea")], "es", {}, ""))
    assert synth.calls == [(voices[0], "es", "Sea")]
    assert track["credits"]["speech"] == "cartesia"
    assert usage == [dict(characters=3, provider="cartesia")]
