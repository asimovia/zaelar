"""The FlashBrain benches measure what they claim (T-conv-design-review §15): the design's measures read events, never
words; the recorded receipts answer only the calls that match, the rest is `diverged`; a real model port in the
replay thinks in its own wall time."""
from __future__ import annotations

import asyncio

from conversation.ports import Command, Done, ToolSpec
from conversation.replay import Replay
from conversation.testing.recorded import CUT, DIVERGED, UNRECORDED, RecordedTools, head
from conversation.types import EffectClass
from tests.conversation.benchmarks.flashbrain_bench import from_telemetry, measures

KINDS = {"add_reminder": {"add"}, "update_task": {"edit"}, "task_change": {"edit"}}


def ev(t, kind, label, **p):
    return {"t": t, "kind": kind, "label": label, "p": p}


def _session():
    return [
        # r1: typed, answered, first line sounds 900 ms after his entry; two model calls
        ev(0, "conv_run", "input", refs={"run": "a", "req": "r1"}, entries=[{"t": 100}]),
        ev(500, "conv_run", "model_done", refs={"run": "a", "req": "r1"}),
        ev(800, "conv_run", "model_done", refs={"run": "a", "req": "r1"}),
        ev(1000, "conv_mouth", "started", refs={"run": "a", "req": "r1"}),
        ev(1001, "conv_close", "answered", refs={"run": "a", "req": "r1"}),
        # r2: his voice left in silence by the model, who did NOT judge it not his
        ev(2000, "conv_run", "input", refs={"run": "b", "req": "r2"}, entries=[{"t": 2000}]),
        ev(2100, "conv_run", "command", refs={"run": "b", "req": "r2"}, command="no_reply", not_his=False),
        ev(2200, "conv_close", "silent", refs={"run": "b", "req": "r2"}, reason="answered before"),
        # r3: silence on a voice the model judged not his: no unanswered turn
        ev(3000, "conv_run", "input", refs={"run": "c", "req": "r3"}, entries=[{"t": 3000}]),
        ev(3100, "conv_run", "command", refs={"run": "c", "req": "r3"}, command="no_reply", not_his=True),
        ev(3200, "conv_close", "silent", refs={"run": "c", "req": "r3"}),
        # r4: an amend refused for a field, then a create that lands: a duplicate create
        ev(4000, "conv_run", "input", refs={"run": "d", "req": "r4"}, entries=[{"t": 4000}]),
        ev(4100, "conv_effect", "claimed", refs={"run": "d", "req": "r4", "effect": "x1"}, tool="widget_action",
           args={"widget": "agenda", "action": "update_task"}),
        ev(4200, "conv_effect", "receipt", refs={"effect": "x1"}, status="rejected", done="unmet",
           result='{"error": "field_unknown", "field": "title", "detail": "it takes {newTi'),
        ev(4300, "conv_effect", "claimed", refs={"run": "d", "req": "r4", "effect": "x2"}, tool="widget_action",
           args={"widget": "agenda", "action": "add_reminder"}),
        ev(4400, "conv_effect", "receipt", refs={"effect": "x2"}, status="ok", done="met", result="{}"),
        ev(4500, "conv_mouth", "say", refs={"run": "d", "req": "r4"}),
        ev(4600, "conv_close", "answered", refs={"run": "d", "req": "r4"}),
    ]


def test_the_measures_read_closes_receipts_and_lines():
    got = measures(_session(), KINDS)
    assert got["requests"] == 4 and got["answered"] == 2
    assert [u["req"] for u in got["unanswered_detail"]] == ["r2"]
    assert got["dup_creates"] == 1 and got["dup_detail"][0]["act"] == "add_reminder"
    assert got["field_rejects"] == 1
    assert got["calls_per_req"] == 1.0                       # two calls over two answered requests
    assert got["first_sound_p50_ms"] in (500, 900) and got["first_sound_n"] == 2
    assert got["no_landed"] == 0


def test_a_cut_receipt_keeps_its_leading_fields():
    got = head('{"error": "field_unknown", "field": "query", "detail": "`open` takes {u')
    assert {k: v for k, v in got.items() if k != CUT} == {"error": "field_unknown", "field": "query"} and CUT in got


def _tools(now=0):
    record = [{"t_ms": 0, "tool": "widget_action", "args": {"widget": "agenda", "action": "add_reminder",
                                                              "payload": "{'title': '[NAME]', 'when': '[DATE]'}"},
               "act": True, "status": "ok", "result": '{"id": "later-1", "done": "met"}', "done": "met"},
              {"t_ms": 0, "tool": "read_state", "args": {"topic": "screen"}, "act": False}]
    return RecordedTools([ToolSpec("widget_action"), ToolSpec("read_state")], record, now_ms=lambda: now)


def test_a_matching_call_gets_its_recorded_receipt_and_any_other_is_diverged():
    loop = asyncio.new_event_loop()
    try:
        t = _tools()
        call = lambda name, args, eid=None: loop.run_until_complete(  # noqa: E731
            t.call(name, args, effect_id=eid, idempotency_key=None, deadline_mono_ms=0))
        other = call("widget_action", {"widget": "agenda", "action": "update_task", "payload": {"title": "x", "when": "y"}})
        assert other.data == {"error": DIVERGED}
        got = call("widget_action", {"widget": "agenda", "action": "add_reminder",
                                     "payload": {"title": "dentist", "when": "fri 2026-12-11 09:00"}}, "e1")
        assert got.status == "ok" and got.data["id"] == "later-1" and t.attest("e1") == "met"
        again = call("widget_action", {"widget": "agenda", "action": "add_reminder",
                                       "payload": {"title": "dentist", "when": "fri 2026-12-11 09:00"}}, "e2")
        assert again.data == {"error": DIVERGED}           # each recorded call answers once
        assert call("read_state", {"topic": "screen"}).data == {"error": UNRECORDED}
        assert [o for _n, o, _e in t.outcomes] == [DIVERGED, "answered", DIVERGED, UNRECORDED]
    finally:
        loop.close()


class _SlowModel:
    """A real port's shape: it takes wall time before its order."""

    def __init__(self):
        self.prefixes = []

    async def stream(self, prompt, tools, *, run_id, model_id):
        self.prefixes.append(prompt.prefix)
        await asyncio.sleep(0.3)
        yield Command("reply", {"lang": "en", "text": "it is late", "complete": True})
        yield Done()


def test_a_real_model_in_the_replay_thinks_in_its_own_wall_time():
    model = _SlowModel()
    signals = [{"sig": "TypedSubmit", "endpoint": "d1", "client_id": "c1", "text": "what time is it", "t_ms": 1000},
               {"sig": "TypedSubmit", "endpoint": "d1", "client_id": "c2", "text": "and the date", "t_ms": 60_000}]
    rep = Replay(signals, model=model, tools=RecordedTools([ToolSpec("read_state", effect_class=EffectClass.READ)],
                                                           [], now_ms=lambda: 0), prefix="P").run()
    assert model.prefixes and set(model.prefixes) == {"P"}
    got = measures(from_telemetry(rep.tel.events), {})
    assert got["answered"] == 2 and got["unanswered"] == 0
    assert got["first_sound_p50_ms"] >= 300                  # the port's own time, not a scripted one


def test_widget_routes_one_case_separates_requests_from_shows_and_receipts(monkeypatch, capsys):
    import json
    from unittest.mock import Mock
    from tests.conversation.benchmarks import widget_routes as probe

    client = Mock()
    client.live.return_value = ["private-task"]
    client.say.return_value = {"conv": {"close": "private-content"}}
    engine = Mock()
    monkeypatch.setattr(probe, "boot", lambda *_: (engine, None))
    monkeypatch.setattr(probe.sandbox, "port_of", lambda _: 0)
    monkeypatch.setattr(probe, "Sandbox", lambda _: client)
    monkeypatch.setattr(probe, "sandbox_engine", Mock())
    monkeypatch.setattr(probe, "time", Mock(time=lambda: 1))
    events = [
        dict(kind="conv_effect", label="claimed", tool="show_widget", args=dict(widget="search", q="private-query")),
        dict(kind="widget", label="show", id="map", q="private-query"),
        dict(kind="conv_effect", label="claimed", refs=dict(effect="private-effect"), tool="widget_action",
             args=dict(widget="private-widget", action="private-action", payload={"q": "private-query"})),
        dict(kind="conv_effect", label="claimed", refs=dict(effect="private-pending"), tool="widget_action",
             args=dict(widget="map", action="navigate")),
        dict(kind="conv_effect", label="receipt", refs=dict(effect="private-effect"), status="ok", done="unmet"),
        dict(kind="conv_effect", label="receipt", refs=dict(effect="private-other"), status="ok", done="met"),
        dict(kind="conv_effect", label="read", tool="web_search", args=dict(query="private-query")),
    ]
    monkeypatch.setattr(probe, "turn_events", lambda *_: [{"payload": e} for e in events])
    assert probe.main(["--lang", "es", "--case", "search"]) == 0
    client.say.assert_called_once_with(probe.CASES[1][1], "probe-es-search")
    probe.sandbox_engine.stop_engine.assert_called_once_with(engine)
    out = capsys.readouterr().out
    assert "private" not in out
    row = json.loads(out)
    assert row["requested"] == ["search"] and row["host_show"] == ["map"]
    assert row["reads"] == 1 and row["pending"] == 1 and row["search"] == []
    assert row["actions"] == [
        dict(widget="other", action="other", status="ok", done="unmet"),
        dict(widget="map", action="navigate", status="no_receipt"),
    ]
    assert row["close"] is None
    client.say.return_value = {"conv": {"close": "handed_off"}}
    assert probe.main(["--lang", "es", "--case", "search"]) == 0
    assert json.loads(capsys.readouterr().out)["close"] == "handed_off"


def test_widget_routes_reads_only_search_handoffs(monkeypatch):
    import json
    import time
    from observability.evidence import exchange
    from nucleo.conversation_host.tools_read import _search
    from nucleo.workers import web_search_bridge
    from tests.conversation.benchmarks.widget_routes import summary

    events = []

    def emit(kind, label, *, role, extra):
        events.append({"payload": json.dumps(dict(kind=kind, label=label, **extra))})

    monkeypatch.setattr("voice.observer.emit", emit)
    start = time.monotonic()
    exchange("page", "worker", "ok", start, "private-page")
    exchange("search", "conversation", "ok", start, "private-detail", candidate="private-selection")
    web_search_bridge.exchange("search", "worker", "partial", start, "private-set", task="private-task", count=2)
    exchange("search", "conversation", "ok", start, "private-answer")
    exchange("search", "conversation", "empty", start, "private-empty")
    exchange("search", "worker", "error", start, "private-error")
    web_search_bridge.exchange("worker", "search", "budget", start, "private-budget")
    _search({}, find=None, history={})
    events.append({"payload": dict(reason="provider:private", kind="search", label="other", result="ok")})
    report = summary(events)
    assert report["unavailable"] and "private" not in json.dumps(report)
    assert report["search"] == [("worker", "partial", 2), ("conversation", "ok", 0),
                                ("conversation", "empty", 0), ("worker", "error", 0), ("worker", "budget", 0),
                                ("conversation", "invalid", 0)]
