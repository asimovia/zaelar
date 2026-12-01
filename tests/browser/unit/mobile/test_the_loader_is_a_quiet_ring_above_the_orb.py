"""The phone's widget loader is ONE small quiet ring above the orb, never a screen-sized spinner (INI-042 H11).

Operator feedback (2026-11-30): opening a widget on the phone showed a deformed, spinning loader that covered the whole
screen. Now a card that is still loading is transparent and lets touches through, so a widget opened over one already
open arrives on top of it; the loader (`.zm-load`) is a ~20px ring in the theme's own ink over line colours, sitting just
above the dock, centred over the orb. RENDERED at 375px (a small phone) and at 393px, with the real stylesheets.
"""
from __future__ import annotations

import pytest

from tests.browser.unit.mobile.phone_page import open_phone

SETUP = """
  const stage = document.createElement('div'); stage.id = 'zm-deck-wrap'; document.body.append(stage);
  const { Deck } = await import('/frontend/mobile/app/shell/Deck.js?v=5');
  window.__deck = new Deck(stage);
  const { MOBILE_SURFACES } = await import('/frontend/mobile/app/shell/mobile-surfaces.js?v=4');
  for (const id of ['dock']) document.body.append(MOBILE_SURFACES.find(s => s.id === id).comp());
  const w = window.__deck._buildCard('clock', 'clock', '');   // a card whose widget has not arrived yet
  await new Promise(r => setTimeout(r, 400));
  window.__w = w;
"""

MEASURE = """() => {
  const w = window.__w, ring = w.card.querySelector('.zm-load');
  const r = ring.getBoundingClientRect(), cs = getComputedStyle(ring), card = getComputedStyle(w.card);
  const dock = document.querySelector('.zm-dock').getBoundingClientRect();
  return {w: r.width, h: r.height, cx: r.left + r.width / 2, bottom: r.bottom, dockTop: dock.top, vw: innerWidth,
          anim: cs.animationName, border: cs.borderTopColor, bg: card.backgroundColor, pe: card.pointerEvents,
          head: getComputedStyle(w.card.querySelector('.zm-head')).visibility}; }"""


@pytest.mark.parametrize("width", [375, 393])
def test_the_loader_is_a_small_ring_above_the_dock(width):
    with open_phone(SETUP, width=width) as pg:
        g = pg.evaluate(MEASURE)
    assert g["w"] <= 30 and g["h"] <= 30, f"a quiet ring, not a screen-sized spinner: {g}"
    assert abs(g["cx"] - g["vw"] / 2) <= 1, f"centred over the orb: {g}"
    assert g["dockTop"] - g["bottom"] >= 0 and g["dockTop"] - g["bottom"] <= 30, f"just above the dock: {g}"
    assert g["anim"] == "zmspin"
    assert g["bg"] == "rgba(0, 0, 0, 0)" and g["pe"] == "none" and g["head"] == "hidden", \
        f"a loading card is transparent, lets touches through and shows no half header: {g}"


def test_the_ring_follows_the_theme_ink():
    with open_phone(SETUP) as pg:
        a = pg.evaluate("() => getComputedStyle(window.__w.card.querySelector('.zm-load')).borderTopColor")
        pg.evaluate("() => document.documentElement.style.setProperty('--hb-ink', '#112233')")
        b = pg.evaluate("() => getComputedStyle(window.__w.card.querySelector('.zm-load')).borderTopColor")
    assert a != b, "the ring takes the theme's ink, so it reads on a black background and on a light one"
