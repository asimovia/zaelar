"""The assistant's NAME as the attention gate hears it, normalized (V2-665): the words that count as his name.

Its readers compare a word against it (`circuit/spec_names.py`, `workers/spoken_delivery.py`), so both sides go through
the same mechanical normalization — lowercase, accents, punctuation, whitespace — and nothing else: no stemming and no
word list (an utterance is never UNDERSTOOD here).
"""
from __future__ import annotations

import re
import unicodedata

# Punctuation that STT/typing sprinkles onto an otherwise identical word, removed anywhere in the phrase.
_PUNCT_RE = re.compile(r"[.,;:!?¡¿…\"'«»()\[\]]+")
_WS_RE = re.compile(r"\s+")


def _norm(text: str) -> str:
    """Canonical form: lowercase, accent strip, punctuation strip, whitespace collapse. Deterministic, never raises."""
    t = (text or "").strip().lower()
    if not t:
        return ""
    t = unicodedata.normalize("NFD", t)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    t = _PUNCT_RE.sub(" ", t)
    return _WS_RE.sub(" ", t).strip()


def assistant_names() -> tuple[str, ...]:
    """Every word that counts as HIS NAME, normalized — the wake words the attention gate actually uses.

    ⚠️ Measured while building V2-665 and it is a defect OLDER than this batch: both callers of
    `is_presence_check` read `config.settings.get("assistant_name")`, and **that key is never written**.
    A rename lands in MEMORY state (`memory.state()["assistant_name"]`) and is pushed into `voice.attention`
    by `memory_cache`; the settings file has held `None` the whole time. So the vocative strip that lets
    «Johnny, ¿sigues ahí?» be recognised has been dead for a renamed assistant since V2-640 shipped, and the
    summons check would have been born dead the same way. One source now, and it is the one the gate itself
    consults — anything else is a second opinion that drifts.
    """
    try:
        from voice import attention
        ws = tuple(n for n in (_norm(w) for w in attention.wakewords()) if n)
        if ws:
            return ws
    except Exception:  # noqa: BLE001 — the probe may run with no voice engine at all
        pass
    return ("zaelar",)
