"""A failed run of typed entries answers its door with the line, and a provider that hangs ends at its transport
timeout and goes once to its stand-in (node 13.102, V2-941, the final text suite; INI-103-T2).

The text channel's door (`entry.typed_and_wait`) returns what was said for the request by the time it CLOSED. A run that
ends with nothing of it out (a provider that errs on the titular and on the stand-in, figures refused twice) closes its
request `recovered` once, with ONE line said in place before the close: the door reads that line. Nothing is retried
later.

Each model request has its own transport timeout (`guard.model_timeout_ms`): a request that hangs — before or after its
first event — ends there as an error like any other, and the same step goes once to the stand-in (`ports.RELAY`; the
host's model port asks the routing's relay for a provider other than the titular). The abandoned request is never read.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import threading
import time

import pytest

from conversation.config import Config
from conversation.testing.fakes import FixedWords
from conversation.ports import RELAY, Done, Failed, TextDelta, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from conversation.types import Evidence
from nucleo.conversation_host import entry
from tests.conversation.unit.convkit import Harness

LINE = "w_line"


class _Words:
    def line(self, key, near=""):
        return {"op_failed": LINE, "unverified_fact": "w_honest"}.get(key, "")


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


def _told_once(h, w, at_close, reason: str) -> None:
    """Closed `recovered` once, the line said in place before the close, nothing owed and nothing left to retry."""
    assert [(lab, p.get("reason")) for lab, p in h.closes()][-1:] == [("recovered", reason)]
    assert w["future"].result() == "recovered" and at_close == [LINE] and h.owed.rows == {}


def test_a_typed_run_that_fails_on_its_figures_answers_its_door_with_the_line(store, door):
    w, at_close = door
    h = _h(store)
    h.n0 = 0
    _figures_twice(h)
    h.typed("w1", 0, cid="c0")                           # the honest line is our last answer…
    h.settle(2000)
    h.n0 = len(h.model.calls)
    h.typed("w2", 20_000, cid="c1")                      # …so this one, failing again, ends with nothing out
    h.settle(30_000)
    assert [lab for lab, _ in h.closes()] == ["answered", "recovered"]
    _told_once(h, w, at_close, "figures_unverified_again")


def test_a_typed_run_the_provider_fails_twice_answers_its_door_with_the_line_never_retried(store, door):
    w, at_close = door
    h = _h(store)
    h.model.default = lambda ids: [Failed("ReadError: ", "provider")]
    h.typed("w1", 0, cid="c1")
    h.settle(2000)
    assert [c.model_id for c in h.model.calls] == ["", RELAY]          # the stand-in once, then the line
    _told_once(h, w, at_close, "provider:ReadError: ")
    h.model.default = lambda ids: [reply("w9"), Done()]
    h.settle(h.conv.cfg.liveness_ms * 10)                                # nothing tries it again later
    assert [c.model_id for c in h.model.calls] == ["", RELAY] and at_close == [LINE]


def test_a_huge_paste_the_providers_refuse_ends_in_his_line_never_in_silence(store, door):
    """No limit cuts his line (operator), so a paste of 100 000 characters reaches the model whole — and when the
    provider refuses it for its size, and so does the stand-in, the run fails with the line in place: never silence."""
    w, at_close = door
    h = _h(store)
    h.model.default = lambda ids: [Failed("context_length_exceeded: the prompt is too long", "provider")]
    h.typed("w " * 50_000, 0, cid="c1")
    h.settle(2000)
    assert w["future"].result() == "recovered" and at_close == [LINE]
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


#: a transport timeout of ~100 ms whatever the prompt (`guard.model_timeout_ms`): a hung request ends in real time
QUICK = Config(model_base_ms=50, model_in_tokens_per_s=10**9, model_out_tokens_voice=1, model_out_tokens_text=1, model_out_tokens_per_s=10**6)


def _times_out(h, model) -> None:
    """The titular's request hangs; it ends at its transport timeout, an error like any other (INI-103-T2)."""
    h.conv.model = model
    h.live = False
    h.typed("w1", 10, cid="c1")
    h.at(2000)
    asyncio.run(asyncio.wait_for(h.conv.pump(), 3))


@pytest.mark.parametrize("after_text", [False, True])
def test_a_request_that_hangs_ends_at_its_timeout_and_the_stand_in_answers(store, door, after_text):
    w, at_close = door
    h = _h(store, config=QUICK)
    _times_out(h, _Titular(hang_after_text=after_text))
    assert h.conv.model.calls == ["", RELAY]
    assert w["future"].result() == "answered" and at_close == ["w-relayed"]       # never «w8», never «w-late»
    assert "relay" in [p.get("command") for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]


class _ActsThenHangs:
    """The titular's first call acts; every next request hangs."""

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


def test_a_typed_run_that_acted_and_then_timed_out_says_what_went_out_at_its_door(store, door):
    """The run acted, then its next requests ended at their transport timeout (titular, then stand-in): it is never
    redone — what went out, read from the book, is its line at the door, and its request closes `recovered` once."""
    w, at_close = door
    h = _h(store, config=QUICK)
    h.conv.words = FixedWords()                     # the host words what landed (`Words.acted`)
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met"})
    _times_out(h, _ActsThenHangs())
    assert h.conv.model.calls == ["", "", RELAY]
    assert [n for n, _a, eff in h.tools.calls if eff] == ["agenda_add"]
    assert w["future"].done() and "stalled" not in h.tel.labels()
    assert "agenda_add" in " ".join(w["said"]) and w["future"].result() == "recovered", (w, h.owed.rows)
    assert [lab for lab, _ in h.closes()] == ["recovered"]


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
