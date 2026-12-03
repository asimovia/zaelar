"""An order of the conversation that outlived its run is ONE row of the queue's `manager` lane (V2-941 Q2).

The host's `Tasks.order`: born `pending` when his voice held an act of it (his words, its entries, a life of the
conversation's own bounds), `start` when its batch runs again, its end through `circuit.settle`. If the conversation
never closes it (a crash), the pulse's sweep ends the RUNNING row by its life — a lane no session beats. The model's
OPEN never lists it (the run carrying it has it in its own input), and his cancel of the row reaches the conversation
by the `task.ended` seam with the order's entries.
"""
from __future__ import annotations

import time

from memory import tasks_store as ts
from nucleo import queue
from nucleo.conversation_host import open_block
from nucleo.conversation_host import tasks as host


def _row(key: str) -> dict:
    return ts.task_get(host.PREFIX + key) or {}


def test_one_row_per_order_held_started_and_ended_through_settle(monkeypatch):
    ended = []
    from nucleo import circuit
    monkeypatch.setattr(circuit, "_state_event", lambda uid, state, trace: ended.append((uid, state)))
    t = host.HostTasks()
    t.order("a", "e_1", "held", words="w_mark all done but w_police", env_ids=("n1",), lives_ms=60_000)
    row = _row("e_1")
    assert (row["owner"], row["state"], row["progress"]["env_ids"]) == ("manager", "pending", ["n1"])
    assert time.time() + 50 <= row["lives_until"] <= time.time() + 70
    t.order("a", "e_1", "start", lives_ms=60_000)
    t.order("a", "e_1", "held", words="w_mark all done but w_police w_and the bread", env_ids=("n1", "n2"))
    row = _row("e_1")
    assert (row["state"], row["progress"]["env_ids"]) == ("pending", ["n1", "n2"]), "held again: the SAME row, back"
    assert len([r for r in queue.view()["manager"]["pending"] if r["id"] == "m-e_1"]) == 1
    t.order("a", "e_1", "start", lives_ms=60_000)
    t.order("a", "e_1", "done", why="answered")
    assert _row("e_1")["state"] == "done" and ended == [("m-e_1", "done")]


def test_a_running_order_the_conversation_never_closed_is_ended_by_its_life():
    t = host.HostTasks()
    t.order("a", "e_2", "held", words="w_order", env_ids=("n1",), lives_ms=1_000)
    t.order("a", "e_2", "start", lives_ms=1_000)
    assert _row("e_2")["state"] == "running"
    gone = queue.expired(time.time() + 5)
    assert [r["id"] for r in gone] == ["m-e_2"] and _row("e_2")["state"] == "cancelled"


def test_the_models_open_never_lists_the_conversations_own_order():
    t = host.HostTasks()
    t.order("a", "e_3", "held", words="w_conversation_order", env_ids=("n1",), lives_ms=60_000)
    queue.add("worker", "w_worker_task")
    text = open_block.text()
    assert "w_worker_task" in text and "w_conversation_order" not in text


def test_his_cancel_of_the_row_reaches_the_conversation_with_its_entries(monkeypatch):
    from nucleo.conversation_host import boot, sessions
    handed = []

    class _Rt:
        def submit(self, fn):
            from conversation.manager import hold
            real = hold.cancel_order
            hold.cancel_order = lambda conv, key, env_ids: handed.append((key, env_ids))
            try:
                fn(object())
            finally:
                hold.cancel_order = real
    monkeypatch.setattr(sessions, "get", lambda acct: _Rt())
    monkeypatch.setattr(boot, "account", lambda: "a")
    host.subscribe()
    t = host.HostTasks()
    t.order("a", "e_4", "held", words="w_order", env_ids=("n1", "n2"), lives_ms=60_000)
    assert t.cancel("a", "m-e_4") is True
    assert _row("e_4")["state"] == "cancelled" and handed == [("e_4", ("n1", "n2"))]


def test_an_ended_order_is_never_reopened_by_a_number_or_listed_as_recent():
    """His words reach the conversation's own order through the conversation: no `#n` names it and `recent` never
    returns it, so no door can reopen it into a pending row nothing carries."""
    from nucleo.conversation_host import acts_tasks
    t = host.HostTasks()
    t.order("a", "e_5", "held", words="w_order", env_ids=("n1",), lives_ms=60_000)
    t.order("a", "e_5", "start", lives_ms=60_000)
    t.order("a", "e_5", "done", why="answered")
    row = _row("e_5")
    assert row["state"] == "done"
    assert acts_tasks.numbered(f"#{row['num']}") is None and acts_tasks.numbered(row["id"]) is None
    assert all(r["id"] != row["id"] for r in queue.recent())
