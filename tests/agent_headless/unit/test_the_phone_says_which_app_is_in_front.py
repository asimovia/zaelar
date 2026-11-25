"""The phone says which app is IN FRONT, and the brain reads it (V2-903, phone UI §5a).

A phone shows one app at a time: the deck pages between them and the rest wait hidden behind. It reported only the
whole deck (`{open, dev, by}`), never which one was in front, and said nothing when he paged. So on a phone turn the
brain answered «it», «this one» or «pause» from guesses: the app the previous turn touched, or the DESKTOP's last
geometry (`canvas_layout`, one per install), and its screen line listed every app as «on screen».

Now the deck reports `front` («» on its home) on every report and on every page change, and its screen document
(`screen_doc.canvas`, the one reader of every screen since plan estado-UI N2) says it: the phone's front app is the one
at full screen, the rest are out of view; a desktop turn reads its own desk. Each case runs the two screens.

Disarms: drop the server's `front` branch or the brief's front focus → red.
"""
from __future__ import annotations

import pathlib

import pytest

from tests.on_screen import show

ROOT = pathlib.Path(__file__).resolve().parents[3]
PHONE, DESK = "mobile:p-ava", "desktop:d-ava"


@pytest.fixture
def on(monkeypatch):
    """Run the turn on a given screen (`voice.screens.current`)."""
    from voice import screens

    def _on(dev: str):
        monkeypatch.setattr(screens, "current", lambda: dev)
    return _on


# ── 1 · the deck reports its front app, and reports again when he pages ─────────────────────────────────────────
def test_the_deck_reports_the_front_app_and_every_page_change():
    deck = (ROOT / "frontend/mobile/app/shell/Deck.js").read_text()
    report = deck[deck.index("  _reportOpen() {"):deck.index("  // ── paging")]
    assert "front, dev" in report and "this.order[this.at]" in report, "the deck's report does not say which app is in front"
    goto = deck[deck.index("  _goTo(i, dir) {"):deck.index("  _paint() {")]
    assert "this._reportOpen()" in goto, "paging changes the front app and the deck says nothing"


@pytest.mark.parametrize("front,want_max,want_min", [
    ("musica", "musica", ["agenda", "youtube"]),          # an app in front, two behind
    ("", "", ["agenda", "musica", "youtube"]),            # his phone's home: nothing in front
])
def test_the_phones_document_says_its_front_app(on, front, want_max, want_min):
    from nucleo import canvas_focus, truth
    from nucleo.acts import show_target
    on(PHONE)
    show(PHONE, ["agenda", "musica", "youtube"], layout="deck", front=front)
    assert canvas_focus.phone_front() == want_max and show_target.at_full_screen() == want_max
    assert [w for w in ("agenda", "musica", "youtube") if truth.canvas_state(w) == "minimized"] == want_min


def test_a_desktop_turn_reads_its_own_desk(on):
    from nucleo import canvas_focus, truth
    from nucleo.acts import show_target
    on(DESK)
    show(DESK, ["agenda", "musica"], minimized=["musica"], full="agenda")
    show(PHONE, ["musica", "youtube"], layout="deck", front="youtube")     # the phone, meanwhile: not this turn's
    assert canvas_focus.phone_front() is None and show_target.at_full_screen() == "agenda"
    assert truth.canvas_state("musica") == "minimized" and truth.canvas_state("youtube") == "closed"
    on(PHONE)                                                               # his next turn starts on the phone
    assert canvas_focus.phone_front() == "youtube" and truth.canvas_state("agenda") == "closed"


# ── audit of e1ca0d99b: what the front app must NOT leak into, and the clients that send none ─────────────────────
def test_the_front_app_never_rides_the_cached_memory_block_nor_the_dossier():
    """P2-1: every turn on a phone changes `maximized_widget`; a cached block that printed it was a turn behind."""
    from memory._prompt import compose
    from nucleo.memory_agent import dossier
    st = {"maximized_widget": "musica", "front_reported": True, "favourite_bike": "a gravel bike"}
    sit, _crit = compose._situation(st, "Ava")
    lines = sit + dossier._state_lines(st)
    assert not any("Maximized" in ln or "Front reported" in ln for ln in lines), lines
    assert any("gravel bike" in ln for ln in sit), "the custom scalars of his state are still rendered"
