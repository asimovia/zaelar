"""His new sentence never waits for the slow port of the run it supersedes (2026-11-21, plan B).

## What was seen

Measured on the operator's engine (2026-11-21): a sentence he added while a run read the web waited up to 15 s — the
run in course stopped only at its next checkpoint, after the read.

## What is pinned here

A run of HIS words, superseded or held for his resumed voice, is cancelled WHERE IT WAITS — the model, a read, the
memory, all of them idempotent —, and its batch goes back to join his new words: one answer to both, at once. Never
while an effect is in flight (an act submitted, his words at a door, a publication sealed, a stop handed over): that
run goes to its checkpoint as before. Never an event's run. Never our voice.
"""
from __future__ import annotations

import asyncio
import time

from conversation import envelopes as E
from conversation.ports import Done, ToolCall
from conversation.testing.scripted_model import reply
from conversation.types import EnvelopeKind
from tests.conversation.unit.convkit import ACCT, Harness

SLOW_S = 3.0


class _ByInput(dict):
    """The batch of his two sentences gets one answer; his first sentence alone, the steps given."""
    def __init__(self, first):
        super().__init__()
        self.first = first

    def get(self, key, default=None):
        return [[reply("w_both"), Done()]] if "+" in key else self.first


def _harness(store, first) -> Harness:
    h = Harness(store, grace=False)
    h.model.script = _ByInput(first)
    return h


def _then_he_adds(h: Harness, words=("w3",)):
    """His next sentence arrives from the ear while the run waits: on the loop, outside the run's own task."""
    def add():
        h.live = False
        h.utter([(list(words), 0)])
    asyncio.get_running_loop().call_soon(add)


def _texts(h: Harness) -> list[str]:
    return [o.text for o in h.mouth.orders]


def test_a_slow_read_is_cut_and_his_new_sentence_joins_the_batch_at_once(store):
    h = _harness(store, [[ToolCall("t1", "search", {})], [reply("w_old"), Done()]])
    h.tools.delay_s = SLOW_S
    h.tools.before = lambda name: _then_he_adds(h)
    t0 = time.monotonic()
    h.utter([(["w1", "w2"], 0)])
    h.settle()
    assert time.monotonic() - t0 < SLOW_S / 2                    # never the read's time
    assert _texts(h) == ["w_both"] and "+" in h.model.calls[-1].key
    assert any(p.get("command") == "cut_waiting" for _k, lab, p in h.tel.events if lab == "command")


def test_an_act_in_flight_is_never_cut(store):
    h = _harness(store, [[ToolCall("t1", "agenda_add", {"w": 1})], [reply("w_old"), Done()]])
    done, call = [], h.tools.call

    async def slow_act(name, args, **kw):
        if name == "agenda_add":
            _then_he_adds(h)
            await asyncio.sleep(0.3)
        got = await call(name, args, **kw)
        done.append(name)
        return got
    h.tools.call = slow_act
    h.utter([(["w1"], 0)])
    h.settle()
    assert done.count("agenda_add") == 1                         # it landed, once — never cut, never sent again
    assert _texts(h)[-1] == "w_both"


class _SlowEvents:
    def __init__(self, h):
        self.h, self.done = h, []

    async def run(self, account, env):
        _then_he_adds(self.h, ("w3",))
        _then_he_adds(self.h, ("w4",))
        await asyncio.sleep(0.3)
        self.done.append(env.body.event_id)
        return "noticed"


def test_an_events_run_is_never_cut_by_his_words(store):
    h = _harness(store, [[reply("w_his"), Done()]])
    h.model.default = lambda ids: [reply("w_his"), Done()]
    h.conv.events = events = _SlowEvents(h)
    h.at(100)
    h.conv.give(E.make(EnvelopeKind.EVENT, E.EventBody("ev1", "connector.msg", "w_source", "w_text", {},
                                                       {"as": "w_route"}),
                       producer="event:w_router", producer_id="x1", account=ACCT, onset_ms=100, sealed_ms=100))
    h.settle(3000)
    assert events.done == ["ev1"]
    assert [lab for lab, p in h.closes() if p["refs"]["req"].startswith("ev_")] == ["answered"]


def test_a_typed_line_supersedes_a_slow_read_at_once_too(store):
    h = _harness(store, [[ToolCall("t1", "search", {})], [reply("w_old"), Done()]])
    h.tools.delay_s = SLOW_S

    def typed(_name):
        def add():
            h.live = False
            h.typed("w3", h.clock.mono + 10, ep="d2")
        asyncio.get_running_loop().call_soon(add)
    h.tools.before = typed
    t0 = time.monotonic()
    h.utter([(["w1"], 0)])
    h.settle()
    assert time.monotonic() - t0 < SLOW_S / 2 and "w_old" not in _texts(h)
    assert any(p.get("interrupt") == "superseded" for _k, lab, p in h.tel.events if p.get("command") == "cut_waiting")
