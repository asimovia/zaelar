"""The module the canvas loads for a contract widget: its two documents, its words, and the page's side of the frame."""
from __future__ import annotations

import json
from pathlib import Path

from widgets._host.bridge import catalog
from widgets._host.folder import part
from widgets._host.frame import HERE, documents

MOUNT = HERE / "mount.js"
_CARD = Path(__file__).with_name("card.js")
_made: dict[str, tuple] = {}


def module(folder: str) -> str:
    """The text of its `widget.js`. The documents are made once for each version of its files."""
    root = Path(folder)
    files = sorted([root / "view.js", *(root / "view").glob("*.js"), *(root / "i18n").glob("*.json"), *HERE.glob("*.*"), _CARD])
    stamp = tuple((str(p), p.stat().st_mtime_ns) for p in files)
    if folder not in _made or _made[folder][0] != stamp:
        view = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in files if p.is_relative_to(root) and p.suffix == ".js"}
        packs = catalog.packs(folder)
        words = {lang: part(p, "text") for lang, p in packs.items()}
        parts = {**documents(view), "words": words, "titles": {lang: p["name"] for lang, p in packs.items()}}
        _made[folder] = (stamp, f"const PARTS = {json.dumps(parts, ensure_ascii=False)}\n{_CARD.read_text(encoding='utf-8')}")
    return _made[folder][1]
