"""A reply that promises work it neither did nor started is never closed as his answer (demo sandbox 2026-11-22, INIT).

The INIT order of a fresh sandbox (contacts, agenda, memory) came back as ONE reply — the presentation and «now I'll put
the calendar events in» — with no act and no `start_task`; the request closed `answered` and nothing was ever done (R1,
Z1 after it). Work is started only by its call (C16). The model reads its own text in the reply's `later` field (the
same kind of field as `complete`): `later: true` is refused once with the reason, and a second one ends the run as a
failure — the request is never `answered` by a promise.

Disarm: drop the `cmd.later` branch in `conversation/manager/order._command` → red.

A promise of a task this answer DID start is no promise (RJJ 2026-11-23, «se me ha ido» after `start_task` landed): an act
that landed (`ok`) and says it `started` work is the proof; refused, or claimed with no receipt, it still blocks.
Disarm: drop the `started` test from that branch → the first case below goes red.

Nor is a promise the act of this answer already keeps (sandbox bench 2026-12-01, INI-042 H6): «tonight at eight I'll
tell you» said with `later: true` AFTER the reminder landed `done: met` ended the run as lost, the reminder set.
Disarm: read only `started` as the verdict → `test_an_act_that_landed_met_keeps_the_promise` goes red.
"""
from __future__ import annotations

from conversation.ports import Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness


class _Words:
    def line(self, key, near=""):
        return "w_lost" if key == "mute_lines" else ""


def test_a_promise_is_repaired_once_into_what_was_done(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    rounds = [[reply("w8 later", later=True), Done()], [reply("w9"), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["w9"]                 # the promise was never said
    steps = h.model.calls[-1].prompt.steps
    assert any(res.data.get("reason", "").startswith("work is started only by its call") for _c, res in steps)


def test_a_promise_twice_is_never_closed_answered(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.model.default = lambda ids: [reply("w8 later", later=True), Done()]
    h.typed("w1", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["w_lost"]             # the failure line, never the promise
    assert "answered" not in [lab for lab, _p in h.closes()]


def test_a_reply_that_promises_nothing_is_answered_as_ever(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.model.default = lambda ids: [reply("w9", later=False), Done()]
    h.typed("w1", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["w9"]


def _after_a_start(store, result):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["task.start"] = result
    rounds = [[ToolCall("t1", "task.start", {"request": "w"})], [reply("w8 on it", later=True), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1", 10)
    h.settle(2000)
    return [o.text for o in h.mouth.orders]


def test_a_task_this_answer_started_is_no_unstarted_promise(store):
    said = _after_a_start(store, ToolResult("ok", data={"task": 1, "started": "w"}, receipt={"delivered": True}))
    assert "w8 on it" in said and "w_lost" not in said


def test_an_act_whose_receipt_says_started_is_no_unstarted_promise(store):
    """An act that only begins work lands with the verdict `done: started` and no `started` field (a task resumed, a
    task reopened): the reply «it is on its way, I will tell you» is no unstarted promise. A receipt whose verdict is
    anything else still blocks. Disarm: read only the `started` field → red."""
    said = _after_a_start(store, ToolResult("ok", data={"task": "#3", "resumed": True, "done": "started"}))
    assert "w8 on it" in said and "w_lost" not in said
    assert "w8 on it" not in _after_a_start(store, ToolResult("ok", data={"task": "#3", "done": "unverifiable"}))


def test_an_act_that_landed_met_keeps_the_promise(store):
    """A notice set in this answer (`done: met`) is what «I'll tell you at eight» promises: nothing is left unstarted."""
    said = _after_a_start(store, ToolResult("ok", data={"widget": "w", "done": "met"}))
    assert "w8 on it" in said and "w_lost" not in said


def test_a_start_that_did_not_land_still_blocks_the_promise(store):
    for res in (ToolResult("refused", data={"reason": "w"}), ToolResult("unknown", data={"state": "claimed"})):
        said = _after_a_start(store, res)
        assert "w8 on it" not in said
