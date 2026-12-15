"""Kokoro (local) voice catalogue: the language catalogue's own voices (`core/langs.py`).

Every Kokoro voice is native to one language and carries one accent, so the list a language offers is its
natives only, a region cannot narrow it, and «aligned» and «in the list» are the same question.
"""
from __future__ import annotations

NAME = "Kokoro"   # how a picker names this provider

from ..core import langs


def for_language(lang: str) -> list[dict]:
    return langs.kokoro_voices(lang or None)


def default_voice(lang: str, region: str = "") -> str:
    return langs.spec(lang or None).kokoro_default


def is_aligned(voice: str, lang: str, region: str = "") -> bool:
    return any(v["voice"] == voice for v in for_language(lang))

