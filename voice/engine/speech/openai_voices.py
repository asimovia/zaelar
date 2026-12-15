"""OpenAI TTS — the stand-in voice (failover, V2-889 row 10), never offered in a picker.

It has no catalogue of its own to choose from: it speaks with the GENDER of the voice chosen for the titular
provider and is told the language, so the person hears the same kind of voice when the titular is down.
"""
from __future__ import annotations

NAME = "OpenAI"   # how a picker names this provider

_BY_GENDER = {"m": "ash", "f": "coral"}


def for_language(lang: str) -> list[dict]:
    return []


def default_voice(lang: str, region: str = "") -> str:
    from . import voices as _v
    chosen = _v._picked_voice()
    gender = next((v.get("gender") for v in _v.voices_for(_v.tts_provider(), lang) if v.get("voice") == chosen), "")
    return _BY_GENDER.get(gender, _BY_GENDER["f"])


def is_aligned(voice: str, lang: str, region: str = "") -> bool:
    return True

