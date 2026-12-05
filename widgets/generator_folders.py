"""widgets/generator_folders.py — the ID a widget's folder may carry: the safe form of a name, and the names no widget
may take."""
from __future__ import annotations

import re

_RESERVED = {"generator", "server_api", "runtime", "store", "brief", "check", "_data", "__pycache__"}


def safe_id(raw: str) -> str:
    """A filesystem/catalog-safe widget id: lowercase, [a-z0-9_-], trimmed."""
    s = re.sub(r"[^a-z0-9_-]+", "-", (raw or "").strip().lower()).strip("-_")
    return s[:40]
