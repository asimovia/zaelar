"""OPEN is the queue, each task by its #number, and the model acts on a task by that number (INI-078 segregation S3).

The block the model reads and the column he looks at are two views of ONE queue in ONE order: each task by its `#n`,
its owner, its state and what it does; a task waiting for him with its question word for word and its declared
answers; at most twelve lines and the rest counted. The acts name a task by its number — `task_say` (his words to
what it does), `task_priority`, `task_move`, `stop_task` — and a number that is not open fails and gives OPEN back,
never a guess. A widget's held row resumes through the widget's own act.
"""
from __future__ import annotations

import pytest

from memory import tasks_store as ts
from nucleo import queue
from nucleo.conversation_host import acts_tasks, open_block


def _task(title, state="pending", **ask):
    tid = queue.add("worker", title)
    if state in ("running", "waiting"):
        queue.signal(tid, "start", by="pulse")
    if state == "waiting":
        queue.signal(tid, "wait", by="owner", **ask)
    return tid, ts.task_get(tid)["num"]


def test_open_shows_each_task_by_its_number_and_its_question_word_for_word():
    _, n1 = _task("flights Madrid-Rome", "running")
    _, n2 = _task("a table for four", "waiting", ask="9:00 or 9:30?", waiting_for="user_answer")
    _, n3 = _task("tidy the agenda")
    lines = open_block.text().split("\n")
    assert lines[0].startswith(f"#{n1} · worker · running · flights Madrid-Rome")
    assert lines[1].startswith(f"#{n2} · worker · waiting · a table for four · ASKED (") and "«9:00 or 9:30?»" in lines[1]
    assert lines[2] == f"#{n3} · worker · pending · tidy the agenda · 1st in line"


def test_a_running_task_is_listed_with_what_its_worker_last_reported(monkeypatch):
    """The model said «I'm still looking for it» three seconds after the task had found it and put it on: OPEN read
    «step 0/4» off the row, which the pulse's beat writes, while the worker's session already said 3/4 and what it had
    done. A running task is listed from its live session: its step, its phase and its own last line of progress."""
    from nucleo import dispatch
    tid, n = _task("the closing report", "running")
    queue.wrote(tid, "progress", phase="searching", progress={"done": 0, "total": 4})
    assert f"#{n} · worker · running · the closing report · step 0/4 · searching" == open_block.text().split("\n")[0]
    monkeypatch.setattr(dispatch, "active_sessions", lambda now=None: [
        {"uid": tid, "done": 3, "total": 4, "phase": "playing it", "note": "Found the report  and put it on the player"}])
    assert open_block.text().split("\n")[0] == (f"#{n} · worker · running · the closing report · step 3/4 · playing it"
                                                " · NOT finished; its last progress note: «Found the report and put it on the player»")


@pytest.mark.parametrize("note", ["la lista ya está lista", "the list is ready"])
def test_a_note_that_sounds_done_is_still_the_note_of_an_unfinished_task(monkeypatch, note):
    """A 15-minute errand wrote «the list is ready» halfway and the mouth delivered it (V2-950 A2): a running task's
    note is listed as the progress note of a task that has NOT finished, whatever its words say."""
    from nucleo import dispatch
    tid, n = _task("the flat hunt", "running")
    monkeypatch.setattr(dispatch, "active_sessions", lambda now=None: [{"uid": tid, "note": note}])
    first = open_block.text().split("\n")[0]
    assert first.startswith(f"#{n} · worker · running") and f"NOT finished; its last progress note: «{note}»" in first


def test_fifty_pending_are_twelve_lines_and_the_rest_counted():
    for i in range(50):
        queue.add("worker", f"w{i}")
    lines = open_block.text().split("\n")
    assert len(lines) == 13 and lines[-1] == "… and 38 more pending"


def test_a_number_that_is_not_open_fails_and_gives_open_back():
    _task("w1")
    for args, act in (({"task": "#999"}, acts_tasks._stop), ({"task": "#999"}, acts_tasks._priority),
                      ({"task": "#999", "before": "first"}, acts_tasks._move), ({"task": "#999"}, acts_tasks._say)):
        r = act(args)
        assert r.status == "failed" and r.data["reason"] == "not_open" and "w1" in r.data["open"]


def test_urgent_and_move_and_stop_by_number():
    _, a = _task("a")
    tb, b = _task("b")
    _, c = _task("c")
    assert acts_tasks._priority({"task": f"#{c}", "urgent": True}).status == "ok"
    order = lambda: [r["num"] for r in queue.view()["worker"]["pending"]]   # noqa: E731
    assert order() == [c, a, b]
    assert acts_tasks._move({"task": f"#{b}", "before": f"#{a}"}).status == "ok" and order() == [c, b, a]
    assert acts_tasks._stop({"task": f"#{b}"}).status == "ok" and ts.task_get(tb)["state"] in ts.DONE_STATES and order() == [c, a]


def test_his_words_reach_the_task_he_numbered(monkeypatch):
    from nucleo.conversation_host import routing
    from nucleo.switchboard import act, board
    monkeypatch.setitem(routing._last, "said", "9:30")       # his words reach the row, never the model's `text`
    tid, n = _task("a table for four", "waiting", ask="9:00 or 9:30?", waiting_for="user_answer")
    monkeypatch.setattr(board, "open_processes", lambda: [{"key": tid, "dispatch": "", "title": "a table for four",
                                                           "state": "waiting", "question": "9:00 or 9:30?"}])
    got = []
    monkeypatch.setattr(act, "deliver", lambda p, text, pick="", **_k: got.append((p["key"], text)) or True)
    r = acts_tasks._say({"task": f"#{n}", "text": "half past nine"})
    assert r.status == "ok" and got == [(tid, "9:30")]
    acts_tasks._say({"task": str(n), "text": "yes"})
    assert got[-1] == (tid, "9:30")


def test_his_column_is_the_queue_in_opens_order_with_its_numbers():
    from nucleo.circuit import ledger
    _task("runs", "running")
    _task("later")
    _task("first", "pending")
    queue.signal(queue.view()["worker"]["pending"][-1]["id"], "priority", by="him", urgent=True)
    nums = [r["num"] for r in ledger.board("live")]
    assert nums == [r["num"] for r in queue.ordered()] and [line.split(" ·")[0] for line in
                                                           open_block.text().split("\n")] == [f"#{x}" for x in nums]


def test_a_widgets_held_row_is_listed_and_no_act_of_the_manager_resumes_it(monkeypatch):
    """A row a widget holds for his word (a draft written, not sent) is information in OPEN: acting on it is a task
    like any other. Measured 2026-11-25: the manager's own `resume_task` ran a held `send_draft` with no worker."""
    from nucleo import pending_work
    from nucleo.conversation_host import memory_read
    from nucleo.conversation_host.declared import declared
    monkeypatch.setattr(pending_work, "rows", lambda: [{"id": "w_mail:1", "source": "widget", "title": "w_a held draft"}])
    assert "[w_mail:1] · widget · held · w_a held draft" in memory_read._open()
    assert "resume" not in acts_tasks.DOORS and "resume_task" not in declared()["acts"]


@pytest.fixture(autouse=True)
def _no_live_sessions(monkeypatch):
    from nucleo import dispatch
    monkeypatch.setattr(dispatch, "_SESSIONS", {}, raising=False)
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))
