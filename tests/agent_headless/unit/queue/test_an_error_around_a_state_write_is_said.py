"""An error around a state write is said, and never stops the rest; an end is never left untold (V2-941 Q4b).

  · the queue's boot takes rows back one at a time: one that fails is said with its id, the others go on (W8);
  · the rehydration writes each row it found one at a time: one that fails is said, the others written (W10);
  · a task row that could not be written: the worker runs anyway, and an `alert` (the console shows it) names it (W14a);
  · the agent stopped (⏻): its refusal's line, raised in a thread with no loop, reaches the server's loop instead of
    being dropped, and `start_task` tells the model it was NOT started (W14b);
  · an orphan the sweep archives `done` — its worker did the job and died before telling him — says its ordinary done
    line once, under its orphan key; `failed` keeps `task_orphaned` (F4).
"""
from __future__ import annotations

import asyncio
import time

from memory import tasks_store as ts
from nucleo import queue


def test_the_boot_takes_rows_back_one_at_a_time_and_says_the_one_that_failed(monkeypatch):
    from nucleo.queue import boot
    a, b = queue.add("worker", "w_one"), queue.add("worker", "w_two")
    for t in (a, b):
        queue.signal(t, "start", by="pulse")
    real = queue.signal
    monkeypatch.setattr(queue, "signal", lambda tid, what, **k: (_ for _ in ()).throw(RuntimeError("w_disk"))
                        if tid == a and what == "back" else real(tid, what, **k))
    plan = boot.at_boot(schedule=False)
    assert plan["failed"] == [a] and plan["back"] == [b]
    assert ts.task_get(b)["state"] == "pending" and ts.task_get(a)["state"] == "running"


def test_the_rehydration_writes_each_row_and_says_the_one_that_failed(monkeypatch):
    from nucleo import runstate
    from nucleo.circuit import ledger
    from nucleo.pulse import rehydrate, rehydrate_said
    from nucleo.workers import ended
    written = []
    monkeypatch.setattr(runstate, "blocks_new_work", lambda who="": False)
    monkeypatch.setattr(rehydrate, "snapshot", lambda: {"at": time.time(), "sessions": [{"id": "1"}, {"id": "2"}]})
    monkeypatch.setattr(rehydrate, "forget", lambda: None)
    monkeypatch.setattr(rehydrate, "_not_tasks", lambda s: s)
    monkeypatch.setattr(ended, "resumes_by_id", lambda uid: False)
    monkeypatch.setattr(rehydrate, "classify", lambda s, **k: {"resume": [], "waiting": [],
                                                                 "buried": [{"id": "1", "goal": "w_one"},
                                                                            {"id": "2", "goal": "w_two"}]})
    monkeypatch.setattr(rehydrate_said, "said", lambda plan: None)

    def interrupted(ent):
        if ent["id"] == "1":
            raise RuntimeError("w_disk")
        written.append(ent["id"])
    monkeypatch.setattr(ledger, "interrupted", interrupted)
    rehydrate.at_boot(schedule=False)
    assert written == ["2"], "one row that failed never stops the others"


def test_a_task_row_not_written_raises_the_consoles_alert(monkeypatch):
    from nucleo.dispatch import listener
    from voice import observer
    seen = []
    monkeypatch.setattr(observer, "emit", lambda kind, label, **k: seen.append((kind, k.get("extra", {}).get("kind_diag"))))
    listener._unrowed("7", "w_flat in w_leeds", RuntimeError("w_disk"))
    assert seen == [("alert", "row_not_written")]


def test_an_out_of_turn_line_from_a_thread_with_no_loop_reaches_the_servers_loop(monkeypatch):
    """W14b, measured on a sandbox: the stopped agent's refusal (`errand_refusals.refuse_stopped`) is raised in the
    thread the manager's act runs in, which has no running loop — its line was dropped there. It goes to the server's
    loop now; with no loop at all it is a warning, never a debug line."""
    import threading
    from nucleo import dispatch
    from nucleo.pulse import notices, say_soon
    got = []

    async def notify(title, text, *, key="", **k):
        got.append((text, key))
        return {}
    monkeypatch.setattr(notices, "notify", notify)
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()
    monkeypatch.setattr(dispatch, "_LOOP", loop)
    try:
        assert say_soon.notify_soon("w_not_started", key="errand:refused:stopped:1") is True
        time.sleep(0.2)
    finally:
        loop.call_soon_threadsafe(loop.stop)
        t.join(1)
    assert got == [("w_not_started", "errand:refused:stopped:1")]


def test_a_task_refused_while_stopped_tells_the_model_it_was_not_started(monkeypatch):
    from nucleo import runstate
    from nucleo.acts import errand
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.request import asked
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context=None: 0)
    monkeypatch.setattr(runstate, "stopped", lambda: True)
    monkeypatch.setattr(routing, "said", lambda: "w_find a flat")
    monkeypatch.setattr(asked, "read", lambda said, tool: asked.REQUESTED)
    out = acts_tasks.run("start", {"request": "w_find a flat"})
    assert out.status == "rejected" and out.data["reason"] == acts_tasks.STOPPED


def test_an_orphan_archived_done_says_its_done_line_once(monkeypatch):
    from nucleo import dispatch
    from nucleo.pulse import notices, workers
    from nucleo.queue import sweep
    from nucleo.workers import spoken_delivery
    said = []

    async def notify(title, text, *, key="", **k):
        said.append((text, key))
        return {}

    async def done_line(goal, summary, **k):
        return f"w_done:{goal}"
    monkeypatch.setattr(notices, "notify", notify)
    monkeypatch.setattr(spoken_delivery, "line", done_line)
    monkeypatch.setattr(dispatch, "unclosed_uids", lambda: set())
    monkeypatch.setattr(queue, "expired", lambda now, carried: [
        {"id": "w-1", "title": "w_tickets", "state": "done", sweep.ORPHANED: True},
        {"id": "w-2", "title": "w_flat", "state": "failed", sweep.ORPHANED: True}])
    asyncio.run(workers.lives_over(time.time(), lambda g: "w_life", "w_task", lambda g: f"w_orphaned:{g}"))
    assert said == [("w_done:w_tickets", "task:w-1:orphaned"), ("w_orphaned:w_flat", "task:w-2:orphaned")]


def test_a_refusals_notice_goes_to_the_wall_only_the_reply_says_it(monkeypatch):
    """Q4b review: the turn's reply already says the refusal by voice; its out-of-turn notice is the wall's — never a
    second telling by voice, never a push."""
    from nucleo.acts import errand_refusals
    from nucleo.pulse import say_soon
    got = []
    monkeypatch.setattr(say_soon, "notify_soon", lambda text, *, key, **kw: got.append((key.split(":")[2], kw)) or True)
    errand_refusals.refuse_stopped("w_flat")
    errand_refusals.refuse_engine("w_change the core", "w_no")
    assert got == [("stopped", {"speak": False, "push_": False}), ("engine", {"speak": False, "push_": False})]
