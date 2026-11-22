"""«Make it fullscreen» means the card his last turn acted on — not one that arrived meanwhile (demo pass 2026-09-28).

V3: he had just asked for video number 2; while it loaded, the monitor errand's sheet popped up in the background,
and «it» went to the sheet. A2 the other way round: the only thing his turn produced was the errand's sheet, and
«Minimise that» has to reach it.
"""
import pytest

from nucleo import canvas_focus as cf


@pytest.fixture(autouse=True)
def _no_leftover_focus():
    cf._reset()
    yield
    cf._reset()


def _turn(*touches):
    cf.note("transcript", "text-injected", role="user")
    for label, cid, src in touches:
        cf.note("widget", label, extra={"id": cid, "src": src})


def test_his_own_tab_echoing_the_canvas_never_counts(monkeypatch):
    cf._reset()
    _turn(("show", "agenda", "user"), ("close", "agenda", "user"))
    assert cf.last_turn_card(["agenda", "youtube"]) == ""


# ── demo pass 2026-09-28, U3 — «pause it a sec» paused the VIDEO while the music he had just asked for played ──

def test_a_suppressed_show_for_another_reason_is_no_touch():
    cf.note("transcript", "text-injected", role="user")
    cf.note("widget", "🚫 presentación suprimida", extra={"id": "musica", "src": "flash", "already_open": False})
    cf.note("transcript", "text-injected", role="user")
    assert cf.last_turn_card(["musica", "youtube"]) == ""


def _show_over_the_open_card(monkeypatch, *, strip_marker: bool = False):
    """His previous turn asks the ONE show door for the music card, already up; the refusal it emits reaches the
    focus funnel as the engine's event stream would carry it. Then his next turn: «pause it a sec»."""
    from nucleo.acts import visibility as cv
    monkeypatch.setattr(cv, "is_open", lambda wid, known=None: True)
    monkeypatch.setattr(cv, "is_minimized", lambda wid: False)
    seen = []

    def funnel(kind, label, extra=None, **_k):
        e = dict(extra or {})
        if strip_marker:
            e.pop("already_open", None)
        seen.append((label, e.get("already_open")))
        cf.note(kind, label, extra=e)
    cf.note("transcript", "text-injected", role="user")
    shown = cv.present("musica", reason="turn-order", src="turn:e_1", emit=funnel)
    cf.note("transcript", "text-injected", role="user")                # «pause it a sec»
    return shown, seen

