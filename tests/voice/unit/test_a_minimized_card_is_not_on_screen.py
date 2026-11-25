"""A minimized card is open on the canvas and NOT in front of him (demo pass 2026-09-28, full27 S1: «so how did the
monitors go, show me» was suppressed as «already open» over the minimized sheet, and «here they are» spoke over
nothing visible). The canvas report carries which cards are minimized; the one door lets a show through for them."""

import pytest

from nucleo.acts import visibility as cv
from tests.on_screen import show


@pytest.fixture
def state():
    show("desktop:t", ["results"], minimized=["results"])


def test_a_show_goes_through_for_a_minimized_card(state, monkeypatch):
    ev = []
    assert cv.present("results::abc-ls1", src="turn:e_1", reason="turn-order", emit=lambda k, l, extra=None: ev.append(l)) is True
    assert ev == ["show"]


def test_an_open_visible_card_is_still_not_raised_again(state):
    show("desktop:t", ["results"])
    ev = []
    assert cv.present("results", src="turn:e_1", reason="turn-order", emit=lambda k, l, extra=None: ev.append(l)) is False
