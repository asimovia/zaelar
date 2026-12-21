"""A run lost before any act never leaves his order behind (INI-103-T2, the manager's part).

  · the deadline of a step's first event derives from the run's life: the titular gets at most half of what is left,
    so the stand-in (`RELAY`) still has the other half — the two never add up past the liveness;
  · a run whose life runs out with nothing claimed runs ONCE more (its batch back in the queue, its budget anew); a
    second time it closes `stalled` as any other; a run that acted is never run again;
  · a run lost with no act of it out leaves its words to the next run as NOT STARTED (`hold.UNSTARTED`): the model
    starts the order by its call, never a question of its own in text in its place.
"""
from __future__ import annotations

import asyncio
import time

from conversation.config import Config
from conversation.manager import hold, run as R
from conversation.ports import Done, Failed
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness


class _Words:
    def line(self, key, near=""):
        return {"mute_lines": "w_lost"}.get(key, "")


def test_the_titular_leaves_half_of_the_runs_life_to_its_stand_in(store):
    class Hung:
        calls: list = []

        async def stream(self, prompt, tools, *, run_id, model_id):
            self.calls.append(model_id)
            if model_id != R.RELAY:
                await asyncio.sleep(60)                     # the titular holds the stream and sends nothing
            yield reply("w-relay")
            yield Done()

    h = Harness(store, config=Config(liveness_ms=400, model_first_ms=30_000))
    h.conv.model = Hung()
    t0 = time.monotonic()
    h.typed("w1", 10)
    h.settle(2000)
    assert time.monotonic() - t0 < 5                        # not the 30 s of `model_first_ms`: half of 400 ms
    assert h.conv.model.calls == ["", R.RELAY]
    assert [lab for lab, _ in h.closes()] == ["answered"] and [o.text for o in h.mouth.orders] == ["w-relay"]


def _stall_first(h, *, acted=False):
    calls = []

    def stall():
        if acted:
            h.conv.current.claimed = True                   # an act of it went out
        h.at(h.clock.mono + h.conv.cfg.liveness_ms + 100)
        R.sweep_liveness(h.conv, h.clock.now_ms())

    def script(ids):
        calls.append(ids)
        return [stall, reply("w9"), Done()] if len(calls) == 1 else [reply("w-again"), Done()]
    h.model.default = script
    return calls


def test_a_run_out_of_life_with_no_act_runs_once_more_and_answers(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    calls = _stall_first(h)
    h.typed("w1", 10)
    h.settle(2000)
    assert len(calls) == 2                                  # the same batch, once more
    assert [lab for lab, _ in h.closes()] == ["answered"]
    assert [o.text for o in h.mouth.orders] == ["w-again"]  # never «I lost that», never the dead run's words
    assert any(lab == "command" and p.get("command") == "retry" for k, lab, p in h.tel.events if k == "conv_run")


def test_a_second_run_out_of_life_closes_stalled(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()

    def stall():
        h.at(h.clock.mono + h.conv.cfg.liveness_ms + 100)
        R.sweep_liveness(h.conv, h.clock.now_ms())
    h.model.default = lambda ids: [stall, reply("w9"), Done()]
    h.typed("w1", 10)
    h.settle(2000)
    assert len(h.model.calls) == 2
    assert [(lab, p["reason"]) for lab, p in h.closes()] == [("stalled", "stalled")]
    assert [o.text for o in h.mouth.orders] == ["w_lost"]


def test_a_run_that_acted_is_never_run_again(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    calls = _stall_first(h, acted=True)
    h.typed("w1", 10)
    h.settle(2000)
    assert len(calls) == 1 and [(lab, p["reason"]) for lab, p in h.closes()] == [("stalled", "stalled")]


def test_the_next_run_reads_his_lost_order_as_not_started(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.model.script["iv_000001"] = [[Failed("w_boom", "provider")]]
    h.typed("w1", 10, cid="c1")
    h.settle(2000)
    h.typed("w2", 3000, cid="c2")
    h.settle(5000)
    first, second = h.model.calls[0].prompt.input, h.model.calls[-1].prompt.input
    assert "not started" not in first
    assert "not started" in second and "«w1»" in second     # the order of the lost run, to start by its call
    h.typed("w3", 6000, cid="c3")
    h.settle(8000)
    assert "not started" not in h.model.calls[-1].prompt.input   # read once


def test_a_run_lost_after_an_act_leaves_nothing_unstarted(store):
    h = Harness(store, grace=False)
    h.typed("w1", 10)
    h.settle(2000)
    r = type("R", (), {"unstarted": (), "before": (), "ctx": type("C", (), {"batch": {}})()})()
    hold.fell(h.conv, r, acts=[{"act": "send"}])
    assert h.conv.unstarted == ()
