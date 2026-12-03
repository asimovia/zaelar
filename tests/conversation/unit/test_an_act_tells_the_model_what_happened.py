"""An act tells the model what happened, and a run that acted never says it lost the answer (node 13.145, C4).

A widget act's receipt carries back what the card's door answered — its result, bounded — and, refused, WHY (the card's
own sentence when it has one, else its reason): acting blind, the model repeated a refused act to its step cap. A run
that hits its step cap hands the rest to a TASK — the host's own `start_task` with his words and every step it made —
and he hears the line of a long piece of work, never «I ran out of steps» (the operator, 2026-11-22).
"""
from __future__ import annotations

import pytest

from conversation.config import Config
from conversation.ports import Done, ToolCall
from conversation.testing.fakes import FixedWords
from nucleo.conversation_host import acts_widget
from tests.conversation.unit.convkit import Harness


def test_the_receipt_carries_the_result_and_why_it_was_refused(monkeypatch):
    from nucleo.request import refusal_line
    monkeypatch.setattr(refusal_line, "speakable", lambda card, res: "w_no such day" if res.get("say") else "")
    ok = acts_widget.receipt("w_agenda", {"ok": True, "id": 7, "rows": list(range(20))}, True)
    assert ok["id"] == 7 and len(ok["rows"]) == acts_widget.RECEIPT_ITEMS + 1 and "why" not in ok
    said = acts_widget.receipt("w_agenda", {"ok": False, "say": "w_key", "error": "w_bad_day"}, False)
    assert said["why"] == "w_no such day" and said["error"] == "w_bad_day" and said["says"] == "door"
    bare = acts_widget.receipt("w_agenda", {"ok": False, "error": "w_bad_day"}, False)
    assert bare["why"] == "w_bad_day" and "says" not in bare, "a reason written for the model is never the door's line"


def test_a_large_answer_is_cut_to_the_cap_keeping_what_it_said_and_why(monkeypatch):
    from nucleo.request import refusal_line
    why = "w_" + "the card names its reason in full " * 60
    monkeypatch.setattr(refusal_line, "speakable", lambda card, res: why)
    rows = [{f"w_f{i}": "w_" + "x" * 300 for i in range(12)} for _ in range(40)]
    big = {"ok": False, **{f"w_extra{i}": "w_" + "y" * 390 for i in range(30)}, "rows": rows, "message": "w_saved 40"}
    got = acts_widget.receipt("w_card", big, False)
    assert got["message"] == "w_saved 40" and got["why"] == why, "its answer and its reason survive the cut"
    assert acts_widget._size({k: v for k, v in got.items() if k != "why"}) <= acts_widget.RECEIPT_MAX
    assert got[acts_widget.CUT] > 0, "a cut receipt says how many of its fields were cut"
    flat = acts_widget._bounded({f"w_k{i}": i for i in range(20)})
    assert flat[acts_widget.CUT] == 20 - acts_widget.RECEIPT_ITEMS, "a cut level says so too"


def test_a_field_that_does_not_fit_is_shrunk_never_dropped():
    """A view's answer (`view_data`-shaped): its first field keeps its first items, the whole under the cap."""
    rows = [{"w_from": f"w_person {i}", "w_subject": "w_" + "s" * 200, "w_body": "w_" + "b" * 900} for i in range(40)]
    view = {"ok": True, "result": {"w_items": rows, "w_total": 40}, "w_folder": "w_inbox",
            **{f"w_panel{i}": {"w_rows": rows} for i in range(5)}}
    got = acts_widget.receipt("w_mail", view, True)
    assert acts_widget._size(got) <= acts_widget.RECEIPT_MAX
    first = got["result"]
    shown = first if isinstance(first, str) else str(first)
    assert "w_person 0" in shown and "w_person 1" in shown, "its first field keeps its first items"
    assert got.get("w_folder") == "w_inbox" or got.get(acts_widget.CUT), "what does not fit is counted, not hidden"


def test_what_an_act_answered_backs_a_figure_as_a_read_does(monkeypatch):
    """Live 2026-11-23 (run_9x000017): «which test groups did you create?» — `show_view` answered 4 groups with their
    counts, and every reply was refused (`reply_blocked`, `value`) because an act's answer carried no evidence."""
    import asyncio
    from conversation.manager import claims
    from nucleo.acts import data_ops, frontend
    from widgets import actions as wactions
    monkeypatch.setattr(acts_widget, "_widget_target", lambda a: ("w_mensajeria", "show_view", {}))
    monkeypatch.setattr(frontend, "action_mode_now", lambda *a: wactions.FAST)
    async def answer(*a, **k):
        return {"ok": True, "result": {"count": 4, "chats": [{"name": "w_group a", "count": 1}]}}
    monkeypatch.setattr(data_ops, "dispatch_and_report", answer)
    monkeypatch.setattr(acts_widget, "_on_engine_loop", lambda coro: coro)
    monkeypatch.setattr(acts_widget, "_mount", lambda *a: None)
    monkeypatch.setattr(acts_widget, "on_screen", lambda card: True)
    res = asyncio.run(acts_widget.widget_act({}, "x1"))
    (ev,) = res.evidence
    for said in (4, 1):
        assert claims.mismatch(claims.Claim("", "", "", "", said, ev.id), ev) is None, said


def _cap(store, tool):
    h = Harness(store, grace=False, config=Config(max_steps=3))
    h.conv.words = FixedWords()
    h.model.default = lambda ids: [ToolCall(f"c{len(h.model.calls)}", tool, {"q": "w1"}), Done()]
    h.typed("w1", 0)
    h.settle(3000)
    last = [r for r in h.model.calls[-1].prompt.steps if r[0].call_id == "steps"] if h.model.calls else []
    return [o.text for o in h.mouth.orders], [c for c in h.tools.calls if c[0] == "task.start"], last


@pytest.mark.parametrize("tool", ["agenda_add", "search"])
def test_a_run_at_its_step_cap_says_what_it_did_and_opens_no_task(store, tool):
    """Its last step is offered no call and told to say what it did and what is still to do (`STEPS_DONE`); a run that
    calls past it ends in the language's own line — never a task opened for him by the cap (operator, 2026-11-22).
    Its line follows what landed (CRIT-CT9, node 13.200, since #355): only reads → the «I lost that» line; an act that
    went out → the host's line of its receipts (`Words.acted`), never «say it again» over an act already done."""
    from conversation.manager import act
    said, opened, last = _cap(store, tool)
    assert said == (["w_acted agenda_add:? rest:not_done"] if tool == "agenda_add" else ["w_lost"]) and opened == [], said
    assert last and "what you did and what is still to do" in str(last[0][1].data), "the last step says so"
    assert act.STEPS_DONE.endswith("what is still to do")


def test_a_cards_own_question_keeps_its_mark_as_the_host_hands_it_over():
    """A refused act whose card asks for what it lacks (`verdict: asked`, its sentence marked `says: door`) reaches the
    manager with the mark: the question claims nothing done, so the host's `_unsaid` leaves it. Any other line of an
    act not read back met still goes. Disarm: drop the `verdict` test in `acts._unsaid` → the question is reworded
    by the model («Monday at five is set — but what should it say?», sandbox bench 2026-12-01)."""
    from conversation.ports import ToolResult
    from nucleo.conversation_host import acts
    asks = acts._unsaid(ToolResult("refused", data={"verdict": "asked", "why": "w_what?", "says": "door", "done": "unmet"}))
    assert asks.data.get("says") == "door"
    done_line = acts._unsaid(ToolResult("refused", data={"why": "w", "say": "w_set", "says": "door", "done": "unmet"}))
    assert "says" not in done_line.data and "say" not in done_line.data
