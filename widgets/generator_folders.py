"""widgets/generator_folders.py — the ID a widget's folder may carry: the safe form of a name, and the names no widget
may take."""
from __future__ import annotations

import re
import unicodedata

_RESERVED = {"generator", "server_api", "runtime", "store", "brief", "check", "_data", "__pycache__"}


def safe_id(raw: str) -> str:
    """A filesystem/catalog-safe widget id: lowercase, [a-z0-9_-], trimmed. A human name in any language is
    transliterated first (its marks dropped: «navegación» → `navegacion`). A name in a script that does not come out
    Latin that way gives "" — never a cut of it: such a widget takes the id of its row (`of_row`), and its human
    name lives in its manifest."""
    s = "".join(c for c in unicodedata.normalize("NFKD", (raw or "").strip()) if not unicodedata.combining(c))
    s = s.casefold()
    if any(c.isalnum() and not c.isascii() for c in s):
        return ""
    return re.sub(r"[^a-z0-9_-]+", "-", s).strip("-_")[:40]


def of_row(uid: str) -> str:
    """The id of a widget its row builds when its name gives none: stable, and nothing of his words."""
    return safe_id(f"widget-{uid}") if safe_id(str(uid or "")) else ""
