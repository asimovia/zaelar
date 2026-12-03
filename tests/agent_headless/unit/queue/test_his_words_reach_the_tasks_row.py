"""His words to a task reach its ROW, whatever carries it (V2-941 plan v2, Q4a).

Words to a task are written on its row first (`said_mid_task`, with their author), always; a session of the row takes
them as before. With nothing carrying it (`sweep.carries`), HIS words bring it back by id — the died-worker path,
`resume_soon`, one relauncher — and the new worker reads them from the row; a row in its died-worker pause only gets
them written (its resume carries them); our own note never relaunches a row. The row door is by id only: a phrase
that resolves no live session does what it did. A second session for a task already waiting its turn leaves what it
brought of HIS on the row and says so (`queue/left`), never a silent cancel. His `task_say` to an open task no process
lists goes to that door; a redirect whose fast pass fails goes on as the worker it would have been.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from nucleo import dispatch, queue
from nucleo.circuit import ledger
from nucleo.dispatch import control
from nucleo.workers import task_record

OLD = 1000


@pytest.fixture
def resumed(monkeypatch):
    got = []
    from nucleo.cli import worker_api_resume
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda uid, entry, src="answer", mandate=None:
                        got.append((uid, src)) or 77)
    monkeypatch.setattr(dispatch, "unclosed_uids", lambda: set())
    from nucleo.queue import sweep
    monkeypatch.setattr(sweep, "_BORN", 0.0)      # past the boot's own relaunch window
    monkeypatch.setattr(sweep, "_brought", {})
    return got


def _running(title: str) -> str:
    tid = queue.add("worker", title)
    queue.signal(tid, "start", by="pulse")
    old = int(time.time() - OLD)
    queue._store().queue_patch(tid, started_at=old, created_at=old, heartbeat_at=old)
    return tid


def _said(uid: str) -> list[tuple[str, str]]:
    return [(r["text"], r["source"]) for r in ledger.store().artifact_get(uid, task_record.SAID_SLOT) or []]


def test_his_words_to_a_row_nobody_carries_are_written_and_bring_it_back_once(resumed):
    tid = _running("w_flat")
    assert asyncio.run(control.inject(tid, "w_and_a_balcony", his=True)) == ["resumed"]
    assert _said(tid) == [("w_and_a_balcony", "operator")] and resumed == [(tid, "his_words")]


def test_our_own_note_to_such_a_row_is_written_as_ours_and_relaunches_nothing(resumed):
    tid = _running("w_flat")
    assert asyncio.run(control.inject(tid, "w_engine_note")) == []
    assert _said(tid) == [("w_engine_note", "system")] and resumed == []


def test_a_row_in_its_died_worker_pause_only_gets_them_written(resumed):
    from nucleo.circuit import waits
    tid = _running("w_flat")
    queue.signal(tid, "wait", by="owner", waiting_for=waits.WORKER)
    asyncio.run(control.inject(tid, "w_more", his=True))
    assert _said(tid) == [("w_more", "operator")] and resumed == [], "its resume carries them: one relauncher"


def test_a_row_a_session_carries_takes_them_through_that_session(resumed, monkeypatch):
    from nucleo.workers.session_record import SessionRecord
    tid = _running("w_flat")
    rec = SessionRecord(task_id="9", goal="w_flat")
    rec.uid = tid
    monkeypatch.setitem(dispatch._SESSIONS, "9", rec)
    monkeypatch.setattr(dispatch._sheets, "recheck_rows", lambda *a, **k: None)
    assert asyncio.run(control.inject(tid, "w_more", his=True)) == ["9"]
    assert [(i.text, i.source) for i in rec.injects] == [("w_more", "operator")] and resumed == []
    assert _said(tid) == [("w_more", "operator")], "written once, on the row"


def test_a_phrase_that_names_no_session_never_reaches_a_row(resumed, monkeypatch):
    tid = _running("w_flat in w_leeds")
    monkeypatch.setattr(dispatch, "resolve_sessions", lambda q: [])
    assert asyncio.run(control.inject("w_flat in w_leeds", "w_more", his=True)) == []
    assert _said(tid) == [] and resumed == []


def test_a_second_session_leaves_his_words_on_the_row_and_says_so(monkeypatch):
    from nucleo.dispatch import session
    from nucleo.queue import lanes
    from nucleo.workers.session_record import Inject, SessionRecord
    said = []
    real = queue._say
    monkeypatch.setattr(queue, "_say", lambda what, row, by, **x: (said.append((what, x)), real(what, row, by, **x)))
    tid = queue.add("worker", "w_flat")
    loop = asyncio.new_event_loop()
    lanes._waiters[tid] = (loop, asyncio.Event(), None)            # the first session waits its turn
    try:
        with pytest.raises(lanes.Left) as left:
            loop.run_until_complete(lanes.my_turn(tid))
    finally:
        loop.close()
    assert left.value.second
    rec = SessionRecord(task_id="10", goal="w_flat")
    rec.injects = [Inject(text="w_his_line", ts=0.0), Inject(text="w_our_note", ts=0.0, source="system")]
    task_record.left_second(tid, rec, "w_his_answer")
    assert _said(tid) == [("w_his_answer", "operator"), ("w_his_line", "operator")]
    assert [x["carried"] for what, x in said if what == "left"] == [2]
    other = queue.add("worker", "w_other")
    task_record.left_second(other, SessionRecord(task_id="11", goal="w_other"), "")
    assert _said(other) == [] and [x["carried"] for what, x in said if what == "left"][-1] == 0


def test_his_task_say_to_an_open_task_no_process_lists_goes_to_its_row(monkeypatch):
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.switchboard import board
    tid = _running("w_flat")
    num = ledger.store().task_get(tid)["num"]
    relayed = []
    monkeypatch.setattr(board, "open_processes", lambda: [])
    monkeypatch.setattr(routing, "said", lambda: "w_and_a_balcony")
    monkeypatch.setattr(dispatch, "relay_his_words", lambda which, words: relayed.append((which, words)) or True)
    out = acts_tasks._say_one(f"#{num}", {})
    assert out.status == "ok" and relayed == [(tid, "w_and_a_balcony")]
    assert "delivered" not in out.data and out.data["note"] == acts_tasks.NOTED, "noted on it, never «passed on»"


def test_a_redirect_whose_fast_pass_fails_goes_on_as_its_worker(monkeypatch):
    from nucleo.acts import errand, search_sheet
    from nucleo.request import append
    sent = []

    def boom(*a, **k):
        raise RuntimeError("w_down")
    monkeypatch.setattr(search_sheet, "fast_pass", boom)
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context=None: sent.append((request, context)))
    asyncio.run(append._rerun("w_cheaper ones", "w_sheet", {"trace": "w_t"}))
    assert sent == [("w_cheaper ones", {"trace": "w_t", "sheet": "w_sheet"})]


def test_words_written_inside_the_grace_are_come_back_for_by_the_sweep_once(resumed):
    """R1: inside the carrier's grace (a relay or the boot's relaunch may be on its way) his words are only written; if
    no carrier ever shows, the sweep comes back for them — the same rule, late — once per line, flag or no flag."""
    tid = _running("w_flat")
    fresh = int(time.time())
    queue._store().queue_patch(tid, heartbeat_at=fresh)
    assert asyncio.run(control.inject(tid, "w_and_a_balcony", his=True)) == [] and resumed == []
    later = time.time() + 600
    queue.expired(later, set())
    queue.expired(later + 60, set())
    assert resumed == [(tid, "his_words")], "one relaunch for his line, never two"


def test_with_orphans_ending_on_a_row_brought_back_is_not_ended_in_the_same_pass(resumed, monkeypatch):
    """R4: the sweep that resumes a row for his words never also says it an orphan and ends it in that pass — the
    session it launched would find it archived."""
    from nucleo.queue import sweep
    real = queue.rule
    monkeypatch.setattr(queue, "rule", lambda key, default, now=None: True if key == sweep.ORPHANS_END
                        else real(key, default, now))
    said = []
    real_say = queue._say
    monkeypatch.setattr(queue, "_say", lambda what, row, by, **x: (said.append(what), real_say(what, row, by, **x)))
    tid = _running("w_flat")
    from nucleo.workers import task_record
    task_record.said(tid, "w_and_a_balcony", "operator")
    assert queue.expired(time.time(), set()) == []
    assert resumed == [(tid, "his_words")] and ledger.store().task_get(tid)["state"] == "running"
    assert "orphaned" not in said


def test_an_errand_and_a_row_waiting_for_a_time_are_not_brought_back(resumed):
    """R3: the row door is the carried lanes' — an errand's row is not reached by it; a row that waits (for a time, a
    reply, its died worker) gets his words written and is resumed by what it waits for, never relaunched now."""
    from nucleo.conversation_host import acts_tasks
    errand = queue.add("errand", "w_errand")
    assert asyncio.run(control.inject(errand, "w_more", his=True)) == [] and _said(errand) == []
    assert acts_tasks._say_one(errand, {}).data.get("reason") == "not_open"
    timed = _running("w_timed")
    queue.signal(timed, "wait", by="owner", waiting_for="time")
    asyncio.run(control.inject(timed, "w_more", his=True))
    assert _said(timed) == [("w_more", "operator")] and resumed == []
