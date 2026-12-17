"""Render a script to a library WAV without changing the live session's voice."""
from __future__ import annotations

import asyncio
import tempfile
import wave
from pathlib import Path

from library import index, paths
from nucleo.energy import meter_report
from voice import speech

_PROVIDER = "inworld"
# Original, procedurally generated motifs. MIDI pitches, one note per beat.
_SCORES = {"lullaby": (0.8, (60, 67, 69, 64, 62, 65, 64, 60)),
           "journey": (0.55, (57, 64, 69, 72, 67, 64, 62, 59, 60, 64, 67, 71))}
_EFFECTS = ("chime", "knock", "rain")


def _language(lang):
    return lang.lower().partition("-")[0]


def options(lang):
    rows = speech.voices_for(_PROVIDER, _language(lang))
    return {"voices": [v["voice"] for v in rows], "music": list(_SCORES), "effects": list(_EFFECTS)}


def cast_for(lines, lang, cast, music):
    available = options(lang)["voices"]
    assigned = dict(cast or {})
    if not available or any(v not in available for v in assigned.values()):
        raise ValueError("voice")
    if music and music not in _SCORES:
        raise ValueError("music")
    if not lines or any(not row["text"].strip() for row in lines):
        raise ValueError("text")
    for row in lines:
        if row.get("effect") and row["effect"] not in _EFFECTS:
            raise ValueError("effect")
        role = row.get("speaker") or "narrator"
        if role not in assigned:
            assigned[role] = next((v for v in available if v not in assigned.values()),
                                  available[len(assigned) % len(available)])
    return assigned


def _phrases(text, limit=900):
    """Bound each TTS call, preferring sentence ends and then word boundaries."""
    while len(text) > limit:
        cut = max(text.rfind(mark, 0, limit) for mark in (". ", "! ", "? ", "\n"))
        if cut < limit // 2:
            cut = text.rfind(" ", 0, limit)
        size = cut + 1 if cut > 0 else limit
        yield text[:size]
        text = text[size:]
    if text.strip():
        yield text


def _sound(rate, name):
    import numpy as np
    if name in _SCORES:
        beat, pitches = _SCORES[name]
        t = np.arange(round(rate * beat)) / rate
        envelope = np.minimum(1, t * 32) * np.exp(-3 * t) * np.minimum(1, (beat - t) * 20)
        notes = []
        for pitch in pitches:
            phase = 2 * np.pi * 440 * 2 ** ((pitch - 69) / 12) * t
            notes.append(envelope * (750 * np.sin(phase) + 360 * np.sin(phase / 2)))
        return np.concatenate(notes)
    t = np.arange(rate) / rate
    if name == "rain":
        noise = np.random.default_rng(0).normal(size=rate)
        return 800 * np.sin(np.pi * t) * noise
    if name == "knock":
        pulse = np.sin(2 * np.pi * 126 * t) * np.exp(-39 * t)
        return 6000 * (pulse + np.roll(pulse, rate // 4))
    return 2600 * np.exp(-4 * t) * (np.sin(2 * np.pi * 784 * t) + np.sin(2 * np.pi * 988 * t))


class _Mix:
    """One loop plus one line effect in memory, even for book-length recordings."""

    def __init__(self, wav, rate, music):
        self.wav, self.rate = wav, rate
        wav.setparams((1, 2, rate, 0, "NONE", ""))
        self.bed = _sound(rate, music) if music else None
        self.effect = None

    def cue(self, name):
        self.effect = _sound(self.rate, name)
        self.write(bytes(self.rate // 2), speaking=False)

    def write(self, data, speaking=True):
        import numpy as np
        samples = np.frombuffer(data, dtype="<i2").astype(float)
        if self.bed is not None:
            start = self.wav.tell()
            bed = self.bed[(start + np.arange(len(samples))) % len(self.bed)]
            samples += bed * (0.42 if speaking else 1)
        if self.effect is not None:
            n = min(len(samples), len(self.effect))
            samples[:n] += self.effect[:n]
            self.effect = self.effect[n:] if n < len(self.effect) else None
        self.wav.writeframesraw(samples.clip(-32768, 32767).astype("<i2").tobytes())

    def pause(self):
        tail = len(self.effect) if self.effect is not None else 0
        self.write(bytes(2 * max(self.rate // 5, tail)), speaking=False)


async def _record(tts, mix, lines, lang, assigned):
    for line in lines:
        voice = assigned[line.get("speaker") or "narrator"]
        if not speech.point_tts(tts, voice, _language(lang), _PROVIDER):
            raise RuntimeError("voice")
        if line.get("effect"):
            mix.cue(line["effect"])
        for text in _phrases(line["text"].strip()):
            before = mix.wav.tell()
            async with asyncio.timeout(120), tts.synthesize(text) as stream:
                async for event in stream:
                    frame = event.frame
                    if frame.sample_rate != mix.rate or frame.num_channels != 1:
                        raise RuntimeError("audio_format")
                    mix.write(frame.data)
            if mix.wav.tell() == before:
                raise RuntimeError("empty_speech")
            meter_report.report_tts_usage(characters=len(text), provider=_PROVIDER)
        mix.pause()


async def render(lines, lang, cast, music, title="Story"):
    """Publish only a complete file. Failed or cancelled renders leave no partial track."""
    import aiohttp

    lines = [dict(row, text=speech.sanitize(row["text"], drop_metadata=False)) for row in lines]
    assigned = cast_for(lines, lang, cast, music)
    stem = "".join(c for c in title if c.isalnum() or c in " _-")[:48].strip() or "Story"
    with tempfile.TemporaryDirectory(dir=paths.downloads_dir(), prefix=".story-") as directory:
        path = Path(directory) / "track.part"
        async with aiohttp.ClientSession() as session:
            tts = speech.create_tts(_PROVIDER, http_session=session)
            try:
                with wave.open(str(path), "wb") as wav:
                    mix = _Mix(wav, tts.sample_rate, music)
                    await _record(tts, mix, lines, lang, assigned)
                    seconds = wav.tell() / mix.rate
            finally:
                await tts.aclose()
        result = index.file_into_place(path, name=stem + ".wav")
        if not result["ok"]:
            raise RuntimeError("library")
    rel = result["rel"]
    return {"rel": rel, "src": index.stream_url(rel), "download": index.download_url(rel),
            "seconds": seconds, "cast": assigned,
            "credits": {"speech": _PROVIDER, "music": music, "source": "synthesized",
                        "effects": sorted({row["effect"] for row in lines if row.get("effect")})}}
