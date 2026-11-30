"""The host's re-read of an act, NOW (`HostTools.attest`, node 13.201, V2-950 A4).

A line that waited asks, right before it is said, whether each fact it asserts still stands. The host keeps the end
state each reservation's act opened (`acts._kept`, filled by the widget door) and reads it where it lives, without
waiting: `met`, `unmet`, `relieved` when a later order of his in another turn changed it (`circuit.relieved`), or
None when nothing can be read now — never a verdict guessed. Over each CLASS of end state: a card's field, a row of a
collection, a canvas, and a screen's report. Invented people.

Disarms: `attest` that answers without reading → the reading that moved stays `met` (red); the widget door without
`acts._kept` → nothing to read after its act (red).
"""
from __future__ import annotations

import time

import pytest

from conversation.ports import RELIEVED
from memory import db as memdb
from nucleo.circuit import served_writes, spec, verify
from nucleo.conversation_host import acts
from nucleo.conversation_host.acts import HostTools


@pytest.fixture(autouse=True)
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    memdb.reset_db(); memdb.get_db(); spec.reset(); served_writes.reset(); acts._ENDS.clear()
    yield
    spec.reset(); served_writes.reset(); acts._ENDS.clear(); memdb.reset_db()


def _kept(clause: dict, widget: str = "probe", action: str = "set") -> str:
    e = spec.open(clause, text="w1", widget=widget, action=action, trace="T1", now=time.time() - 1)
    assert e is not None
    acts._kept("eff_1", e)
    return "eff_1"


def test_nothing_kept_for_that_reservation_reads_nothing():
    assert HostTools().attest("eff_unknown") is None


def test_a_field_reads_as_it_is_now(monkeypatch):
    now = {"v": "Ixora"}
    monkeypatch.setattr(verify, "current_value", lambda clause: now["v"])
    eid = _kept({"widget": "probe", "field": "here.title", "is": "Ixora"})
    assert HostTools().attest(eid) == "met"
    now["v"] = "Quillon"
    assert HostTools().attest(eid) == "unmet"


def test_a_row_of_a_collection_reads_as_it_is_now(monkeypatch):
    from nucleo.circuit import baseline
    from widgets import rows
    found = {"rows": [{"id": "r1"}]}
    monkeypatch.setattr(rows, "declared", lambda wid: {"items": {}})
    monkeypatch.setattr(baseline, "hits", lambda clause, wid, coll: found["rows"])
    eid = _kept({"widget": "probe", "collection": "items", "expect": "present"})
    assert HostTools().attest(eid) == "met"
    found["rows"] = []
    assert HostTools().attest(eid) == "unmet"


def test_a_canvas_reads_as_it_is_now(monkeypatch):
    from nucleo import truth
    state = {"s": "visible"}
    monkeypatch.setattr(truth, "canvas_state", lambda wid: state["s"])
    eid = _kept({"canvas": "probe", "expect": "visible"})
    assert HostTools().attest(eid) == "met"
    state["s"] = "closed"
    assert HostTools().attest(eid) == "unmet"


def test_a_screens_report_reads_as_it_is_now(monkeypatch, tmp_path):
    """The screen reports what it shows (`state.report`); the reading follows its latest report."""
    from tests.on_screen import show
    from voice import screens
    from widgets import screen_orders, state, store
    from widgets.mensajeria import data
    dev, name = "desktop:aaa", "Odile Varga"
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests(); screens._reset_for_tests(); screen_orders._reset_for_tests()
    try:
        db = data.load_db()
        db["platforms"] = {"whatsapp": {"status": "connected"}}
        store.save("mensajeria", db)
        screens.attach(dev)
        show({dev: ["mensajeria"]})

        def says(n, thread_open):
            code, got = state.report("mensajeria", {"dev": dev, "mount": "m1", "n": n, "full": True,
                                                    "patch": {"thread_open": thread_open},
                                                    "ack": state.stamp("mensajeria")})
            assert code == 200, got
        says(1, "")
        e = spec.open_for_action("mensajeria", "open", {"name": name})
        assert e is not None, "mensajeria:open declares the end state this test reads"
        time.sleep(0.02)
        e["born"] = time.time()                              # the act: the reports below are after it
        acts._kept("eff_1", e)
        time.sleep(0.02)
        says(2, f"{name} (whatsapp)")
        assert HostTools().attest("eff_1") == "met"
        says(3, "Ixora Quillon (whatsapp)")                  # another thread open there now
        assert HostTools().attest("eff_1") == "unmet"
    finally:
        state._reset_for_tests(); screens._reset_for_tests(); screen_orders._reset_for_tests()


def test_an_unreadable_end_state_reads_nothing_never_a_guess(monkeypatch):
    monkeypatch.setattr(verify, "current_value", lambda clause: None)
    assert HostTools().attest(_kept({"widget": "probe", "field": "here.title", "is": "Ixora"})) is None


def test_a_later_order_of_his_in_another_turn_relieves_it(monkeypatch):
    monkeypatch.setattr(verify, "current_value", lambda clause: "Ixora")
    eid = _kept({"widget": "musica", "field": "here.title", "is": "Ixora"}, widget="musica", action="play")
    monkeypatch.setattr(spec, "_turn", lambda: "T2")
    served_writes.note("musica", "pause", "", {"ok": True}, now=time.time())
    assert HostTools().attest(eid) == RELIEVED


def test_an_order_of_the_same_turn_relieves_nothing(monkeypatch):
    monkeypatch.setattr(verify, "current_value", lambda clause: "Ixora")
    eid = _kept({"widget": "musica", "field": "here.title", "is": "Ixora"}, widget="musica", action="play")
    monkeypatch.setattr(spec, "_turn", lambda: "T1")
    served_writes.note("musica", "pause", "", {"ok": True}, now=time.time())
    assert HostTools().attest(eid) == "met"


def test_the_widget_door_keeps_what_attest_reads(monkeypatch, tmp_path):
    """Through the real `widget_act`: the act its reservation took out is read afterwards by that reservation — met
    once the screen reports it, unmet once it reports another thread. Without `acts._kept` A4 has nothing to read."""
    import asyncio
    from nucleo.acts import data_ops, frontend
    from nucleo.conversation_host import acts_widget
    from tests.on_screen import show
    from voice import screens
    from widgets import actions as wactions, screen_orders, state, state_render, store
    from widgets.mensajeria import data
    dev, name = "desktop:aaa", "Odile Varga"
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(state_render, "PENDING_S", 0.05)
    state._reset_for_tests(); screens._reset_for_tests(); screen_orders._reset_for_tests()
    try:
        db = data.load_db()
        db["platforms"] = {"whatsapp": {"status": "connected"}}
        store.save("mensajeria", db)
        screens.attach(dev)
        show({dev: ["mensajeria"]})
        n = {"n": 0}

        def says(thread_open):
            n["n"] += 1
            code, got = state.report("mensajeria", {"dev": dev, "mount": "m1", "n": n["n"], "full": n["n"] == 1,
                                                    "patch": {"thread_open": thread_open},
                                                    "ack": state.stamp("mensajeria")})
            assert code == 200, got

        async def door(wid, action, payload, *, spec_box=None, **_k):
            spec_box["entry"] = spec.open_for_action(wid, action, payload)
            return {"ok": True, "result": {"found": name}}
        monkeypatch.setattr(acts_widget, "_widget_target", lambda a: ("mensajeria", "open", {"name": name}))
        monkeypatch.setattr(frontend, "action_mode_now", lambda *a: wactions.FAST)
        monkeypatch.setattr(data_ops, "dispatch_and_report", door)
        monkeypatch.setattr(acts_widget, "_on_engine_loop", lambda coro: coro)
        monkeypatch.setattr(acts_widget, "_mount", lambda *a: None)
        monkeypatch.setattr(acts_widget, "on_screen", lambda card: True)
        says("")
        got = asyncio.run(acts_widget.widget_act({}, "eff_door"))
        assert got.status == "ok" and got.data.get("done") == "started", got.data
        time.sleep(0.02)
        says(f"{name} (whatsapp)")
        assert HostTools().attest("eff_door") == "met"
        says("Ixora Quillon (whatsapp)")
        assert HostTools().attest("eff_door") == "unmet"
    finally:
        state._reset_for_tests(); screens._reset_for_tests(); screen_orders._reset_for_tests()


def test_a_reread_that_changes_nothing_says_nothing(monkeypatch):
    """INI-042 H4: the mouth re-reads every reply's facts before it is said. «✅ spec: cumplida» is said when the end
    state turns met, never again at each read that finds it met still — the timeline keeps meaning «met now». Disarm:
    emit at every met read → two events (red)."""
    said: list = []
    monkeypatch.setattr(spec, "_emit", lambda label, e, **kw: said.append(label))
    monkeypatch.setattr(verify, "current_value", lambda clause: "Ixora")
    eid = _kept({"widget": "probe", "field": "here.title", "is": "Ixora"})
    assert HostTools().attest(eid) == "met" and HostTools().attest(eid) == "met"
    assert said.count("✅ spec: cumplida") == 1, said
