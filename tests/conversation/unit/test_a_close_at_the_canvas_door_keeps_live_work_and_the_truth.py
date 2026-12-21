"""A close at the manager's canvas door never kills live work, never claims a card that is not there, and closes every
card through the one bulk-close door (node 13.180, C5).

The class: a close is richer than «hide a card». Closing the browser cancels the tabs it is driving and closing a results
sheet orphans the errand delivering into it, so a close with live work behind it is `failed: live_work` naming the
work, and the model says it or asks; an unrelated worker never blocks it. A close of a card the canvas reported as NOT
on screen is `failed: not_on_screen` (an «all set» over nothing is a false claim); only a missing report means «not
known» and closes. `widget: "all"` is the bulk close (`bulk_close.close_all`, with the scope his words give and its
receipt said as the door's own line), and with `mode: minimize` every open card goes one step down. «Close all» keeps the
same guard: a card with live work behind it stays open (the receipt says it is still there), the result is `ok` only
when the door closed something, and an older close's receipt is never this one's.

Disarms: `test_disarm_the_live_work_guard` makes `acts._live_work` see nothing → the browser's close goes out, alone and
inside «close all».
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from nucleo.conversation_host import acts


@pytest.fixture
def doors(monkeypatch):
    from nucleo import canvas_focus
    from nucleo.acts import canvas
    from server import voice_api
    from widgets import runtime
    seen: dict = {"canvas": [], "open": []}
    manifests = {w: {"id": w} for w in ("navegador", "results", "agenda", "mapa", "timer")}
    monkeypatch.setattr(runtime, "get", lambda wid: manifests.get(str(wid)))
    monkeypatch.setattr(runtime, "catalog", lambda: list(manifests.values()))
    monkeypatch.setattr(voice_api, "open_instances", lambda: list(seen["open"]))
    monkeypatch.setattr(canvas_focus, "last_turn_card", lambda ids: "")
    monkeypatch.setattr(canvas, "apply_seq", lambda op, wid="", *, src, **kw: seen["canvas"].append((op, wid)) or 1)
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


@pytest.fixture
def his_words(monkeypatch):
    from nucleo.acts import bulk_close
    from nucleo.conversation_host import routing
    from widgets import screen_doc
    monkeypatch.setattr(routing, "said", lambda: "cierra todo")
    monkeypatch.setattr(bulk_close, "in_use", lambda opened, text="": [])
    from nucleo import circuit
    monkeypatch.setattr(circuit, "order_done", lambda seqs: {"done": "met"})
    monkeypatch.setattr(screen_doc, "open_ids", lambda: [c for c in bulk_close._open_instances() if c == "navegador"])
    monkeypatch.setattr(screen_doc, "panel_over", lambda: "")
    monkeypatch.setattr(bulk_close, "receipt", lambda closed, kept, opened=None: f"closed={closed} kept={kept}")
    bulk_close.reset()
    yield
    bulk_close.reset()


def test_every_card_goes_through_the_one_bulk_close_and_its_receipt_is_the_line(doors, his_words):
    doors["open"] = ["agenda", "timer"]
    got = _close("all")
    assert got.status == "ok" and got.data["says"] == "door" and doors["canvas"] == [("close", "")]
    assert got.data["say"] == "closed=['agenda', 'timer'] kept=[]"
    doors["canvas"].clear()
    assert _close("all", "minimize").status == "ok"
    assert doors["canvas"] == [("minimize", "agenda"), ("minimize", "timer")]
    doors["open"] = []
    assert _close("all", "minimize").data["reason"] == "nothing_open"


def test_close_all_keeps_the_card_with_live_work_and_says_it_stayed(doors, his_words, monkeypatch):
    from widgets.navegador.tasks import store
    monkeypatch.setattr(store, "active_ids", lambda: ["t7"])
    doors["open"] = ["agenda", "navegador"]
    got = _close("all")
    assert ("close", "navegador") not in doors["canvas"] and ("close", "") not in doors["canvas"], doors["canvas"]
    assert doors["canvas"] == [("close", "agenda")]
    assert got.status == "ok" and got.data["live_work"] == {"navegador": ["t7"]}
    assert got.data["say"] == "closed=['agenda'] kept=['navegador']", "the line says what stayed on screen"
    doors["canvas"].clear()
    doors["open"] = []                                      # an unknown canvas: the bare close-all would take it too
    assert _close("all").data["reason"] == "live_work" and not doors["canvas"]


def test_close_all_is_ok_only_when_the_door_closed_and_never_with_an_older_receipt(doors, his_words, monkeypatch):
    from nucleo.acts import bulk_close, canvas
    bulk_close._note(closed=["mapa"], kept=[], opened=["mapa"])        # an older close's record, not taken
    monkeypatch.setattr(canvas, "apply_seq", lambda op, wid="", *, src, **kw: None)   # the door refuses every close
    doors["open"] = ["agenda", "timer"]
    got = _close("all")
    assert got.status == "failed" and got.data["reason"] == "nothing_closed" and "say" not in got.data, got


def test_disarm_the_live_work_guard(doors, monkeypatch):
    from widgets.navegador.tasks import store
    monkeypatch.setattr(store, "active_ids", lambda: ["t7"])
    monkeypatch.setattr(acts, "_live_work", lambda cards: [])
    doors["open"] = ["navegador"]
    assert _close("navegador").status == "ok" and doors["canvas"] == [("close", "navegador")], \
        "with the guard disarmed the browser's live tab is closed — the guard is what stops it"


def test_disarm_the_live_work_guard_inside_close_all(doors, his_words, monkeypatch):
    from widgets.navegador.tasks import store
    monkeypatch.setattr(store, "active_ids", lambda: ["t7"])
    monkeypatch.setattr(acts, "_live_work", lambda cards: [])
    doors["open"] = ["agenda", "navegador"]
    _close("all")
    assert doors["canvas"] == [("close", "")], "disarmed, «close all» takes the live browser with the rest"


def test_an_empty_report_is_not_an_unknown_screen(doors, monkeypatch):
    from widgets import screen_doc
    monkeypatch.setattr(screen_doc, "open_ids", lambda: [])
    got = _close("mapa")
    assert got.status == "ok" and got.data["done"] == "met" and got.data["why"] == "not_open"
    assert not doors["canvas"]


def test_voice_uses_the_screen_after_ack_only(doors, his_words, monkeypatch):
    from nucleo import circuit
    from widgets import screen_doc
    doors["open"] = ["results::a"]
    monkeypatch.setattr(screen_doc, "open_ids", lambda: ["results::b"])
    assert _close("all").data["say"] == "closed=['results::a'] kept=['results::b']"
    monkeypatch.setattr(screen_doc, "open_ids", lambda: ["results::a"])
    assert _close("all").status == "failed"
    for state in ("started", "unmet", "unverifiable"):
        monkeypatch.setattr(circuit, "order_done", lambda seqs: {"done": state})
        got = _close("all")
        assert got.status == ("ok" if state == "started" else "failed")
        data = got.data
        assert data["done"] == state and "say" not in data and not data["closed"]
    monkeypatch.setattr(circuit, "order_done", lambda seqs: {})
    assert _close("all").data["say"] == "closed=['results::a'] kept=[]"
    monkeypatch.setattr(circuit, "order_done", lambda seqs: {"done": "met"})
    monkeypatch.setattr(screen_doc, "open_ids", lambda: None)
    assert _close("all").data["done"] == "unverifiable"
    from nucleo.acts import bulk_close
    monkeypatch.setattr(bulk_close, "confirmed", lambda last, proof: (last["closed"], "assumed"))
    assert _close("all").data["say"] == "assumed"


def test_a_panel_is_not_a_bare_screen(doors, monkeypatch):
    from widgets import screen_doc
    monkeypatch.setattr(screen_doc, "open_ids", lambda: [])
    monkeypatch.setattr(screen_doc, "panel_over", lambda: "mapa")
    _close("mapa")
    assert doors["canvas"] == [("close", "mapa")]


def test_close_with_receipt_waits_disabled(doors, monkeypatch):
    from nucleo import circuit
    from widgets import screen_doc
    monkeypatch.setattr(circuit, "receipt_waits", lambda: False)
    monkeypatch.setattr(screen_doc, "open_ids", lambda: [])
    assert "done" not in _close("mapa").data
    assert doors["canvas"] == [("close", "mapa")]
