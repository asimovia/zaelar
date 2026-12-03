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

from nucleo import dispatch, queue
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
    assert ledger.store().task_get(tid)["state"] == "cancelled"


def test_the_act_reaches_it_by_its_number(resumed):
    from nucleo.conversation_host import acts_tasks
    tid = _running()
    num = ledger.store().task_get(tid)["num"]
    out = acts_tasks.run("pause", {"task": f"#{num}"})
    assert out.status == "ok" and out.data == {"task": f"#{num}", "paused": True}
    out = acts_tasks.run("pause", {"task": f"#{num}", "go_on": True})
    assert out.status == "ok" and out.data["paused"] is False and resumed == [(tid, "his_go_on")]
