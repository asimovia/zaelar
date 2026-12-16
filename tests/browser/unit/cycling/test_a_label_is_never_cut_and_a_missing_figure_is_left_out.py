"""The cycling widget never cuts a word and never paints a figure it has not got (V2-961 P8, items E and G).

Class E: a text cut with «…» because its slot was sized by a count (four equal columns, a fixed height), not by its
words — on a phone the tabs read «Seg…», the bike chip «Bici de ca…». The rule now: one shared rule wraps any text that
does not fit (`overflow-wrap:break-word` on `.hb-cycling`), and a row of words lets each item take its word's width and
goes on to a second line (`flex-wrap`), so no stylesheet of the widget cuts with an ellipsis.

Class G: a figure the ride or segment has not got painted as a dash («Inicio — · Fin —», «PR –»). The rule now: the
widget has no dash placeholder; a missing value is left out (a cell, a part of a line) or said in words."""
from __future__ import annotations

import re
from pathlib import Path

JS = Path(__file__).resolve().parents[4] / "widgets" / "cycling" / "js"
_CUT = re.compile(r"\{[^{}]*text-overflow\s*:\s*ellipsis")            # inside a rule, not a comment naming it
_DASH = re.compile(r"""(?<!\+\s)(["'`])\s*[—–-]\s*\1(?!\s*\+)|\bexport\s+const\s+dash\b|\bdash\s*[,}]""")  # a range joins two


def _sources() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in JS.glob("*.js")}


def _hits(texts: dict[str, str], rx: re.Pattern) -> list[str]:
    return sorted(name for name, t in texts.items() if rx.search(t))


def test_no_cycling_stylesheet_cuts_a_label():
    assert not _hits(_sources(), _CUT), "let it wrap (or the row wrap) instead: " + ", ".join(_hits(_sources(), _CUT))


def test_no_cycling_script_paints_a_dash_for_a_missing_figure():
    assert not _hits(_sources(), _DASH), "leave the figure out or say it in words: " + ", ".join(_hits(_sources(), _DASH))


def test_disarm_a_cut_and_a_dash_are_seen():
    assert _hits({"s.js": ".hb-cycling .x{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"}, _CUT) == ["s.js"]
    assert _hits({"a.js": 'v == null ? "—" : fmt(v)'}, _DASH) == ["a.js"]
    assert _hits({"b.js": 'export const dash = "x";'}, _DASH) == ["b.js"]
    assert _hits({"c.js": 'import { tt, dash, fmtSec } from "./util.js";'}, _DASH) == ["c.js"]
    assert not _hits({"d.js": 'z.min + "–" + z.max'}, _DASH)              # a range is not a placeholder
