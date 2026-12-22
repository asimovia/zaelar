"""A running route ends only when he asks (INI-103, cloud audit: with the route guiding he asked for a video, and the
model called `map stop_navigation` and `close_widget map` — his route stopped, nobody asked).

The class: an act that undoes work in course passed with no word of his. The rule, declared once in its owner: a widget
says what its stop ends (`state.report.<field>.stop`, the map's `navigation` → `stop_navigation` while `guiding`), and
the one reader of it (`state_render.stops_now`) serves both doors — the act that IS that stop runs only when the
bounded reader of his words says he asked (`asked.STOP`, the same check a data change takes), and a close of a card
with that work behind it is refused `live_work`. Disarms: the map's declaration gone; the reader not asked.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.request import asked
from widgets import runtime, state_decl

GUIDING = [("map", "stop_navigation", "navigation=guiding")]


@pytest.fixture
def host(monkeypatch):
    from nucleo import circuit
    from nucleo.acts import data_ops, frontend
    from nucleo.conversation_host import acts, acts_widget, route, routing
    from widgets import actions as wactions
    monkeypatch.setattr(circuit, "receipt_waits", lambda: True)
    monkeypatch.setattr(circuit, "already_so", lambda *a, **k: False)
    monkeypatch.setattr(frontend, "action_mode_now", lambda *a, **k: wactions.FAST)
    monkeypatch.setattr(acts_widget, "on_screen", lambda card: False)
    monkeypatch.setattr(acts_widget, "_mount", lambda *a, **k: None)
    monkeypatch.setattr(acts_widget, "_done", lambda *a, **k: {})
    monkeypatch.setattr(route, "acted", lambda *a, **k: None)
    monkeypatch.setattr(routing, "said", lambda: "w_put on a video")
    doors = []

    async def door(card, action, payload, **_kw):
        doors.append((card, action))
        return {"ok": True}
    monkeypatch.setattr(data_ops, "dispatch_and_report", door)
    return acts.HostTools(), doors


def _running(monkeypatch, now):
    from widgets import state_render
    monkeypatch.setattr(state_render, "stops_now", lambda app: [r for r in now if r[0].split("::")[0] == app])


def _reader(monkeypatch, verdict):
    seen = []
    monkeypatch.setattr(asked, "read", lambda words, act, **k: seen.append((act, k.get("target"))) or verdict)
    return seen


def _call(tools, name, args):
    return asyncio.run(tools.call(name, args, effect_id="e1", idempotency_key=None, deadline_mono_ms=10 ** 12))


def test_the_map_declares_what_its_stop_ends():
    nav = state_decl.report_fields(runtime.get("map")["state"])["navigation"]
    assert state_decl.stop_of(nav) == ("stop_navigation", "guiding"), "the route in course is the map's live work"


def test_a_stop_he_did_not_ask_for_never_reaches_the_route(host, monkeypatch):
    tools, doors = host
    _running(monkeypatch, GUIDING)
    seen = _reader(monkeypatch, asked.NOT_REQUESTED)
    got = _call(tools, "widget_action", {"widget": "map", "action": "stop_navigation", "payload": {}})
    assert got.status == "failed" and got.data["reason"] == asked.NOT_REQUESTED, got.data
    assert doors == [], "his route was stopped with no word of his"
    assert seen == [(asked.STOP, "map: navigation=guiding")], "the reader is told what would end"


def test_a_stop_he_asked_for_ends_it(host, monkeypatch):
    tools, doors = host
    _running(monkeypatch, GUIDING)
    _reader(monkeypatch, asked.REQUESTED)
    got = _call(tools, "widget_action", {"widget": "map", "action": "stop_navigation", "payload": {}})
    assert got.status == "ok" and doors == [("map", "stop_navigation")], got.data


def test_with_nothing_running_the_stop_asks_nobody(host, monkeypatch):
    tools, doors = host
    _running(monkeypatch, [])
    seen = _reader(monkeypatch, asked.NOT_REQUESTED)
    got = _call(tools, "widget_action", {"widget": "map", "action": "stop_navigation", "payload": {}})
    assert got.status == "ok" and doors == [("map", "stop_navigation")] and seen == [], (got.data, seen)


def test_the_map_is_not_closed_over_a_running_route(monkeypatch):
    from nucleo.conversation_host import acts
    _running(monkeypatch, GUIDING)
    assert acts._live_work(["map"]) == ["map: navigation=guiding"], "a close would hide the route in course"
    _running(monkeypatch, [])
    assert acts._live_work(["map"]) == []


def test_unreadable_a_declared_stop_is_taken_as_running(monkeypatch):
    from widgets import state_render

    def blind(app):
        raise RuntimeError("w_no state")
    monkeypatch.setattr(state_render, "stops_now", blind)
    assert state_render.ends("map", "stop_navigation") == "unreadable" and state_render.ends("map", "navigate") == ""
