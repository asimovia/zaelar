"""A task nobody carries is an orphan of the queue, read by the pulse's one sweep (V2-941 plan v2, Q1).

A running or pending row of a lane a live session carries (`worker`) that no session holds, no owner waits a turn
for, and that showed no sign of life (its beat, start, birth, or this boot) within `orphan_after_s` is said ONCE,
`queue/orphaned`. While the rule `orphans_end` is off (its first release) nothing more happens; on, the sweep ends it
through `circuit.settle` (its `task.ended` cleans what it left; a row whose end state already holds ends `done`), and
the pulse says ONE line keyed to it. A row a session carries, one waiting its turn, or a fresh one is never touched.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from memory import tasks_store as ts
from nucleo import queue
from nucleo.queue import lanes, sweep

OLD = 1000   # seconds without a sign of life: well past the budget


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    sweep._said.clear()
    monkeypatch.setattr(sweep, "_BORN", 0.0)
    yield
    sweep._said.clear()


def _rule(monkeypatch, ends: bool):
    real = queue.rule
    monkeypatch.setattr(queue, "rule", lambda key, default, now=None: ends if key == sweep.ORPHANS_END
                        else real(key, default, now))


def _said(monkeypatch) -> list[dict]:
    got = []
    real = queue._say
    monkeypatch.setattr(queue, "_say", lambda what, row, by, **x: (got.append({"what": what, "id": row.get("id"), **x}),
                                                                    real(what, row, by, **x)))
    return got


def _running(title: str, beat: float) -> str:
    tid = queue.add("worker", title)
    queue.signal(tid, "start", by="pulse")
    queue._store().queue_patch(tid, started_at=int(beat), created_at=int(beat), heartbeat_at=int(beat))
    return tid


def test_a_row_nobody_carries_is_said_once_and_only_logged_while_the_flag_is_off(monkeypatch):
    _rule(monkeypatch, False)
    events = _said(monkeypatch)
    now = time.time()
    dead = _running("w_dead", now - OLD)
    carried = _running("w_carried", now - OLD)
    fresh = _running("w_fresh", now - 5)
    assert queue.expired(now, {carried}) == []
    assert queue.expired(now + 60, {carried}) == []
    assert [e["id"] for e in events if e["what"] == "orphaned"] == [dead], "said once, only the one nobody carries"
    assert all(ts.task_get(t)["state"] == "running" for t in (dead, carried, fresh)), "log only: nothing ended"


def test_with_the_flag_on_an_orphan_ends_through_settle_and_a_waiter_keeps_its_row(monkeypatch):
    _rule(monkeypatch, True)
    ended = []
    from nucleo import circuit
    monkeypatch.setattr(circuit, "_state_event", lambda uid, state, trace: ended.append((uid, state)))
    now = time.time()
    dead = _running("w_dead", now - OLD)
    pend = queue.add("worker", "w_pending_waiter")
    queue._store().queue_patch(pend, created_at=int(now - OLD))
    loop = asyncio.new_event_loop()
    lanes._waiters[pend] = (loop, asyncio.Event(), None)  # its owner waits for its turn: it is carried
    try:
        got = queue.expired(now, set())
    finally:
        loop.close()
    assert [(r["id"], r["state"], r.get(sweep.ORPHANED)) for r in got] == [(dead, "failed", True)]
    assert ts.task_get(dead)["outcome"] == sweep.ORPHAN_OUTCOME
    assert ended == [(dead, "failed")], "ended by the one writer of an ending: its task.ended is published"
    assert ts.task_get(pend)["state"] == "running", "kept, and given the place the orphan left"
    assert queue.expired(now, set()) == []


def test_the_pulse_says_one_line_for_an_orphan_it_ended(monkeypatch):
    from nucleo import dispatch
    from nucleo.pulse import notices
    from nucleo.pulse.loop import OrchestratorLoop
    from voice.engine.core import langs
    _rule(monkeypatch, True)
    said = []

    async def _notify(title, text, *, key, kind="reminder", **k):
        said.append((text, key))
        return {"id": 1, "state": "spoken", "channel": "voice", "duplicate": False}
    monkeypatch.setattr(notices, "notify", _notify)
    monkeypatch.setattr(dispatch, "sync_state", lambda: None)
    monkeypatch.setattr(dispatch, "active_sessions", lambda: [])
    monkeypatch.setattr(dispatch, "unclosed_uids", lambda: set())
    now = time.time()
    dead = _running("w_tickets", now - OLD)

    async def _noop(*a, **k):
        return None
    asyncio.run(OrchestratorLoop(deliver=_noop)._supervise_workers(now))
    assert ts.task_get(dead)["state"] == "failed"
    assert said == [(langs.current_language().task_orphaned.format(goal="w_tickets"), f"task:{dead}:orphaned")]


def test_a_pending_orphan_whose_work_is_already_done_is_archived_done_once(monkeypatch):
    """F1 (operator, 2026-12-03, «Sí»): a pending row whose end state already holds — its worker did the job, then the
    relaunch never came — is archived `done` by the sweep, once. Disarm (`done` out of PENDING's jumps): refused, and
    settled again at every sweep."""
    _rule(monkeypatch, True)
    from nucleo.circuit import spec as _spec
    monkeypatch.setattr(_spec, "of_task", lambda uid: {"row": uid, "task_id": uid})
    monkeypatch.setattr(_spec, "attest", lambda e, now=None: True)
    events = _said(monkeypatch)
    now = time.time()
    tid = queue.add("worker", "w_done_before")
    queue._store().queue_patch(tid, created_at=int(now - OLD))
    got = queue.expired(now, set())
    assert [(r["id"], r["state"]) for r in got] == [(tid, "done")]
    assert queue.expired(now + 60, set()) == [] and ts.task_get(tid)["state"] == "done"
    assert [e for e in events if e["what"] == "refused"] == []
