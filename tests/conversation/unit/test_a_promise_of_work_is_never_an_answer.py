"""A reply that promises work it neither did nor started is never closed as his answer (demo sandbox 2026-11-22, INIT).

The INIT order of a fresh sandbox (contacts, agenda, memory) came back as ONE reply — the presentation and «now I'll put
the calendar events in» — with no act and no `start_task`; the request closed `answered` and nothing was ever done (R1,
Z1 after it). Work is started only by its call (C16). The model reads its own text in the reply's `later` field (the
same kind of field as `complete`): `later: true` is refused once with the reason, and a second one ends the run as a
failure — the request is never `answered` by a promise.

Disarm: drop the `cmd.later` branch in `conversation/manager/run._command` → red.
"""
from __future__ import annotations

from conversation.ports import Done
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
