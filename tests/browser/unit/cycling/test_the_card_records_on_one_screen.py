"""V2-901 — the cycling card, in two halves.

In Node (the .mjs next to this file): a desktop only reflects a voice-started ride (no claim, no sensors); the phone
app claims it, reads only the sensors it has, and saving it stops them; a view the brain pushes opens that ride's
page; the ghost's arithmetic puts each earlier attempt ahead or behind him; a batch the engine did not take is kept
and sent with the next one; with «only the same kind» on, a segment's page lists the attempts of the kind in use.

In Python, read from the stylesheets: every colour is a theme token (a hex only as a `var()` fallback, save the two
neutral map chrome colours), sizes follow the CARD (container queries, no viewport units, nothing fixed).
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


def test_the_card_records_on_one_screen_and_follows_a_pushed_view():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required")
    script = Path(__file__).with_name("test_the_card_records_on_one_screen.mjs")
    r = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


_JS = Path(__file__).resolve().parents[4] / "widgets" / "cycling" / "js"


def _own_colours(css: str) -> list[str]:
    """Hex colours a stylesheet paints with on its own: every `#rgb` that is not the fallback inside a `var(…)`."""
    import re
    bare = re.sub(r"var\(\s*--[\w-]+\s*,[^()]*\)", "", css)
    return re.findall(r"#[0-9a-fA-F]{3,8}\b", bare)


def _sheets() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(_JS.glob("styles*.js"))}


def test_the_look_is_painted_with_the_themes_tokens_and_sized_by_the_card():
    """The card's stylesheets take every colour from a theme token (a hex only as a `var()` fallback, save the two
    neutral map chrome colours) and size to the CARD: a container of its own with container queries, no viewport
    units, no viewport media query, nothing fixed. (A sheet's length is the module ceiling's test, not this one's.)"""
    import re
    sheets = _sheets()
    assert {"styles.js", "styles_ride.js", "styles_pages.js"} <= set(sheets)
    allowed = {"#fff", "#333"}                           # the map's dot outline and its attribution: neutral, on tiles
    for name, css in sheets.items():
        assert not [c for c in _own_colours(css) if c not in allowed], name
        assert not re.search(r"\b\d+(?:\.\d+)?v[wh]\b|position\s*:\s*fixed|@media\s*\((?:min|max)-width", css), name
    assert "container:hbcyc/inline-size" in sheets["styles.js"].replace(" ", "")
    assert "@container hbcyc" in sheets["styles.js"] and "@container hbcyc" in sheets["styles_pages.js"]
    # disarm: the reader sees a colour of its own, and does not mistake a fallback for one
    assert _own_colours("a{color:#ff6b35} b{color:var(--hb-accent,#FF8C42)}") == ["#ff6b35"]
