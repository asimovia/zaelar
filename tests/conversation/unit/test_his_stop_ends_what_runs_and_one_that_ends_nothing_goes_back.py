"""His stop ends what runs, by what the widget DECLARES it ends, and a stop that ends nothing goes back to the model.

  · a widget's reported field may declare what his stop of it means (`state.report.<field>.stop = {act, when}`): the
    timer's `phase` declares `pause` while `running`. ONE reader (`state_render.stops_now`) says what holds NOW;
  · FRONT names it on the state line (`phase=running (stop: pause)`), so the model sees what «stop» ends there;
  · the host's stop of everything (`all`) runs it at the door every tap takes, beside what sounds (a producer is the
    suspension's, never stopped twice); `media` stops only what sounds; each answers HOW MANY things it ended;
  · a stop that ended nothing — no line of ours cut, the host's count zero — is handed back to the model
    (`nothing_to_stop`), which acts on what he named: never the fixed «Stopped.» over something still running; a host
    that cannot tell is a stop that may have worked and stands;
  · a close never hides what runs without sounding: `close_widget` of a running countdown is `live_work`, naming it.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from conversation.ports import Command, Done
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness

ROOT = Path(__file__).resolve().parents[3]


def test_the_timer_declares_what_his_stop_ends():
    from widgets import state_decl
    man = json.loads((ROOT / "widgets/timer/manifest.json").read_text())
    assert state_decl.stop_of(man["state"]["report"]["phase"]) == ("pause", "running")
    assert state_decl.problem(man) is None


def _surface(monkeypatch, fields, app="timer"):
    from widgets import state_render
    monkeypatch.setattr(state_render, "read", lambda a, instance=None, dev=None: {"declared": True, "surfaces": [
        {"dev": "d1", "instance": app, "visible": True, "fields": dict(fields), "pending": [], "unknown": [],
         "facts": [], "away": True, "at": 1}]} if a == app else {"declared": False, "surfaces": []})
    return state_render


def test_one_reader_says_what_his_stop_ends_now(monkeypatch):
    sr = _surface(monkeypatch, {"phase": "running", "label": ""})
    assert sr.stops_now("timer") == [("timer", "pause", "phase=running")]
    sr = _surface(monkeypatch, {"phase": "paused", "label": ""})
    assert sr.stops_now("timer") == []


def test_front_names_the_declared_stop_where_it_holds():
    from widgets import state_decl, state_render
    spec = state_decl.report_fields(state_decl.of("timer"))
    run = {"fields": {"phase": "running", "label": ""}, "pending": [], "unknown": []}
    paused = {"fields": {"phase": "paused", "label": ""}, "pending": [], "unknown": []}
    assert [b[1] for b in state_render._bits(spec, run)] == ["phase=running (stop: pause)"]
    assert [b[1] for b in state_render._bits(spec, paused)] == ["phase=paused"]
    assert "(stop: x)" in state_render.LEGEND


def test_the_hosts_stop_runs_the_declared_stop_and_counts_it(monkeypatch):
    from nucleo.acts import data_ops
    from nucleo.conversation_host import stops
    from widgets import producers, runtime
    ran = []

    async def dispatch(card, action, payload):
        ran.append((card, action))
        return {"ok": True}
    monkeypatch.setattr(runtime, "catalog", lambda: [{"id": "timer"}, {"id": "youtube"}])
    monkeypatch.setattr(producers, "all_specs", lambda: {"youtube": {}})
    monkeypatch.setattr(data_ops, "dispatch_and_report", dispatch)
    sr = _surface(monkeypatch, {"phase": "running"})
    monkeypatch.setattr(sr, "stops_now", lambda app: [("timer", "pause", "phase=running")] if app == "timer"
                        else [("youtube", "pause", "playing=True")])
    assert asyncio.run(stops._declared()) == 1 and ran == [("timer", "pause")]     # the producer is the suspension's


class _Stops:
    def __init__(self, ended):
        self.ended, self.calls = ended, []

    async def stop(self, scope, endpoint):
        self.calls.append(scope)
        return self.ended


def _h(store, rounds, ended):
    h = Harness(store, grace=False)
    h.conv.stops = _Stops(ended)
    it = iter(rounds)
    h.model.default = lambda ids: next(it)
    h.typed("w1", 0)
    h.settle(3000)
    return h


def _cmds(h):
    return [(p.get("command"), p.get("reason")) for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]


def test_a_stop_that_ended_nothing_goes_back_to_the_model(store):
    h = _h(store, [[Command("stop_run", {}), Done()], [reply("w9"), Done()]], ended=0)
    assert ("stop_refused", "nothing_to_stop") in _cmds(h)
    assert [o.text for o in h.mouth.orders] == ["w9"]                      # the model answered: no «Stopped.»
    ended = [p.get("outcome") for k, lab, p in h.tel.events if k == "conv_run" and lab == "ended"]
    assert "stopped" not in ended
    steps = h.model.calls[-1]
    assert "ended nothing" in json.dumps(str(steps))


@pytest.mark.parametrize("ended", [1, None])
def test_a_stop_that_ended_something_or_cannot_tell_stands(store, ended):
    h = _h(store, [[Command("stop_media", {}), Done()]], ended=ended)
    got = [p.get("outcome") for k, lab, p in h.tel.events if k == "conv_run" and lab == "ended"]
    assert got == ["stopped"] and ("stop_refused", "nothing_to_stop") not in _cmds(h)


def test_a_close_never_hides_a_running_countdown(monkeypatch):
    from nucleo.conversation_host import acts
    from widgets import producers
    sr = _surface(monkeypatch, {"phase": "running"})
    monkeypatch.setattr(producers, "all_specs", lambda: {"youtube": {}})
    assert acts._live_work(["timer"]) == ["timer: phase=running"]
    monkeypatch.setattr(sr, "stops_now", lambda app: [("youtube", "pause", "playing=True")] if app == "youtube" else [])
    assert acts._live_work(["youtube"]) == []                              # what sounds stops with its card
    monkeypatch.setattr(acts, "_open", lambda: ["timer"])
    monkeypatch.setattr(sr, "stops_now", lambda app: [("timer", "pause", "phase=running")] if app == "timer" else [])
    got = acts._canvas("close", {"widget": "timer"}, "turn:w0")
    assert got.status == "failed" and got.data["reason"] == "live_work" and got.data["tasks"] == ["timer: phase=running"]


def test_stopping_what_plays_never_stops_a_countdown_he_did_not_name(monkeypatch):
    """«para la música» with the music producing and a kitchen timer running: `stop_media` ends ONE thing, the music;
    the countdown is not «what is playing» and keeps running. Only `stop_all` runs the declared stops."""
    from nucleo import dispatch
    from nucleo.conversation_host import stops
    from voice import attention
    ran = []

    async def media():
        ran.append("music")
        return 1

    async def declared():
        ran.append("timer")
        return 1
    monkeypatch.setattr(dispatch, "_LOOP", None)
    monkeypatch.setattr(attention, "close_window", lambda src="": None)
    monkeypatch.setattr(stops, "_media", media)
    monkeypatch.setattr(stops, "_declared", declared)
    monkeypatch.setattr(stops, "_errands", lambda: 0)
    assert asyncio.run(stops.HostStops().stop("media", "holder")) == 1 and ran == ["music"]
    ran.clear()
    assert asyncio.run(stops.HostStops().stop("all", "holder")) == 2 and ran == ["music", "timer"]
