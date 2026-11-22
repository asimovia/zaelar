"""A close at the manager's canvas door never kills live work, never claims a card that is not there, and closes every
card through the one bulk-close door (node 13.180, C5).

The class: a close is richer than «hide a card». Closing the browser cancels the tabs it is driving and closing a results
sheet orphans the errand delivering into it, so a close with live work behind it is `failed: live_work` naming the
work, and the model says it or asks; an unrelated worker never blocks it. A close of a card the canvas reported as NOT
on screen is `failed: not_on_screen` (an «all set» over nothing is a false claim); an empty report still means «not
known» and closes. `widget: "all"` is the bulk close (`bulk_close.close_all`, with the scope his words give and its
receipt said as the door's own line), and with `mode: minimize` every open card goes one step down.

Disarm: `test_disarm_the_live_work_guard` makes `acts_canvas.live_work` see nothing → the browser's close goes out.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from nucleo.conversation_host import acts, acts_canvas


@pytest.fixture
def doors(monkeypatch):
    from nucleo import canvas_focus
    from nucleo.acts import canvas
    from nucleo.send import turn
    from server import voice_api
    from widgets import runtime
    seen: dict = {"canvas": [], "open": []}
    manifests = {w: {"id": w} for w in ("navegador", "results", "agenda", "mapa", "timer")}
    monkeypatch.setattr(runtime, "get", lambda wid: manifests.get(str(wid)))
    monkeypatch.setattr(runtime, "catalog", lambda: list(manifests.values()))
    monkeypatch.setattr(voice_api, "open_instances", lambda: list(seen["open"]))
    monkeypatch.setattr(canvas_focus, "last_turn_card", lambda ids: "")
    monkeypatch.setattr(turn, "is_message", lambda wid, action, payload=None: False)
    monkeypatch.setattr(canvas, "apply", lambda op, wid="", *, src, **kw: seen["canvas"].append((op, wid)) or True)
    return seen


def _close(widget, mode=""):
    return acts.run("close_widget", {"widget": widget, **({"mode": mode} if mode else {})}, "x_1")


def _live(tid, sheet="", surface="lista"):
    return SimpleNamespace(task_id=tid, status="running", sheet=sheet, surface=surface)


def test_a_card_the_canvas_says_is_not_open_is_not_closed_nor_claimed(doors):
    doors["open"] = ["agenda", "timer"]
    got = _close("mapa")
    assert got.status == "failed" and got.data["reason"] == "not_on_screen" and not doors["canvas"], got


def test_an_unknown_canvas_still_closes(doors):
    assert _close("mapa").status == "ok" and doors["canvas"] == [("close", "mapa")]


def test_the_browser_driving_a_tab_is_not_closed(doors, monkeypatch):
    from widgets.navegador.tasks import store
    monkeypatch.setattr(store, "active_ids", lambda: ["t7"])
    doors["open"] = ["navegador"]
    got = _close("navegador")
    assert got.status == "failed" and got.data == {"reason": "live_work", "widget": "navegador", "tasks": ["t7"]}
    assert not doors["canvas"]
    assert _close("navegador", "minimize").status == "ok" and doors["canvas"] == [("minimize", "navegador")]


def test_an_errand_delivering_into_that_sheet_blocks_it_and_an_unrelated_one_does_not(doors, monkeypatch):
    from nucleo import dispatch
    doors["open"] = ["results::e6e498-7"]
    monkeypatch.setattr(dispatch, "_SESSIONS", {"b": _live("b", sheet="e6e498-7")})
    assert _close("results").data["reason"] == "live_work" and not doors["canvas"]
    monkeypatch.setattr(dispatch, "_SESSIONS", {"a": _live("a", surface="none"), "c": _live("c", sheet="e6e498-9")})
    assert _close("results").status == "ok" and doors["canvas"] == [("close", "results::e6e498-7")]


def test_every_card_goes_through_the_one_bulk_close_and_its_receipt_is_the_line(doors, monkeypatch):
    from nucleo.acts import bulk_close
    from nucleo.conversation_host import routing
    monkeypatch.setattr(routing, "said", lambda: "cierra todo")
    monkeypatch.setattr(bulk_close, "take_receipt", lambda: "He cerrado Agenda y Timer.")
    calls = []
    monkeypatch.setattr(bulk_close, "close_all", lambda emit, **kw: calls.append(kw) or [])
    doors["open"] = ["agenda", "timer"]
    got = _close("all")
    assert got.status == "ok" and got.data["says"] == "door" and got.data["say"] == "He cerrado Agenda y Timer."
    assert calls and calls[0]["text"] == "cierra todo" and calls[0]["src"] == "turn:x_1"
    assert _close("all", "minimize").status == "ok"
    assert doors["canvas"] == [("minimize", "agenda"), ("minimize", "timer")]
    doors["open"] = []
    assert _close("all", "minimize").data["reason"] == "nothing_open"


def test_disarm_the_live_work_guard(doors, monkeypatch):
    from widgets.navegador.tasks import store
    monkeypatch.setattr(store, "active_ids", lambda: ["t7"])
    monkeypatch.setattr(acts_canvas, "live_work", lambda cards: [])
    doors["open"] = ["navegador"]
    assert _close("navegador").status == "ok" and doors["canvas"] == [("close", "navegador")], \
        "with the guard disarmed the browser's live tab is closed — the guard is what stops it"
