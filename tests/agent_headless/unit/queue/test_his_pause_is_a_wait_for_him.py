"""His pause of one task is the wait for HIM, and his «go on» resumes it by id (V2-941 plan v2, Q5).

A pause is a signal of his on the row: `wait` for his answer with no question — the wait that already has a period,
a closing line and a sweep — and a live session of the row ends the way the host's stop ends one (`ended.PAUSED`:
nothing of an ending runs, what it produced is kept, the row is not settled). «Go on» is `back` by him, and with no
session of the row it is resumed by id (`resume_soon`), as an answer resumes it. Only a task of a lane a session
carries; a row that waits for something else is refused, saying what for. Neither the sweep nor the ⏻ touch a paused
row: it runs nothing and waits; past the answer period it is closed like any wait for him.
"""
from __future__ import annotations

import time

import pytest

from nucleo import circuit, dispatch, queue
from nucleo.circuit import ledger, waits
from nucleo.dispatch import control
from nucleo.workers import ended


@pytest.fixture
def resumed(monkeypatch):
    got = []
    from nucleo.cli import worker_api_resume
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda uid, entry, src="answer", mandate=None:
                        got.append((uid, src)) or 9)
    monkeypatch.setattr(dispatch, "_LOOP", None)
    return got


def _running(title: str = "w_flat") -> str:
    tid = queue.add("worker", title)
    queue.signal(tid, "start", by="pulse")
    return tid


class _Session:
    def __init__(self):
        self.stopped = []

    async def stop(self, *, grace: float = 3.0, reason: str = "operator"):
        self.stopped.append(reason)


def _with_session(monkeypatch, tid: str, session=None):
    from nucleo.workers.session_record import SessionRecord
    rec = SessionRecord(task_id="5", goal="w_flat")
    rec.uid, rec.session = tid, session
    monkeypatch.setitem(dispatch._SESSIONS, "5", rec)
    return rec


def test_his_pause_is_the_wait_for_him_and_its_process_ends_as_the_hosts_stop(resumed, monkeypatch):
    tid = _running()
    s = _Session()
    _with_session(monkeypatch, tid, s)
    assert control.pause_row(tid) == ""
    row = ledger.store().task_get(tid)
    assert (row["state"], row["waiting_for"], row.get("ask_id") or "") == ("waiting", waits.USER_ANSWER, "")
    assert s.stopped == [ended.PAUSED] and not ended.his_cancel(ended.PAUSED), "a pause is never his cancel"


def test_the_paused_session_ends_leaving_its_row_waiting_for_him_not_for_the_worker(monkeypatch):
    from nucleo.workers import session_finish
    from nucleo.workers.session_record import SessionRecord
    monkeypatch.setattr(ledger, "kept_result", lambda rec: None)
    tid = _running()
    control.pause_row(tid)                       # his pause writes the wait (and its deadline) before it stops
    rec = SessionRecord(task_id="6", goal="w_flat")
    rec.uid, rec.stop_reason = tid, ended.PAUSED
    assert session_finish.interrupted(rec) and session_finish._kept_for_restart(rec)
    row = ledger.store().task_get(tid)
    assert (row["waiting_for"], rec.waiting_on, rec.parked) == (waits.USER_ANSWER, waits.USER_ANSWER, True)
    assert row["deadline"] >= time.time() + 3600, "the answer's period, never the died worker's minute"


def test_go_on_is_back_by_him_and_a_resume_by_id_once(resumed, monkeypatch):
    tid = _running()
    assert control.pause_row(tid) == ""
    assert control.pause_row(tid, go_on=True) == ""
    assert ledger.store().task_get(tid)["state"] == "pending" and resumed == [(tid, "his_go_on")]
    assert control.pause_row(tid, go_on=True) == "not_paused"


def test_go_on_with_a_session_waiting_its_turn_only_puts_it_back(resumed, monkeypatch):
    tid = _running()
    control.pause_row(tid)
    _with_session(monkeypatch, tid)                       # a session already waits its turn: it runs it
    assert control.pause_row(tid, go_on=True) == "" and resumed == []


def test_only_a_carried_task_that_waits_for_nothing_else_is_paused(resumed):
    errand = queue.add("errand", "w_errand")
    assert control.pause_row(errand) == "not_open"
    timed = _running("w_timed")
    queue.signal(timed, "wait", by="owner", waiting_for="time")
    assert control.pause_row(timed) == "waits_for:time"


def test_the_sweep_never_takes_a_paused_row_for_an_orphan_and_its_period_closes_it(resumed, monkeypatch):
    from nucleo.queue import sweep
    monkeypatch.setattr(sweep, "_BORN", 0.0)
    tid = _running()
    old = int(time.time()) - 5000
    queue._store().queue_patch(tid, started_at=old, created_at=old, heartbeat_at=old)
    control.pause_row(tid)
    assert queue.expired(time.time(), set()) == [] and resumed == []
    later = time.time() + waits.answer_wait_s() + 60
    assert [r["id"] for r in ledger.expired_waits(later)] == [tid]
    row = ledger.store().task_get(tid)
    assert row["state"] == "cancelled" and circuit.ending_of(tid)["why"] == "paused_closed", "never «no answer»"


def test_the_act_reaches_it_by_its_number(resumed):
    from nucleo.conversation_host import acts_tasks
    tid = _running()
    num = ledger.store().task_get(tid)["num"]
    out = acts_tasks.run("pause", {"task": f"#{num}"})
    assert out.status == "ok" and out.data == {"task": f"#{num}", "paused": True}
    out = acts_tasks.run("pause", {"task": f"#{num}", "go_on": True})
    assert out.status == "ok" and out.data["paused"] is False and resumed == [(tid, "his_go_on")]


def test_a_pause_is_never_taken_for_a_question_and_his_words_leave_it_paused(resumed, monkeypatch):
    """P1: a pause waits for him but asks nothing. No door lists it as a question (his next words are never its
    answer, a boot never shows it again as one), OPEN says it is paused by him, and words to it by its number are
    written on it — it stays paused until his «go on»."""
    import asyncio
    from nucleo.conversation_host import open_block
    from nucleo.switchboard import board
    tid = _running()
    control.pause_row(tid)
    assert all(p.get("key") != tid for p in board.open_processes()), "nothing takes his next words as its answer"
    assert "PAUSED by him" in open_block.line(ledger.store().task_get(tid), time.time())
    asyncio.run(control.inject(tid, "w_and_a_balcony", his=True))
    assert ledger.store().task_get(tid)["state"] == "waiting" and resumed == []


def test_a_pause_that_expires_is_closed_saying_it_was_paused_never_that_he_was_asked(resumed, monkeypatch):
    """P2: the wait's own closing line assumes a question («it waited for your answer»): a pause closes with its own."""
    import asyncio
    from nucleo.pulse import notices
    from nucleo.pulse.loop import OrchestratorLoop
    from voice.engine.core import langs
    said = []

    async def notify(title, text, *, key="", **k):
        said.append(text)
        return {}
    monkeypatch.setattr(notices, "notify", notify)
    tid = _running("w_tickets")
    control.pause_row(tid)
    row = ledger.store().task_get(tid)
    monkeypatch.setattr(ledger, "expired_waits", lambda now=None: [{**row, "days": 7.0, "minutes": 10080}])
    monkeypatch.setattr(queue, "expired", lambda now, carried=None: [])

    async def _noop(*a, **k):
        return None
    asyncio.run(OrchestratorLoop(deliver=_noop)._close_expired_waits(time.time()))
    assert said == [langs.current_language().task_pause_expired.format(goal="w_tickets", days="7")]


def test_go_on_tells_the_worker_he_paused_it_never_that_its_process_died():
    """P3: the resumed session's re-brief says he paused it and said go on, and that his lines reach it."""
    from nucleo.cli import worker_api_resume
    row = {"id": "w-1", "title": "w_flat", "phase": "w_step", "waiting_for": waits.USER_ANSWER}
    text = worker_api_resume.rebrief(row, {"paused": True})
    assert "He PAUSED this task" in text and "stopped before finishing" not in text


def test_go_on_said_while_the_paused_session_ends_brings_it_back_once(resumed, monkeypatch):
    """The race: «go on» lands while the paused session is still ending (its record still there, so only `back`). The
    ending finds the row no longer waiting and resumes it by id — never writes the wait again over his «go on»."""
    from nucleo.workers import session_finish
    from nucleo.workers.session_record import SessionRecord
    monkeypatch.setattr(ledger, "kept_result", lambda rec: None)
    tid = _running()
    _with_session(monkeypatch, tid)
    control.pause_row(tid)
    assert control.pause_row(tid, go_on=True) == "" and resumed == [], "a record still there: only `back`"
    rec = SessionRecord(task_id="7", goal="w_flat")
    rec.uid, rec.stop_reason = tid, ended.PAUSED
    assert session_finish._kept_for_restart(rec)
    assert ledger.store().task_get(tid)["state"] == "pending" and resumed == [(tid, "his_go_on")]


@pytest.mark.parametrize("event", ["early", "cancel", "late_callback", "published", "stop"])
def test_continue_during_close_resumes_once_after_registry_removal(resumed, monkeypatch, event):
    import asyncio
    from unittest.mock import AsyncMock
    from nucleo.dispatch import session_steps

    tid = _running()
    rec = _with_session(monkeypatch, tid)
    rec.status = "running"
    if event in ("published", "stop"):
        from nucleo.workers import task_record
        task_record.said(tid, "hold")
        line, = task_record.take(tid, [])
        assert task_record.review(rec, {**line, "decision": "stop" if event == "stop" else "wait", "scope": "task"})["ok"]
        signal = queue.signal

        def publish(uid, what, **fields):
            moved = signal(uid, what, **fields)
            if what == "wait":
                assert not rec.parked and control.pause_row(uid, go_on=True) == ""
            return moved

        monkeypatch.setattr(queue, "signal", publish)
        assert ended.park_reviewed(rec)
    else:
        assert control.pause_row(tid) == ""
        rec.parked, rec.waiting_on = True, waits.USER_ANSWER
    monkeypatch.setattr(dispatch, "_remember_ended", lambda *a, **kw: None)
    monkeypatch.setattr(dispatch, "sync_state", lambda: None)
    callbacks = []
    if event == "late_callback":
        monkeypatch.setattr(control, "_on_loop", callbacks.append)
    if event not in ("published", "stop"):
        assert control.pause_row(tid, go_on=True) == ""
    assert not resumed
    if event == "cancel":
        assert queue.signal(tid, "cancelled", by="him")
    asyncio.run(session_steps.run_it_to_its_delivery(
        _dev=False, _dev_settings_path="", _wd="", brief=None, escalate=None, key="5", kind="research",
        nav_tid="", prompt="", rec=rec, req="", resume={}, session=AsyncMock(), trusted=False))
    for callback in callbacks:
        callback()
    assert resumed == ([] if event == "cancel" else [(tid, "his_go_on")])
