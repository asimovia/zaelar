"""The agent's voices: which catalogue the configured TTS provider has, and which voice of it speaks.

ONE REGISTRY, provider -> catalogue module: `<provider>_voices.py` beside this file. Every module answers the same
three questions for a language and a region: `for_language(lang)` (the rows a picker offers: `{voice, label, gender,
lang, accent, native}`), `default_voice(lang, region)` (the voice when none was chosen) and `is_aligned(voice, lang,
region)` (is a voice a sound choice for that language — the question a language change asks). Where a provider's
list comes from is the module's own business (a table regenerated from the provider, a cache of its API, the local
language catalogue), and so is its curation rule. A new provider adds its module; nothing else changes. A provider
with no module has no catalogue to offer: an empty list, never another provider's.

The tables of Inworld and Cartesia are regenerated from the providers by one command
(`scripts/refresh_voice_catalogues.py`) and read from disk; ElevenLabs reads its own cache of the
provider's API (`elevenlabs_voices.py`, one fetch per process and language on a cold cache).

Selected voice: ``selected_voice(provider)`` returns the voice id the operator picked (``assistant_voice``,
written and read through ``config.settings``, or the ``ASSISTANT_VOICE`` env) **only if it belongs to that
provider's catalogue for the active language** — a voice of another provider or language never reaches a TTS;
'' and the builder uses the default. ``current_voice()`` is the voice that speaks now. A change reaches the
live session through ``live_tts.apply_voice`` (``config.settings.update`` calls it).
"""
from __future__ import annotations

import importlib
import os
from pathlib import Path

from ..core import langs
from ..core.config import SETTINGS

# engine TTS provider name -> catalogue key
_ALIAS = {"kokoro_local": "kokoro"}


def _catalog_key(provider: str) -> str:
    p = (provider or "").lower()
    return _ALIAS.get(p, p)


def tts_provider() -> str:
    """The ACTIVE TTS provider as a CATALOG key (engine ``kokoro_local`` -> ``kokoro``)."""
    return _catalog_key(SETTINGS.tts_provider) or "cartesia"


def _catalogue(provider: str | None):
    """The catalogue module of `provider` (the active one if None): `<provider>_voices.py` beside this file. None for
    a provider without one."""
    key = _catalog_key(provider) if provider else tts_provider()
    if not key.isidentifier() or not (Path(__file__).with_name(f"{key}_voices.py")).is_file():
        return None
    return importlib.import_module(f".{key}_voices", __package__)


def _lang(lang: str | None) -> str:
    return (lang or langs.current_code() or "").strip().lower()


def provider_name(provider: str | None = None) -> str:
    """How a picker names the provider: its catalogue's own `NAME` ("Inworld"), else its key."""
    cat = _catalogue(provider)
    return getattr(cat, "NAME", "") or (provider or tts_provider())


def language_label() -> str:
    """The active language as the operator chose it, in its own words: «Español (España)» (the picker's catalogue,
    `i18n/catalog.py`, at the chosen region), else the plain language."""
    from i18n import catalog
    code = _lang("")
    rows = {str(r.get("code") or "").lower(): str(r.get("native") or r.get("name") or "") for r in catalog.picker()}
    return rows.get(f"{code}-{picked_region()}".lower()) or rows.get(code) or code


def cached_sample(voice: str, text: str):
    """The picker's sample of `voice` saying `text`, if the phrase cache (`ready_word.py`) already has it; else None."""
    from . import ready_word
    return ready_word.cached_path(tts_provider(), voice, text)


async def make_sample(voice: str, text: str):
    """Synthesise that sample with a TTS of its own (never the live session's) and keep it. None if it gave nothing."""
    from . import ready_word
    return await ready_word.make(SETTINGS.tts_provider, tts_provider(), voice, text, _lang(""))


def picked_region() -> str:
    """The REGION the operator chose with their language — "ES", "419", "GB"… '' when they picked a plain
    language or an older install never had one (V2-734).

    Read through `_persisted()` like the voice, and for the same reason: the engine's frozen SETTINGS cannot
    see a value written after import, and this one is written by the very act (locking a language) whose
    effect has to be visible immediately.
    """
    r = _persisted("language_region")
    if r:
        return str(r).strip().upper()
    return os.getenv("ZAELAR_LANGUAGE_REGION", "").strip().upper()


def voices_for(provider: str | None = None, lang: str | None = None) -> list:
    """The voices a picker offers for `provider` (the active one if None) in `lang` (the active one if None)."""
    cat = _catalogue(provider)
    return cat.for_language(_lang(lang)) if cat else []


def default_voice_for(provider: str | None = None, lang: str | None = None,
                      region: str | None = None) -> str:
    """The right voice for (provider, language, region) when nothing has been chosen — the seam the language
    onboarding, the ⚙'s realignment and every TTS builder use. `region` None means the one chosen with the
    language; '' explicitly means no preference."""
    cat = _catalogue(provider)
    return cat.default_voice(_lang(lang), picked_region() if region is None else region) if cat else ""


def voice_is_aligned(provider: str | None, voice: str, lang: str | None = None,
                     region: str | None = None) -> bool:
    """Is `voice` a sound choice for `lang` under `provider`? The question a LANGUAGE CHANGE has to ask — not
    «is it in the list» (each module says why the two differ for it). A provider without a catalogue keeps
    whatever is set."""
    voice = (voice or "").strip()
    if not voice:
        return False
    cat = _catalogue(provider)
    return cat.is_aligned(voice, _lang(lang), picked_region() if region is None else region) if cat else True


def openai_default_voice(lang: str | None = None) -> str:
    """The stand-in builder's name for `default_voice_for("openai")` (`openai_voices.py` owns the rule)."""
    return default_voice_for("openai", lang)


def describe_voice(v: dict) -> str:
    """How a voice reads in the ⚙: «Eric · English (US) ♂» — the facade over the ElevenLabs catalog's own
    `describe`, so config/ never reaches into the motor's internals. A row without a language keeps its label."""
    if v.get("lang"):
        try:
            from .elevenlabs_voices import describe
            return describe(v) or v.get("label") or ""
        except Exception:  # noqa: BLE001
            pass
    return v.get("label") or ""


def _persisted(key: str) -> str:
    """One persisted knob, read through its owner (`config.settings`), which resolves the per-install file under
    the workspace. Reading `<repo>/config/settings.json` here was a second path to the same file: with
    `ZAELAR_WORKSPACE` set the writer wrote one file and the TTS read another, so no choice reached the voice."""
    try:
        from config import settings as _settings
        return str(_settings.get(key) or "").strip()
    except Exception:  # noqa: BLE001 — a voice must still build with no readable settings
        return ""


def _picked_voice() -> str:
    """The operator's chosen voice id: the persisted ``assistant_voice`` (written by the ⚙ and the menus through
    `config.settings.update`), else the ``ASSISTANT_VOICE`` env. '' when nothing is set."""
    return _persisted("assistant_voice") or os.getenv("ASSISTANT_VOICE", "").strip()


def current_voice(provider: str | None = None) -> str:
    """The voice that speaks now: the picked one if it belongs to this provider and language, else the default.
    What a picker marks as current — the same answer the TTS builder reaches."""
    return selected_voice(provider) or default_voice_for(provider)


def selected_voice(provider: str | None = None) -> str:
    """The picked voice id IF it's valid for this provider AND (for Kokoro) the ACTIVE
    language — guards against cross-provider AND cross-language poisoning (e.g. a Spanish
    voice leaking into the English pipeline). Else '' → the TTS builder uses the language default."""
    p = _catalog_key(provider) if provider else tts_provider()
    av = _picked_voice()
    if not av:
        return ""
    valid = voices_for(p)  # for kokoro this is the active language's native voices
    if any(v["voice"] == av for v in valid):
        return av
    return ""


__all__ = ["voices_for", "default_voice_for", "voice_is_aligned", "tts_provider", "selected_voice", "current_voice",
           "describe_voice", "picked_region", "provider_name", "language_label",
           "cached_sample", "make_sample"]
