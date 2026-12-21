"""A typed run that ends with nothing out leaves its door open until a try answers it, and a provider that hangs is
revived onto its stand-in (node 13.102, V2-941, the final text suite; INI-103-T2).

The text channel's door (`entry.typed_and_wait`) returns what was said for the request by the time it CLOSED. A run that
ends with nothing of it out (a provider that errs twice, figures refused twice) no longer closes its request: the turn
is pending — the door stays open, ONE line is owed on his screen, and the pulse's revival (`Conversation.revive`)
runs it again, which answers the door. A request the pulse closes `stalled` (its run acted, then its model went silent)
waits at the door for that run's end, where its line comes.

The model's call has no deadline: a call that hangs — before or after its first event — is abandoned by the pulse after
`liveness_ms` of silence and the same batch goes to the stand-in (`ports.RELAY`; the host's model port asks the
routing's relay for a provider other than the titular). The abandoned call is never read.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import threading
import time

import pytest

from conversation.ports import RELAY, Done, Failed, TextDelta, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from conversation.types import Evidence
from nucleo.conversation_host import entry
from tests.conversation.unit.convkit import Harness

LINE = "w_line"


class _Words:
    def line(self, key, near=""):
        return {"unverified_fact": "w_honest"}.get(key, "")


@pytest.fixture
def door(monkeypatch):
    """The host's door on a harness: its telemetry and its mouth feed `entry._listen`/`entry._said` as the boot does,
    and the reply is read the moment the close resolves the door — the earliest the waiting caller can read it."""
    w = {"iv": None, "future": concurrent.futures.Future(), "said": [], "reads": [], "ended": threading.Event()}
    monkeypatch.setattr(entry, "_waits", {"c1": w})
    at_close: list = []
    w["future"].add_done_callback(lambda f: at_close.append(" ".join(w["said"])))
    return w, at_close


def _wire(h):
    emit, say = h.tel.emit, h.mouth.say

    def tel(kind, label, payload):
        emit(kind, label, payload)
        entry._listen(kind, label, payload)

    async def mouth(order):
        entry._said(order.request_id, order.text)        # the host's mouth reports what it says, then says it
        await say(order)
    h.tel.emit, h.mouth.say = tel, mouth
    return h


def _h(store, config=None):
    h = Harness(store, grace=False, config=config)
    h.conv.words = _Words()
    return _wire(h)


def _bad():
    return [{"entity": "", "period": "", "metric": "", "direction": "", "value": 999.0, "evidence_id": "ev_t"}]


def _figures_twice(h):
    """The honest line once, then a forced restate that fails too: the run fails `figures_unverified_again`."""
    h.tools.answers["market_data"] = ToolResult("ok", {}, (Evidence("ev_t", "search", numbers=(145.98,)),))
    rounds = [[ToolCall("c1", "market_data", {}), Done()], [reply("w9 999", _bad()), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1 - h.n0, 1)]


def _pending(h, w) -> str:
    """The turn is pending: its door still open, its request open, ONE line owed on his screen (typed)."""
    assert not w["future"].done() and "recovered" not in [lab for lab, _ in h.closes()]
    (req,) = h.conv.pending
    assert {k: (r["text"], r["voice"]) for k, r in h.owed.rows.items()} == {f"conv:pending:{req}": ("pending", False)}
    return req


def test_a_typed_run_that_fails_on_its_figures_leaves_its_door_open_and_its_turn_pending(store, door):
    w, at_close = door
    h = _h(store)
    h.n0 = 0
    _figures_twice(h)
    h.typed("w1", 0, cid="c0")                           # the honest line is our last answer…
    h.settle(2000)
    h.n0 = len(h.model.calls)
    h.typed("w2", 20_000, cid="c1")                      # …so this one, failing again, ends with nothing out
    h.settle(30_000)
    assert [(lab, p.get("reason")) for lab, p in h.closes()] == [("answered", None)]     # only the first
    _pending(h, w)
    assert at_close == []


def test_a_typed_run_the_provider_fails_is_answered_at_its_door_by_the_pulses_try(store, door):
    w, at_close = door
    h = _h(store)
    h.model.default = lambda ids: [Failed("ReadError: ", "provider")]
    h.typed("w1", 0, cid="c1")
    h.settle(2000)
    req = _pending(h, w)
    assert [c.model_id for c in h.model.calls] == ["", RELAY]          # the stand-in once, then pending
    h.model.default = lambda ids: [reply("w9"), Done()]
    h.at(h.conv.store.view("acct-test").get("items", req)["data"]["stall"]["since"] + h.conv.cfg.liveness_ms)
    h.conv.revive()
    h.settle(2000)
    assert w["future"].result() == "answered" and at_close == ["w9"]


def test_a_huge_paste_the_providers_refuse_ends_in_his_line_never_in_silence(store, door):
    """No limit cuts his line (operator), so a paste of 100 000 characters reaches the model whole — and when the
    provider refuses it for its size, and so does the stand-in, the turn is pending with its line on his screen: never
    silence, never closed."""
    w, at_close = door
    h = _h(store)
    h.model.default = lambda ids: [Failed("context_length_exceeded: the prompt is too long", "provider")]
    h.typed("w " * 50_000, 0, cid="c1")
    h.settle(2000)
    _pending(h, w)
    assert "w " * 100 in h.model.calls[0].prompt.input


class _Titular:
    """A provider that holds its stream and sends nothing (`hang`), unless asked for the stand-in."""

    def __init__(self, hang_after_text=False):
        self.calls: list[str] = []
        self.after_text = hang_after_text

    async def stream(self, prompt, tools, *, run_id, model_id):
        self.calls.append(model_id)
        if model_id == RELAY:
            yield reply("w-relayed")
            yield Done()
            return
        if self.after_text:
            yield TextDelta("w8")
        await asyncio.Event().wait()
        yield reply("w-late")


def _revived(h, model) -> None:
    """The titular's call hangs; the pulse, past `liveness_ms` of its silence, gives the batch back."""
    h.conv.model = model
    h.live = False
    h.typed("w1", 0, cid="c1")
    h.at(2000)

    async def scenario():
        pumping = asyncio.ensure_future(h.conv.pump())
        for _ in range(20):
            await asyncio.sleep(0)
        assert h.conv.model.calls == [""]
        h.at(h.clock.mono + h.conv.cfg.liveness_ms)
        h.conv.revive()
        await asyncio.wait_for(pumping, 2)

    asyncio.run(scenario())


@pytest.mark.parametrize("after_text", [False, True])
def test_a_call_that_hangs_is_revived_once_onto_the_stand_in(store, door, after_text):
    w, at_close = door
    h = _h(store)
    _revived(h, _Titular(hang_after_text=after_text))
    assert h.conv.model.calls == ["", RELAY]
    assert w["future"].result() == "answered" and at_close == ["w-relayed"]       # never «w8», never «w-late»
    assert "revive" in [p.get("command") for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]


class _ActsThenHangs:
    """The titular's first call acts; its next call hangs."""

    def __init__(self):
        self.calls: list[str] = []

    async def stream(self, prompt, tools, *, run_id, model_id):
        self.calls.append(model_id)
        if len(self.calls) == 1:
            yield ToolCall("c1", "agenda_add", {"title": "w2"})
            yield Done()
            return
        await asyncio.Event().wait()
        yield Done()


def test_a_request_the_pulse_closes_after_its_run_acted_waits_at_the_door_for_its_run(store, door):
    """The run acted, then its model went silent: the pulse closes its request `stalled` (what went out is its answer,
    never redone) and the door waits for that run's end; what landed is owed once."""
    w, _at_close = door
    h = _h(store)
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met"})
    model = _ActsThenHangs()
    h.conv.model = model
    h.live = False
    h.typed("w1", 10, cid="c1")
    h.at(2000)

    async def scenario():
        pumping = asyncio.ensure_future(h.conv.pump())
        for _ in range(40):
            await asyncio.sleep(0)
        assert model.calls == ["", ""] and h.conv.current.claimed
        h.at(h.clock.mono + h.conv.cfg.liveness_ms)
        h.conv.revive()
        await asyncio.wait_for(pumping, 2)

    asyncio.run(scenario())
    assert w["future"].result() == "stalled" and w["run"] and w["ended"].is_set()
    assert list(h.owed.rows) == ["conv:failed:r_iv_000001"] and "agenda_add" in h.owed.rows["conv:failed:r_iv_000001"]["text"]


@pytest.mark.xfail(strict=True, reason="suspected engine gap: a typed batch's line of what landed, after the pulse "
                   "closed it `stalled`, is owed by voice (failed.lost → owe(voice=not screen)) instead of said at its "
                   "door; `r.claimed` + `hold.floor_his` keep `_say_failed` from saying it in place")
def test_a_typed_request_the_pulse_closes_after_its_run_acted_gets_its_line_at_the_door(store, door):
    w, _at_close = door
    h = _h(store)
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met"})
    h.conv.model = _ActsThenHangs()
    h.live = False
    h.typed("w1", 10, cid="c1")
    h.at(2000)

    async def scenario():
        pumping = asyncio.ensure_future(h.conv.pump())
        for _ in range(40):
            await asyncio.sleep(0)
        h.at(h.clock.mono + h.conv.cfg.liveness_ms)
        h.conv.revive()
        await asyncio.wait_for(pumping, 2)

    asyncio.run(scenario())
    assert w["said"] and all(not r.get("voice") for r in h.owed.rows.values())


def test_the_door_waits_for_the_runs_end_and_never_past_its_deadline():
    w = {"iv": "iv_1", "future": concurrent.futures.Future(), "said": [], "reads": [], "ended": threading.Event(),
         "run": "run_1"}
    w["future"].set_result("stalled")

    def later():
        time.sleep(0.2)
        w["said"].append(LINE)
        w["ended"].set()
    threading.Thread(target=later).start()
    assert asyncio.run(entry._closed(w, 5)) == "stalled" and w["said"] == [LINE]
    alone = dict(w, said=[], ended=threading.Event(), run=None)          # closed with no run: nothing to wait for
    t0 = time.monotonic()
    assert asyncio.run(entry._closed(alone, 5)) == "stalled" and time.monotonic() - t0 < 1
    never = dict(w, said=[], ended=threading.Event())                    # its run never ends: the deadline holds
    t0 = time.monotonic()
    assert asyncio.run(entry._closed(never, 0.3)) == "stalled" and time.monotonic() - t0 < 1


def test_the_model_port_asks_the_routing_for_the_stand_in(monkeypatch):
    from nucleo.conversation_host import model
    from nucleo.llm import fast_client
    seen = []

    class _Client:
        async def stream(self, messages, *, spec, **kw):
            seen.append(spec)
            yield ""
    monkeypatch.setattr(fast_client, "relay_spec_for", lambda spec, role: f"relay-of-{spec}" if spec == "s1" else None)
    port = model.FastModel(client=_Client(), spec="s1")

    async def events(model_id, p):
        from conversation.ports import PromptParts
        return [ev async for ev in p.stream(PromptParts("P", "", "", "[iv_1] w1"), [], run_id="r", model_id=model_id)]
    asyncio.run(events(RELAY, port))
    asyncio.run(events("", port))
    assert seen == ["relay-of-s1", "s1"]
    alone = model.FastModel(client=_Client(), spec="s2")                 # nobody else to ask: a provider failure
    got = asyncio.run(events(RELAY, alone))
    assert [type(e).__name__ for e in got] == ["Failed"] and got[0].reason == "no stand-in"
