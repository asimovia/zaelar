"""His stop ends what runs, by what the widget DECLARES it ends, and a stop that ends nothing goes back to the model.

  · a widget's reported field may declare what his stop of it means (`state.report.<field>.stop = {act, when}`): the
    timer's `phase` declares `pause` while `running`. ONE reader (`state_render.stops_now`) says what holds NOW;
  · FRONT names it on the state line (`phase=running (stop: pause)`), so the model sees what «stop» ends there;
  · the host's stop of everything (`all`) runs it at the door every tap takes, beside what sounds (a producer is the
    suspension's, never stopped twice); `media` stops only what sounds; each answers HOW MANY things it ended;
  · a stop other than voice alone that ended nothing — no line of ours cut, the host's count zero — is handed back to the model
    (`nothing_to_stop`), which acts on what he named: never the fixed «Stopped.» over something still running; a host
    that cannot tell is a stop that may have worked and stands;
  · a close never hides what runs without sounding: `close_widget` of a running countdown is `live_work`, naming it.
"""
from __future__ import annotations

import asyncio
import json
import os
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


@pytest.mark.parametrize("first,expected", [
    ([Command("no_reply", {"reason": "w0"})], []),
    ([Command("stop_media", {})], ["media"]),
    ([], []),
])
def test_a_repair_cannot_expand_to_a_global_stop(store, first, expected):
    """Only the first decision can cancel background work. Remove the global scope check to disarm."""
    h = _h(store, [[*first, Done()], [Command("stop_all", {}), Done()], [reply("w9"), Done()]], ended=0)
    assert h.conv.stops.calls == expected
    assert ("stop_refused", "not_first") in _cmds(h)
    assert [o.text for o in h.mouth.orders] == ["w9"]


@pytest.mark.parametrize("second", ["stop_media", "stop_run"])
def test_an_empty_stop_never_retries_or_claims_success(store, second):
    h = _h(store, [[Command("stop_media", {}), Done()], [Command(second, {}), Done()],
                   [reply("w_ask"), Done()]], ended=0)
    assert h.conv.stops.calls == ["media"]
    assert ("stop_refused", "not_first") in _cmds(h)
    assert [o.text for o in h.mouth.orders] == ["w_ask"]
    assert not any(p.get("outcome") == "stopped" for k, lab, p in h.tel.events if k == "conv_run" and lab == "ended")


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

    def cancel_errands():
        ran.append("errands.cancel")
        return 1

    monkeypatch.setattr(stops, "_errands", cancel_errands)
    assert asyncio.run(stops.HostStops().stop("media", "holder")) == 1 and ran == ["music"]
    ran.clear()
    assert asyncio.run(stops.HostStops().stop("all", "holder")) == 3 and ran == ["music", "timer", "errands.cancel"]


def test_an_empty_stop_can_then_end_only_the_front_activity(store):
    from conversation.ports import ToolCall
    from nucleo.conversation_host.acts import HostTools

    h = Harness(store, grace=False)
    h.tools.specs = HostTools().catalog()
    h.conv.stops = _Stops(0)
    args = {"widget": "timer", "action": "pause"}
    rounds = iter([[Command("stop_media", {}), Done()], [ToolCall("a", "widget_action", args), Done()],
                   [reply("w9"), Done()]])
    h.model.default = lambda ids: next(rounds)
    h.utter([(["w1"], 0)])
    h.settle(3000)
    assert ("stop_refused", "nothing_to_stop") in _cmds(h)
    assert [(name, data) for name, data, _ in h.tools.calls] == [("widget_action", args)]


@pytest.mark.skipif(os.getenv("ZAELAR_STOP_PROBE_LIVE") != "1", reason="opt-in live voice model probe")
@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("screen,es,en,expected", [
    ("b_video_front", "para", "stop", "youtube.pause"),
    ("c_ride_front_music_behind", "para", "stop", "cycling.stop"),
    ("d_timer_front", "stop", "stop", "timer.pause"),
    ("e_nothing", "para", "stop", "ask"),
    ("c_ride_front_music_behind", "cállate", "shut up", "voice"),
    ("c_ride_front_music_behind", "para todo", "stop everything", "all"),
], ids=["video", "ride", "timer", "empty", "voice", "all"])
def test_live_stop_probe(tmp_path, monkeypatch, screen, es, en, expected, lang):
    """Real model, manager and stop scopes. Record effects at the tool and widget boundaries."""
    from dataclasses import replace
    from unittest.mock import patch
    from config import models
    from conversation.types import EffectClass
    from conversation.store import MemoryStore
    from nucleo.acts import data_ops
    from nucleo.conversation_host import stops
    from nucleo.conversation_host.model import FastModel
    from tests.conversation.benchmarks import flashbrain_bench, stop_probe
    from voice import attention, screens
    from widgets import producers, state, store

    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "probe.db"))
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(screens, "current", lambda: stop_probe.DEV)
    blocks = stop_probe.put(screen)
    _, catalog, prefix = flashbrain_bench._catalog_and_prefix()
    text = es if lang == "es" else en
    prompt = stop_probe.parts(prefix, blocks, text, lang)
    effects, rounds = [], []

    class Probe(FastModel):
        async def stream(self, current, tools, **kw):
            rounds.append([])
            async for event in super().stream(replace(prompt, steps=current.steps), tools, **kw):
                if hasattr(event, "args"):
                    rounds[-1].append(stop_probe.label(event.name, event.args))
                yield event

    async def dispatch(wid, action, payload):
        effects.append(f"{wid}.{action}")
        return {"ok": True}

    async def suspend(**kw):
        active = [wid for wid, fields in stop_probe.STATES[screen][1].items() if fields.get("playing")]
        effects.extend(f"{wid}.suspend" for wid in active)
        return active

    monkeypatch.setattr(data_ops, "dispatch_and_report", dispatch)
    monkeypatch.setattr(producers, "suspend_all", suspend)

    def cancel_errands():
        effects.append("errands.cancel")
        return 1

    monkeypatch.setattr(stops, "_errands", cancel_errands)
    monkeypatch.setattr(attention, "close_window", lambda **kw: None)
    h = Harness(MemoryStore(), grace=False, prefix=prefix)
    h.tools.specs = catalog
    h.conv.stops = stops.HostStops()
    try:
        with patch.dict(os.environ):
            stop_probe.lend_keys()
            assert os.getenv(models.titular("voice_brain")["key_env"]), "voice seat credential unavailable"
            h.conv.model = Probe(spec=stop_probe.seat())
            h.utter([(text.split(), 0)])
            h.settle(3000)
    finally:
        state._reset_for_tests()
        h.store.close()
    reads = {s.name for s in catalog if s.effect_class == EffectClass.READ}
    effects.extend(stop_probe.label(name, args) for name, args, _ in h.tools.calls if name not in reads)
    if expected == "ask":
        assert not effects and any("?" in o.text for o in h.mouth.orders), (rounds, effects)
    elif expected == "all":
        assert sorted(effects) == ["cycling.stop", "errands.cancel", "musica.suspend"], (rounds, effects)
    elif expected == "voice":
        assert rounds[0][0] == "stop_voice" and not effects and not h.mouth.orders, (rounds, effects)
    else:
        assert effects == [expected], (rounds, effects)


@pytest.mark.parametrize("extra", [False, True])
def test_an_already_quiet_voice_stays_quiet_without_losing_another_request(store, extra):
    first = [Command("stop_voice", {}), *([reply("w9")] if extra else []), Done()]
    h = _h(store, [first, [reply("unexpected"), Done()]], ended=0)
    assert ("stop_refused", "nothing_to_stop") not in _cmds(h)
    assert h.conv.stops.calls == ["voice"] and len(h.model.calls) == 1
    assert [o.text for o in h.mouth.orders] == (["w9"] if extra else [])
