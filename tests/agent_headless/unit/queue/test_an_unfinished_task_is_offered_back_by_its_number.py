"""A task whose end state does not hold ends UNFINISHED, stays in OPEN by its #n for its declared window, and «go on»
is that row reopened by its number — never a new task bound to whatever his words name (INI-083 N2).

The class (navigation pass 2): a build closed `done` with nothing installed; his «sigue con lo que faltaba» opened a NEW
row, which bound itself to the widget `clock` because a reader matched his words against his widgets, and the draft was
lost. Three owners, each general:
  · `circuit.settle`, the one writer of endings: a row closed `done` while its end state still owes its receipt is
    archived failed, verdict `unmet` — whatever path closed it, whatever the receipt is (a widget's install, a booking);
  · `workers.ended.REOPEN_GRACE_S` declares `unfinished` with its window; `queue.recent` (OPEN) reads it, so the row
    is offered back by its #n, and `task_say(#n)` reopens THAT row (`circuit.reopen.on_words`);
  · `acts_life.born_with`: which widget a build or change is about is the id its call names — a request read alone
    binds none.
"""
from __future__ import annotations

import time

import pytest

from memory import tasks_store as ts
from nucleo import circuit, queue
from nucleo.circuit import spec
from nucleo.conversation_host import acts_life, open_block
from nucleo.request import kind as _kind
from nucleo.workers import ended, workdir

HOUR = 3600.0


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    from memory import api as memory
    from nucleo import dispatch
    monkeypatch.setattr(memory, "write", lambda *a, **k: None)
    monkeypatch.setattr(dispatch, "_SESSIONS", {}, raising=False)
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))


def _owing(title: str, receipt: str) -> str:
    """A running task whose declared end state needs a receipt (`spec.RECEIPT`) written after it began."""
    tid = queue.add("worker", title, goal=title)
    queue.signal(tid, "start", by="pulse")
    spec.persist(tid, {"task_id": tid, "born": time.time() - 60, "done_when": {spec.RECEIPT: receipt}})
    return tid


@pytest.mark.parametrize("title, receipt", [("w_navigation widget", "widget_installed"),   # a build
                                            ("w_table for four at 21:00", "booked")])        # anything else that owes one
def test_a_row_closed_done_while_it_owes_its_receipt_ends_unfinished(title, receipt):
    tid = _owing(title, receipt)
    circuit.settle(row=tid, verdict="unverifiable", outcome="w_done, unverified")        # a path that says «done»
    row = ts.task_get(tid)
    assert row["state"] == "failed" and ended.archived_end(row) == ended.UNFINISHED
    paid = _owing(title, receipt)
    from nucleo.circuit import ledger
    ledger.store().artifact_put(paid, receipt, {"at": time.time()})                       # its receipt came: done
    circuit.settle(row=paid, verdict="met", outcome="w_installed")
    assert ts.task_get(paid)["state"] == "done" and ended.archived_end(ts.task_get(paid)) == "done"


def test_an_unfinished_task_stays_in_OPEN_by_its_number_for_its_window_and_no_other_ending_does():
    now = time.time()
    unfinished = _owing("w_navigation widget", "widget_installed")
    circuit.settle(row=unfinished, verdict="unverifiable")
    failed = queue.add("worker", "w_a search that died", goal="x")
    queue.signal(failed, "start", by="pulse")
    circuit.settle(row=failed, state="failed", outcome="w_crashed")
    done = queue.add("worker", "w_a report", goal="x")
    queue.signal(done, "start", by="pulse")
    circuit.settle(row=done, state="done", outcome="w_here it is")
    three_hours = now + 3 * HOUR                         # past the recent window, inside the unfinished one
    assert [r["id"] for r in queue.recent(three_hours)] == [unfinished]
    n = ts.task_get(unfinished)["num"]
    assert open_block.ended(ts.task_get(unfinished), three_hours).startswith(f"#{n} · worker · ended unfinished (")
    assert queue.recent(now + ended.UNFINISHED_KEPT_S + 60) == [], "its window is declared, and it ends"


def test_its_window_ends_while_what_it_made_is_still_kept():
    """How long an unfinished draft is kept: its task's working folder lives `workdir._TTL_S` after its last write; the
    row is offered back for a shorter window, so «go on» never reopens a row whose draft was reaped."""
    assert ended.REOPEN_GRACE_S[ended.UNFINISHED] == ended.UNFINISHED_KEPT_S < workdir._TTL_S


@pytest.mark.parametrize("request_, widget", [("sigue con lo que faltaba", "clock"),
                                              ("pick up where you left off on the clock", "clock")])
def test_a_continuation_binds_no_widget_its_words_happen_to_name(monkeypatch, request_, widget):
    """«Go on» is not a widget of his: a build or a change is about the id its call names, never one a reader finds in
    his words (the pass bound «sigue» to `clock`). Named by the call, it is that one."""
    from widgets import read as widget_read, runtime
    monkeypatch.setattr(runtime, "identify", lambda request, *a, **k: {"match": widget})   # a reader that WOULD name it
    monkeypatch.setattr(widget_read, "resolve", lambda named: named if named == widget else None)
    ctx = {_kind.KEY: {"choice": _kind.CHANGE}}
    assert acts_life.born_with(ctx, {"kind": _kind.CHANGE, "request": request_}) == ctx
    named = acts_life.born_with(ctx, {"kind": _kind.CHANGE, "request": request_, "widget": widget})
    assert named["widget"] == widget and named["kind"] == "code"
