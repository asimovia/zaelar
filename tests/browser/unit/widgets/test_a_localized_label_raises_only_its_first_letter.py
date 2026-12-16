"""A label in the person's language raises only its first letter (V2-961 P8). `text-transform:capitalize` raises
EVERY word — an English convention, wrong in the languages this ships in («15 De Diciembre De 2026»). Class: a
localized date or label capitalized word by word. The guard reads every widget's script and stylesheet."""
from __future__ import annotations

import re
from pathlib import Path

WIDGETS = Path(__file__).resolve().parents[4] / "widgets"
_CAP = re.compile(r"\{[^{}]*text-transform\s*:\s*capitalize")   # inside a rule, not a comment naming it


def _hits(texts: dict[str, str]) -> list[str]:
    return sorted(name for name, t in texts.items() if _CAP.search(t))


def _sources() -> dict[str, str]:
    return {str(p.relative_to(WIDGETS)): p.read_text(encoding="utf-8", errors="ignore")
            for p in WIDGETS.rglob("*") if p.suffix in (".js", ".css") and "_data" not in p.parts}


def test_no_widget_capitalizes_every_word():
    assert not _hits(_sources()), "use ::first-letter{text-transform:uppercase} on a block: " + ", ".join(_hits(_sources()))


def test_disarm_a_capitalized_label_is_seen():
    assert _hits({"x.js": ".a .date{text-transform: capitalize}"}) == ["x.js"]
