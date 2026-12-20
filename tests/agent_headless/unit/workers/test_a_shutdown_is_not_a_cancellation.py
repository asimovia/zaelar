"""V2-877 #2 — a shutdown is not a cancellation: a worker the HOST stops leaves its place the way a crash does.

A clean stop mid-task (SIGTERM — the same `should_exit` path as the idle stop's exit) used to emit
`worker.cancelled reason=shutdown` and settle the row `cancelled` (terminal): nothing resumed, and the chat box's
reopen said «Nothing was kept to open». Only HIS cancel ends a task; the host stopping is declared data
(`workers/ended.SHUTDOWN`), read by the session's ending (`session_finish.interrupted`).

These drive a REAL `WorkerSession` over a backend that runs until it is stopped.
"""
from __future__ import annotations

import asyncio
import contextlib
import time

import pytest

from memory import db as memdb
from memory import embeddings as mememb
from memory import tasks_store as ts
from tests.waiting import until

SPEC = "hazme una app que me diga la hora en Tokio"


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    mememb.reset()
    memdb.reset_db()
    memdb.get_db()
    now = int(time.time())
    ts.task_put({"id": "c9-1", "goal": SPEC, "title": "Tokyo", "kind": "code", "state": "running",
                 "created_at": now, "started_at": now})
    yield {"row": "c9-1"}
    memdb.reset_db()
    mememb.reset()


class _RunsUntilStopped:
    """A worker backend that works until it is stopped."""
    name, stop_reason, native_session_id = "claude_code", "", ""

    def __init__(self):
        self._q: asyncio.Queue = asyncio.Queue()
        self.alive = False

    async def start(self, prompt, *, spec):
        self.alive = True

    async def send(self, text):
        pass

    async def events(self):
        while True:
            ev = await self._q.get()
            yield ev
            if ev.type == "done":
                return

    async def stop(self, *, grace: float = 3.0):
        from nucleo.workers.base import WorkerEvent
        self.alive = False
        await self._q.put(WorkerEvent(task_id="g9", type="done", data={}, backend=self.name))


def _build_then_stop(monkeypatch, reason: str):
    """A real session works; the host (or he) stops it midway; the dispatcher closes its row."""
    from nucleo import dispatch
    from nucleo.circuit import ledger
    from nucleo.workers import ended
    from nucleo.workers.session import SessionRecord, WorkerSession
    rec = SessionRecord(task_id="g9", goal=SPEC, kind="code", uid="c9-1")
    monkeypatch.setitem(dispatch._SESSIONS, "g9", rec)
    spec = type("S", (), {"model": "", "kind": "code", "task_id": "g9", "env": {"ZAELAR_TASK_REQUEST": SPEC}})()
    backend = _RunsUntilStopped()
    s = WorkerSession(backend, spec, rec)

    async def _go():
        run = asyncio.create_task(s.run(SPEC))
        await until(lambda: backend.alive, "the worker to be running", timeout_s=5)
        await asyncio.sleep(0.05)
        if reason == ended.SHUTDOWN:                         # the lifespan's ORDERLY shutdown: the real door
            from nucleo.dispatch import control
            rec.session, rec.task = s, run
            await control.stop_all_async(grace=0.1)
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait_for(run, timeout=10)
        else:
            await s.stop(grace=0.1, reason=reason)
            await asyncio.wait_for(run, timeout=10)
    asyncio.run(_go())
    ledger.closed(rec)                                       # what the dispatcher does at the end of every session
    return rec


def test_a_host_stop_leaves_a_row_that_resumes_by_id(world, monkeypatch):
    from nucleo.circuit import ledger
    from nucleo.workers import ended
    rec = _build_then_stop(monkeypatch, ended.SHUTDOWN)
    row = ts.task_get(world["row"])
    assert rec.status != "cancelled", "the host stopping is not his cancel"
    assert (row["state"], row["waiting_for"]) == ("waiting", ledger.WORKER), row
    assert int(row["deadline"] or 0) > 0 and int(row.get("attempts") or 0) == 0, "a host stop is not a death"
    assert ended.resumes_by_id(world["row"])
    due = ledger.worker_resumes_due(time.time() + ledger.WORKER_RESUME_AFTER_S + 1)
    assert [r["id"] for r in due] == [world["row"]], "the pulse resumes it by id, as after a crash"


def test_his_cancel_still_ends_it(world, monkeypatch):
    """The disarm's mirror: HIS stop is an ending — the row is cancelled, exactly as before."""
    from nucleo.workers import ended
    rec = _build_then_stop(monkeypatch, ended.OPERATOR)
    assert rec.status == "cancelled" and ts.task_get(world["row"])["state"] == "cancelled"


def test_reopening_it_says_it_was_interrupted_never_that_nothing_was_kept(world, monkeypatch):
    """The chat box's reopen on a row the host stopped: the truth (`chat.ref.interrupted`), never «Nothing was kept»."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from nucleo.workers import ended
    from server import tasks_api
    _build_then_stop(monkeypatch, ended.SHUTDOWN)
    app = FastAPI()
    app.include_router(tasks_api.router)
    got = TestClient(app).post("/api/tasks/reopen", json={"id": world["row"]}).json()
    assert got.get("interrupted") is True and got.get("ok") is False, got
    from pathlib import Path
    js = (Path(__file__).resolve().parents[4] / "frontend/app/components/ChatRef.js").read_text()
    assert 'r.interrupted' in js and 't("chat.ref.interrupted")' in js, "the box paints the truth it is handed"


@pytest.mark.parametrize("cancel", [False, True])
def test_priority_waits_for_backend_cleanup_then_resumes_the_same_playbook(world, monkeypatch, cancel):
    from nucleo.energy import meter
    charges = []
    monkeypatch.setattr(meter, "report_worker_usage", lambda **kw: charges.append(kw))
    from nucleo import dispatch
    from nucleo.acts import errand
    from nucleo.cli import worker_api_resume
    from nucleo.dispatch import session_steps
    from nucleo.queue import handoff
    from nucleo.workers.session import SessionRecord, WorkerSession, WorkerSpec

    rec = SessionRecord(task_id="g9", goal=SPEC, uid=world["row"])
    monkeypatch.setitem(dispatch._SESSIONS, rec.task_id, rec)
    backend = _RunsUntilStopped()
    session = rec.session = WorkerSession(backend, WorkerSpec(task_id=rec.task_id), rec)
    events = []
    monkeypatch.setattr(session, "_bus", lambda name, data: events.append(name))
    monkeypatch.setattr(handoff, "released", lambda owner: events.append(
        (owner is rec, rec.task_id not in dispatch._SESSIONS, backend.alive)))

    async def run():
        closing, finish = asyncio.Event(), asyncio.Event()
        stop = backend.stop

        async def close(*, grace):
            await stop(grace=grace)
            backend.alive = True  # EOF can precede process cleanup
            closing.set()
            await finish.wait()
            backend.alive = False

        monkeypatch.setattr(backend, "stop", close)
        task = asyncio.create_task(session_steps.run_it_to_its_delivery(
            _dev=False, _dev_settings_path="", _wd="", brief={}, escalate=errand, key=rec.task_id,
            kind="generic", nav_tid="", prompt="test", rec=rec, req=SPEC, resume={}, session=session, trusted=True))
        await until(lambda: backend.alive, "the owner to start")
        rec.parked = rec.yielding = True
        rec.task = task
        session._usage = {"input_tokens": 15}
        stopping = asyncio.create_task(session.stop(reason="priority"))
        await closing.wait()
        await until(lambda: backend._q.empty(), "the worker to consume EOF")
        if cancel:
            assert dispatch.cancel_session(rec.task_id)
            await asyncio.sleep(0)
            task.cancel()
            await asyncio.sleep(0)
        finish.set()
        await asyncio.gather(task, stopping)

    asyncio.run(asyncio.wait_for(run(), 5))
    assert len(charges) == 1
    assert events[-1] == (True, True, False) and "worker.cancelled" not in events
    if cancel:
        assert rec.status == "cancelled"
        return
    assert rec.status != "cancelled" and ts.task_get(rec.uid)["state"] == "running"
    ts.task_patch(rec.uid, cwd="work", playbook="errand", session_id="native")
    grant = {"channels": ["test"]}
    ts.artifact_put(rec.uid, handoff.SLOT, dict(at=1, session="native", playbook="errand", cwd="work", mandate=grant,
                                                plan=["read", "verify"], done=1, note="read", next_step="verify", refs=[]))
    sent = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context: sent.append(context) or 7)
    for src in ("priority", "boot"):
        assert worker_api_resume.resume_soon(rec.uid, {}, src=src, fresh=src == "boot") == 7
        ctx = sent[-1]
        assert ctx["task_uid"] == rec.uid and ctx["playbook"] == "errand" and ctx["mandate"] == grant
        assert ctx["resume"]["checkpoint"] == {"at": 1, "plan": ["read", "verify"], "done": 1, "note": "read"}
        assert ctx["resume"]["cwd"] == "work" and "verify" in ctx["resume"]["rebrief"]
        assert ctx["resume"].get("native_sid") == ("native" if src == "priority" else None)

    async def restart():
        owner = SessionRecord(task_id="g10", goal=SPEC, uid=rec.uid)
        owner.checkpoint_at = ctx["resume"]["checkpoint"]["at"]
        replacement = _RunsUntilStopped()
        worker = WorkerSession(replacement, WorkerSpec(task_id=owner.task_id), owner)
        assert ts.artifact_read(rec.uid, handoff.SLOT)["at"] == 1
        task = asyncio.create_task(worker.run(ctx["resume"]["rebrief"]))
        await until(lambda: replacement.alive, "the next worker to start")
        assert not ts.artifact_read(rec.uid, handoff.SLOT)
        owner.parked = True
        await replacement.stop()
        await task

    asyncio.run(asyncio.wait_for(restart(), 5))
