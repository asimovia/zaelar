"""«Sal de pantalla completa» has an obvious object, and the model could not see it (V2-609).

Measured live, session `4a492268`, 2026-09-07:

    18:54:02  OPERADOR  Ponme el video a pantalla completa.      → fullscreen_widget → maximize ✓
    18:54:27  OPERADOR  Sal de pantalla completa.
    18:54:29  ZAELAR    Hecho.                                   ← NO tool call at all
    18:54:36  OPERADOR  Quita la pantalla completa del vídeo.    → fullscreen_widget → exits ✓

The operator's reading is the correct one: one card was at full screen and practically nothing else was
open, so the target was not ambiguous — it was *obvious*. Three things were true at once and only the
third is a real defect:

  * `maximize()` IS a proper toggle, so the second phrasing left full screen correctly. Not the bug.
  * `attention.mentions_fullscreen` correctly stopped the close-backstop from closing the whole widget
    (V2-600). Not the bug.
  * `fullscreen_widget` REQUIRED `widget_id`, described as «the widget to ENLARGE», and the sentence names
    no widget. With nothing legal to pass — inventing an id is forbidden (V2-026) — the model called
    nothing and confabulated success. The engine's own friction detector logged «data-op fantasma» in the
    same second and was in cooldown, so nobody was told.

The fix is the V2-540/V2-603 lesson once more: the canvas KNEW which card was at full screen and never said
so. A verb whose object the system can see and the model cannot is a verb the model declines to use.
"""
import re
from pathlib import Path

from tests.on_screen import show

from nucleo.acts import show_target
from widgets import brief

FRONTEND = Path(__file__).resolve().parents[4] / "frontend"


# ── the target resolves without a name ────────────────────────────────────────────────────────────────────

# ── the tool the model is offered ─────────────────────────────────────────────────────────────────────────

# ── the fact the model was never told ─────────────────────────────────────────────────────────────────────


# ── the canvas reports it, and the server keeps it ────────────────────────────────────────────────────────

def test_the_canvas_reports_which_card_is_maximized():
    """`_restore` is the maximize marker and it already rode nowhere. The report that travels on every
    `_persist()` carried `min` and not `max` — the one piece of canvas state the server could not see."""
    src = (FRONTEND / "app" / "widgets" / "desktop.js").read_text(encoding="utf-8")
    layout = src[src.index("_layout(){"):src.index("_persist(){")]
    layout = "\n".join(re.sub(r"//.*$", "", ln) for ln in layout.split("\n"))
    # either the maximize marker alone or with the browser's own full screen (4.561): `max:(r || …)?1:0`
    assert re.search(r"max\s*:\s*\(?\s*r\b[^?]*\?", layout), "el canvas no informa de cuál está a pantalla completa"


def test_the_card_at_full_screen_is_read_from_the_screens_document():
    """What is at full screen is the screen's own document (`screen_doc.canvas`, plan estado-UI N2): an instance card
    answers with its base id, like the rest; nothing maximised is nothing."""
    show("desktop:t", ["agenda", "youtube::t2"], full="youtube::t2")
    assert show_target.at_full_screen() == "youtube", "la instancia se normaliza a su id base, como el resto"
    show("desktop:t", ["youtube"])
    assert show_target.at_full_screen() == ""


# ── one decision, one door ────────────────────────────────────────────────────────────────────────────────
