"""voice/engine/speech/ready_word.py — the one short word the voice plays when it is ready to be spoken to.

The mic used to be open from the first frame while the ears and mouth were still starting: what he said in that gap
was lost and nothing told him when the gap was over. The session now raises ONE readiness signal (`FirstAir.lift`, the
`ready` of the boot channel); at that instant this word sounds, so he knows he can start.

* The words are a POOL per language (`LangSpec.ready_words`), one picked at random and never the previous one twice in
  a row. A language with no pool plays none.
* It is not a turn: it never enters the conversation history (`add_to_chat_ctx=False`), is not the first-run
  presentation, and the manager never sees it as a line of its own.
* It costs ~0 ms when the audio is cached. The frames are synthesised once per (provider, voice, text) and kept on
  disk; a miss speaks the word through the TTS that is already warm and fills the cache for the next start.

This cache is the engine's ONE store of short fixed phrases: the voice picker's ▶ sample is kept here too (`make`).
"""
from __future__ import annotations

import hashlib
import random
import wave
from pathlib import Path

from loguru import logger

from ..core.config import SETTINGS

_last: dict = {"word": ""}


def cache_dir() -> Path:
    return SETTINGS.log_dir.parent / "ready_words"


def pick(words, last: str = "") -> str:
    """One word of the pool at random, never `last` again unless it is the only one."""
    pool = [w for w in (str(x).strip() for x in (words or ())) if w]
    if not pool:
        return ""
    fresh = [w for w in pool if w != last] or pool
    return random.choice(fresh)


def _key(provider: str, voice: str, word: str) -> str:
    return hashlib.sha1(f"{provider}|{voice}|{word}".encode("utf-8")).hexdigest()[:24]


def _path(provider: str, voice: str, word: str) -> Path:
    return cache_dir() / f"{_key(provider, voice, word)}.wav"


def cached(provider: str, voice: str, word: str):
    """The cached frames of this word as one `rtc.AudioFrame`, or None."""
    p = _path(provider, voice, word)
    try:
        if not p.is_file():
            return None
        from livekit import rtc
        with wave.open(str(p), "rb") as w:
            data = w.readframes(w.getnframes())
            return rtc.AudioFrame(data=data, sample_rate=w.getframerate(), num_channels=w.getnchannels(),
                                  samples_per_channel=w.getnframes())
    except Exception:  # noqa: BLE001 — a bad cache file is a miss
        logger.debug("ready word: cache unreadable", exc_info=True)
        return None


async def store(tts, provider: str, voice: str, word: str) -> bool:
    """Synthesise `word` once and keep it. False when the TTS gave nothing."""
    try:
        chunks, rate, ch = [], 0, 1
        async with tts.synthesize(word) as stream:
            async for ev in stream:
                f = ev.frame
                chunks.append(bytes(f.data))
                rate, ch = f.sample_rate, f.num_channels
        if not chunks or not rate:
            return False
        p = _path(provider, voice, word)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        with wave.open(str(tmp), "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(b"".join(chunks))
        tmp.replace(p)
        return True
    except Exception:  # noqa: BLE001 — the cache is an optimisation; the word was spoken live anyway
        logger.debug("ready word: could not cache %r", word, exc_info=True)
        return False


def cached_path(provider: str, voice: str, text: str) -> Path | None:
    """The cached file of this phrase, or None."""
    p = _path(provider, voice, text)
    return p if p.is_file() else None


async def make(engine: str, provider: str, voice: str, text: str, lang: str = "") -> Path | None:
    """Synthesise `text` in `voice` with a TTS of its OWN (`engine`, the registry's name; its own HTTP session, as
    no voice job lends one) and keep it. Never the live session's TTS, so never inside a voice turn. None if it gave
    nothing."""
    import aiohttp
    from . import live_tts
    from .tts import registry
    async with aiohttp.ClientSession() as http:
        tts = registry.create(engine, http_session=http)
        try:
            ok = live_tts.point(tts, voice, lang, provider) and await store(tts, provider, voice, text)
        finally:
            close = getattr(tts, "aclose", None)
            if close:
                await close()
    return cached_path(provider, voice, text) if ok else None


async def _one_frame(frame):
    yield frame


async def play(session, tts, words, provider: str, voice: str) -> dict:
    """Play one ready word on `session`. Returns what happened, for the log: {word, source: cache|live|none}."""
    word = pick(words, _last["word"])
    if not word:
        return {"word": "", "source": "none"}
    _last["word"] = word
    frame = cached(provider, voice, word)
    try:
        if frame is not None:
            session.say(word, audio=_one_frame(frame), allow_interruptions=False, add_to_chat_ctx=False)
            return {"word": word, "source": "cache"}
        session.say(word, allow_interruptions=False, add_to_chat_ctx=False)
        return {"word": word, "source": "live", "fill": word}
    except Exception:  # noqa: BLE001 — a word that cannot sound never blocks the session
        logger.debug("ready word: could not play", exc_info=True)
        return {"word": word, "source": "none"}
