"""What he asked to HEAR is the answer: the reply of a run whose last act started a sound is written, never spoken
(node 13.196). The operator, 2026-11-26: «the moment I say put on a list, a song, a video — and you get it — the agent
goes completely quiet and lets me listen». An act says so on its receipt (`says: sound`, set by the host for an action
its manifest declares as starting a production); an act that failed, or one that did not sound, is spoken as always.
"""
from __future__ import annotations

from conversation.ports import SOUND, Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness


def _run(store, receipts: list[ToolResult]):
    h = Harness(store, grace=False)
    it = iter(receipts)
    real = h.tools.call

    async def call(name, args, **kw):
        await real(name, args, **kw)
        return next(it)
    h.tools.call = call
    acts = [ToolCall(f"a{i}", "agenda_add", {"what": f"w{i}"}) for i in range(len(receipts))]
    h.model.default = lambda ids: [*acts, reply("w9", complete=True), Done()]
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(3000)
    return [sorted(o.channels) for o in h.mouth.orders if o.origin == "reply"]


def _ok(**data):
    return ToolResult("ok", data={"tool": "agenda_add", **data}, receipt={"delivered": True})


def test_the_reply_after_a_started_sound_is_written_and_not_spoken(store):
    assert _run(store, [_ok(says=SOUND, done="started")]) == [["text"]]


def test_an_act_that_did_not_sound_is_spoken_as_always(store):
    assert _run(store, [_ok(done="met")]) == [["text", "voice"]]


def test_a_sound_then_an_act_that_failed_is_spoken(store):
    """Only the LAST act counts: what failed after the song started is something he must hear."""
    assert _run(store, [_ok(says=SOUND, done="started"), ToolResult("rejected", data={"reason": "w0"})]) == [["text", "voice"]]
