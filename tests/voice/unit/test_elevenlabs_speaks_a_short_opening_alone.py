"""INI-088 — ElevenLabs is built with v4 Turbo, fed short sentences and spoken at 24 kHz.

With the plugin's stock splitter (20-character minimum) a streamed answer was HELD until a long sentence had
built up: first audio at 0.4-1.4 s word by word, against ~0.3 s for Inworld. Its owner (the builder) declares a
6-character minimum, so «Vale.» goes out alone; and the rate of the other voices, so the failover adapter does
not resample every frame. This pins what the builder hands the plugin, with no network.
"""
from __future__ import annotations


def test_the_builder_declares_model_sentence_and_rate(monkeypatch):
    from livekit.plugins import elevenlabs as plugin
    from voice.engine.speech.tts import elevenlabs as builder

    seen = {}
    monkeypatch.setattr(plugin, "TTS", lambda **kw: seen.update(kw) or object())
    monkeypatch.setenv("ELEVENLABS_API_KEY", "placeholder")
    builder.build()

    assert seen["model"] == builder.DEFAULT_MODEL == "eleven_v4_turbo"
    assert seen["word_tokenizer"]._config.min_sentence_len == builder.MIN_SENTENCE_LEN == 6
    assert seen["encoding"] == "pcm_24000"
