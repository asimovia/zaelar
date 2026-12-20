"""Render a script to a library track without changing the live session's voice."""
from __future__ import annotations

import asyncio
import errno
import shutil
import subprocess
import sys
import tempfile
import wave
from contextlib import AsyncExitStack, contextmanager, nullcontext, suppress
from pathlib import Path

from config.profiles import tts_provider as provider
from library import index, paths
from nucleo.energy import meter_report
from voice import speech

from . import PRESETS

# Original, procedurally generated motifs. MIDI pitches, one note per beat.
_SCORES, _EFFECTS = PRESETS["scores"], PRESETS["effects"]
STALL_SECONDS = 40  # Provider inactivity, never the duration of a phrase or book.


def _language(lang):
    return lang.lower().partition("-")[0]


def options(lang, seat=None):
    seat = seat or provider()
    rows = speech.voices_for(seat, _language(lang))
    return {"provider": seat, "error": "" if rows else "no_voice_catalog",
            "voices": [v["voice"] for v in rows], "music": list(_SCORES), "effects": list(_EFFECTS)}


def cast_for(lines, lang, cast, music, seat=None):
    available = options(lang, seat)["voices"]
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
        return 800 * np.sin(np.pi * t) * np.random.default_rng(0).normal(size=rate)
    if name == "knock":
        pulse = np.sin(2 * np.pi * 126 * t) * np.exp(-39 * t)
        return 6000 * (pulse + np.roll(pulse, rate // 4))
    return 2600 * np.exp(-4 * t) * (np.sin(2 * np.pi * 784 * t) + np.sin(2 * np.pi * 988 * t))


class _Mix:
    """One loop plus one line effect in memory, even for book-length recordings."""

    def __init__(self, write, rate, music):
        self.output, self.rate, self.frames = write, rate, 0
        self.bed = _sound(rate, music) if music else None
        self.effect = None

    def cue(self, name):
        self.effect = _sound(self.rate, name)
        self.write(bytes(self.rate // 2), speaking=False)

    def write(self, data, speaking=True):
        import numpy as np
        samples = np.frombuffer(data, dtype="<i2").astype(float)
        if self.bed is not None:
            bed = self.bed[(self.frames + np.arange(len(samples))) % len(self.bed)]
            samples += bed * (0.42 if speaking else 1)
        if self.effect is not None:
            n = min(len(samples), len(self.effect))
            samples[:n] += self.effect[:n]
            self.effect = self.effect[n:] if n < len(self.effect) else None
        self.frames += len(samples)
        self.output(samples.clip(-32768, 32767).astype("<i2").tobytes())

    def pause(self):
        tail = len(self.effect) if self.effect is not None else 0
        self.write(bytes(2 * max(self.rate // 5, tail)), speaking=False)


async def _close(operation):
    """Cleanup has its own deadline and must not replace an external cancellation with a timeout."""
    with suppress(Exception) if isinstance(sys.exception(), asyncio.CancelledError) else nullcontext():
        async with asyncio.timeout(STALL_SECONDS):
            await operation


async def _record(tts, mix, lines, lang, assigned, seat):
    for line in lines:
        voice = assigned[line.get("speaker") or "narrator"]
        if not speech.point_tts(tts, voice, _language(lang), seat):
            raise RuntimeError("voice")
        if line.get("effect"):
            mix.cue(line["effect"])
        for text in _phrases(line["text"].strip()):
            before, stack = mix.frames, AsyncExitStack()
            try:
                async with asyncio.timeout(STALL_SECONDS) as watch:
                    stream = await stack.enter_async_context(tts.synthesize(text))
                    async for event in stream:
                        frame = event.frame
                        if frame.sample_rate != mix.rate or frame.num_channels != 1:
                            raise RuntimeError("audio_format")
                        if frame.data:
                            mix.write(frame.data)
                            watch.reschedule(asyncio.get_running_loop().time() + STALL_SECONDS)
            finally:
                await _close(stack.__aexit__(*sys.exc_info()))
            if watch.expired():
                raise TimeoutError
            if mix.frames == before:
                raise RuntimeError("empty_speech")
            meter_report.report_tts_usage(characters=len(text), provider=seat)
        mix.pause()


@contextmanager
def _output(path, rate, encoder):
    if not encoder:
        with wave.open(str(path), "wb") as wav:
            wav.setparams((1, 2, rate, 0, "NONE", ""))
            yield wav.writeframesraw
        return
    command = [encoder, "-nostdin", "-v", "error", "-xerror", "-f", "s16le", "-ar", str(rate),
               "-ac", "1", "-i", "pipe:0", "-f", "mp3", str(path)]
    with tempfile.TemporaryFile() as errors, subprocess.Popen(command, stdin=subprocess.PIPE, stderr=errors) as process:
        try:
            with process.stdin as pipe:
                yield pipe.write
        finally:
            if process.wait():
                errors.seek(0)
                if b"No space left on device" in errors.read():
                    raise OSError(errno.ENOSPC, "out_of_space")
                raise RuntimeError("encoding")


async def render(lines, lang, cast, music, title="Story", seat=None):
    """Publish only a complete file. Failed or cancelled renders leave no partial track."""
    import aiohttp

    lines = [dict(row, text=speech.sanitize(row["text"], drop_metadata=False)) for row in lines]
    seat = seat or provider()
    assigned = cast_for(lines, lang, cast, music, seat)
    encoder = shutil.which("ffmpeg")
    stem = "".join(c for c in title if c.isalnum() or c in " _-")[:48].strip() or "Story"
    with tempfile.TemporaryDirectory(dir=paths.downloads_dir(), prefix=".story-") as directory:
        path = Path(directory) / "track.part"
        async with aiohttp.ClientSession() as session:
            tts = speech.create_tts(seat, http_session=session)
            try:
                with _output(path, tts.sample_rate, encoder) as write:
                    mix = _Mix(write, tts.sample_rate, music)
                    await _record(tts, mix, lines, lang, assigned, seat)
            finally:
                await _close(tts.aclose())
        result = index.file_into_place(path, name=stem + (".mp3" if encoder else ".wav"))
        if not result["ok"]:
            if result.get("errno") == errno.ENOSPC:
                raise OSError(errno.ENOSPC, "out_of_space")
            raise RuntimeError("library")
    rel = result["rel"]
    return {"rel": rel, "src": index.stream_url(rel), "download": index.download_url(rel),
            "seconds": mix.frames / mix.rate, "cast": assigned,
            "credits": {"speech": seat, "music": music, "source": "synthesized",
                        "effects": sorted({row["effect"] for row in lines if row.get("effect")})}}
