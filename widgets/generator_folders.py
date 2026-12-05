"""widgets/generator_folders.py — the ID a widget's folder may carry: the safe form of a name, the short id cut from a
request, and the names no widget may take."""
from __future__ import annotations

import re

_RESERVED = {"generator", "server_api", "runtime", "store", "brief", "check", "_data", "__pycache__"}


def safe_id(raw: str) -> str:
    """A filesystem/catalog-safe widget id: lowercase, [a-z0-9_-], trimmed."""
    s = re.sub(r"[^a-z0-9_-]+", "-", (raw or "").strip().lower()).strip("-_")
    return s[:40]


# Filler words that must NOT enter a new widget id. Without this, deriving the id from the whole request produced
# junk ids from the instruction text itself (2026-07-15 session). Bilingual es/en. Keep the first 3 content words.
_ID_FILLER = {
    "crea", "crear", "cree", "creame", "haz", "hazme", "hacer", "genera", "generar", "generame", "monta", "montame",
    "construye", "disena", "nuevo", "nueva", "widget", "tarjeta", "app", "panel", "cuadro", "implementar", "implementa",
    "quiero", "necesito", "ponme", "dame", "un", "una", "el", "la", "los", "las", "de", "del", "que", "para", "por",
    "con", "en", "y", "o", "a", "al", "me", "mi", "su", "lo", "capacidad", "capaz", "poder", "pueda",
    "make", "create", "build", "new", "a", "an", "the", "of", "to", "for", "with", "that", "widget", "card",
}


def _concise_id(spec: str) -> str:
    """Derive a short meaningful id from the request: normalize accents, remove filler, and keep the first 3
    content words. Fall back to the raw slug if nothing remains. Avoid junk ids derived from the whole instruction."""
    import unicodedata
    n = "".join(c for c in unicodedata.normalize("NFKD", (spec or "")) if not unicodedata.combining(c)).lower()
    toks = [t for t in re.split(r"[^a-z0-9]+", n) if t and t not in _ID_FILLER and len(t) > 1]
    return safe_id("-".join(toks[:3])) or safe_id(spec)
