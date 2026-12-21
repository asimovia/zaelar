"""A door with its own dialogue answers him in its own words, never the model's (node 13.151, C1 b).

The send owner asks and confirms a message itself: its line came back to the model as data and the model reworded it,
so the confirmation that sounded never ended in the draft's `confirm_line` and his first «yes» was refused. Now the
RESULT says it (`{"say": line, "says": "door"}`): whatever act reached the owner — the message act or a widget's
message act — the run publishes that line as is, with origin `door`, asks the model nothing more, and names any call
of the same answer it therefore never ran.

A door that only REPORTS what its act did (the bulk close's receipt: no question waits on him) is said as is too when
it is all the answer held; when the same answer holds another call, his sentence asked for more than that act, and the
run goes on (INI-042, mobile session of 2026-12-01: «close everything and send a message to …» closed, said «nothing
is left on screen» and dropped the message).
"""
from __future__ import annotations

import asyncio

from conversation.ports import Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness

LINE = "W_Ana: «w_goodnight». w_send it?"


def test_a_doors_line_is_published_as_is_and_the_model_is_not_asked_again(store):
    h = Harness(store, grace=False)
    h.tools.answers["task.start"] = ToolResult("ok", data={"asked": LINE, "ask_id": "w_a1", "ask_gen": "gen-1", "says": "door"})   # its door ASKS
    h.model.default = lambda ids: ([ToolCall("c1", "task.start", {"to": "w_ana"}), ToolCall("c2", "agenda_add", {}),
                                    Done()] if len(h.model.calls) == 1 else [reply("w_shall I send it?"), Done()])
    h.typed("w_tell ana goodnight", 0)
    h.settle(3000)
    assert [o.text for o in h.mouth.orders] == [LINE] and len(h.model.calls) == 1
    assert (h.mouth.orders[0].asks, h.mouth.orders[0].ask_gen) == ("w_a1", "gen-1")
    assert ("conv_run", "door") in {(k, p.get("command")) for k, _lab, p in h.tel.events if isinstance(p, dict)}
    skipped = [p for k, _lab, p in h.tel.events if isinstance(p, dict) and p.get("command") == "door_skipped"]
    assert skipped and skipped[0]["tools"] == ["agenda_add"] and [c[0] for c in h.tools.calls] == ["task.start"]


def test_an_act_whose_result_is_no_door_line_is_answered_by_the_model(store):
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"say": "w_not a door"})
    h.model.default = lambda ids: ([ToolCall("c1", "agenda_add", {"title": "w_x"}), Done()]
                                   if len(h.model.calls) == 1 else [reply("w9"), Done()])
    h.typed("w1", 0)
    h.settle(3000)
    assert [o.text for o in h.mouth.orders] == ["w9"]


class _HangsAfterTheAct:
    """A provider that calls the door's act and then holds its stream (the model's call has no deadline, INI-103-T2)."""

    def __init__(self):
        self.calls = []

    async def stream(self, prompt, tools, *, run_id, model_id):
        self.calls.append(model_id)
        yield ToolCall("c1", "task.start", {"to": "w_ana"})
        await asyncio.sleep(10)
        yield ToolCall("c2", "agenda_add", {})


def test_a_provider_late_after_the_doors_line_never_fails_the_answered_run(store, monkeypatch):
    from conversation.manager import before_model
    monkeypatch.setattr(before_model, "DRAIN_S", 0.05)
    h = Harness(store, grace=False)
    h.conv.model = _HangsAfterTheAct()
    h.tools.answers["task.start"] = ToolResult("ok", data={"say": LINE, "says": "door"})
    h.typed("w_tell ana goodnight", 0)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == [LINE], "one line, the owner's: no «I lost that» after it"
    assert [lab for lab, _p in h.closes()] == ["answered"], "the batch is answered once, never failed after"
    skipped = [p for k, _lab, p in h.tel.events if isinstance(p, dict) and p.get("command") == "door_skipped"]
    assert skipped and skipped[0]["tools"] == ["unknown"]


def test_the_look_after_a_doors_line_is_short_though_the_stream_has_no_deadline(store, monkeypatch):
    """The rest of the stream is read for a short look only (`DRAIN_S`) — the model's stream itself has no deadline
    (INI-103-T2): past the look, what it would have asked is «unknown» and his next sentence is not kept waiting."""
    import time

    from conversation.manager import before_model
    monkeypatch.setattr(before_model, "DRAIN_S", 0.05)
    h = Harness(store, grace=False)                    # the stream would hold 10 s for its next event
    h.conv.model = _HangsAfterTheAct()
    h.tools.answers["task.start"] = ToolResult("ok", data={"say": LINE, "says": "door"})
    t0 = time.monotonic()
    h.typed("w_tell ana goodnight", 0)
    h.settle(2000)
    assert time.monotonic() - t0 < 2 and [o.text for o in h.mouth.orders] == [LINE]
    skipped = [p for k, _lab, p in h.tel.events if isinstance(p, dict) and p.get("command") == "door_skipped"]
    assert skipped and skipped[0]["tools"] == ["unknown"]


def test_a_doors_line_whose_effect_is_not_read_back_is_the_models_to_tell(store):
    h = Harness(store, grace=False)
    h.tools.answers["task.start"] = ToolResult("ok", data={"say": LINE, "says": "door", "done": "unmet"})
    h.model.default = lambda ids: ([ToolCall("c1", "task.start", {}), Done()] if len(h.model.calls) == 1
                                   else [reply("w_said by the model"), Done()])
    h.typed("w0", 100)
    h.settle(3000)
    assert [o.text for o in h.mouth.orders] == ["w_said by the model"]


ASK = "W_what should I remind you about?"


def test_an_act_whose_door_asks_says_its_question_as_is(store):
    """INI-042 H6, measured on a sandbox with the real model: the card refused a reminder with no «what» (`verdict:
    asked`, its question in `why`) and the model said «Monday at five is set. What should I remind you about?» — a set
    reminder that did not exist. The door's question ends the run as it is; the model is not asked to word it."""
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ToolResult("rejected", data={"verdict": "asked", "why": ASK, "says": "door",
                                                                 "done": "unmet"})
    h.model.default = lambda ids: ([ToolCall("c1", "agenda_add", {"title": ""}), Done()]
                                   if len(h.model.calls) == 1 else [reply("w_monday at five is set. " + ASK), Done()])
    h.typed("w_set a reminder for monday at five", 0)
    h.settle(3000)
    assert [o.text for o in h.mouth.orders] == [ASK] and len(h.model.calls) == 1


def test_a_refused_act_that_does_not_ask_is_still_the_models_to_tell(store):
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ToolResult("rejected", data={"verdict": "unmet", "why": "w_it refused"})
    h.model.default = lambda ids: ([ToolCall("c1", "agenda_add", {"title": ""}), Done()]
                                   if len(h.model.calls) == 1 else [reply("w_it did not take it"), Done()])
    h.typed("w_x", 0)
    h.settle(3000)
    assert [o.text for o in h.mouth.orders] == ["w_it did not take it"]


def test_an_asked_refusal_with_no_sentence_of_the_card_is_never_said_raw(store):
    """Sandbox bench 2026-12-01: the notice's gate refused with `verdict: asked` and only its reason for the model
    («no moment to ring at») — no sentence of the card's — and that reason was his whole answer, in English, in a
    Spanish conversation. Only the card's own sentence (`says: door`) is said as it is. Disarm: drop the `says` test
    in `act._one` → the raw reason is what the mouth says."""
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ToolResult("rejected", data={"verdict": "asked", "why": "w_raw reason",
                                                                 "error": "w_raw reason", "done": "unmet"})
    h.model.default = lambda ids: ([ToolCall("c1", "agenda_add", {"title": ""}), Done()]
                                   if len(h.model.calls) == 1 else [reply("w_when should it ring?"), Done()])
    h.typed("w_x", 0)
    h.settle(3000)
    assert [o.text for o in h.mouth.orders] == ["w_when should it ring?"]


RECEIPT = "W_youtube closed. w_nothing is left on screen."


def _closes_and_more(h, first_answer):
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"op": "close", "say": RECEIPT, "says": "door", "done": "met"})
    h.tools.answers["task.start"] = ToolResult("ok", data={"task": "#1"})
    h.model.default = lambda ids: (first_answer if len(h.model.calls) == 1 else [reply("w_closed, and the message is on its way"), Done()])
    h.typed("w_close everything and send a message to w_ana", 0)
    h.settle(3000)
    return {p.get("command") for k, _lab, p in h.tel.events if k == "conv_run" and isinstance(p, dict)}


def test_a_door_that_only_reports_does_not_end_an_answer_that_holds_another_call(store):
    """Disarm: end the run on any door line (`run._steps`, drop the `more()` look) → the second act never runs and the
    receipt is all he hears."""
    h = Harness(store, grace=False)
    commands = _closes_and_more(h, [ToolCall("c1", "agenda_add", {"title": "w_x"}), ToolCall("c2", "task.start", {"to": "w_ana"}), Done()])
    assert [c[0] for c in h.tools.calls] == ["agenda_add", "task.start"], "both acts of his sentence ran"
    assert [o.text for o in h.mouth.orders] == ["w_closed, and the message is on its way"] and len(h.model.calls) == 2
    assert "door_goes_on" in commands and "door" not in commands and "door_skipped" not in commands


def test_a_door_that_only_reports_and_is_all_the_answer_held_is_still_said_as_is(store):
    h = Harness(store, grace=False)
    commands = _closes_and_more(h, [ToolCall("c1", "agenda_add", {"title": "w_x"}), Done()])
    assert [o.text for o in h.mouth.orders] == [RECEIPT] and len(h.model.calls) == 1 and "door" in commands


def test_the_usage_read_during_the_look_is_still_counted(store):
    """The look ahead reads past the stream's `Done` to find the next call: what it read is handed on, in order."""
    h = Harness(store, grace=False)
    _closes_and_more(h, [ToolCall("c1", "agenda_add", {"title": "w_x"}), Done(), ToolCall("c2", "task.start", {"to": "w_ana"})])
    done = [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "model_done"]
    assert len(done) == 1, "the first answer's own (the second answer's order ends the run before its)"
    assert [c[0] for c in h.tools.calls] == ["agenda_add", "task.start"]


def test_a_waiting_question_without_text_stops_the_turn(store):
    h = Harness(store, grace=False)
    h.tools.answers["task.start"] = ToolResult("ok", data={"asked": "", "ask_id": "waiting", "says": "door"})
    h.model.default = lambda ids: [ToolCall("c1", "task.start", {"to": "w_ana"}),
                                   ToolCall("c2", "agenda_add", {}), Done()]
    h.typed("w_tell ana goodnight", 0)
    h.settle(3000)
    assert [c[0] for c in h.tools.calls] == ["task.start"]
    assert len(h.model.calls) == 1
