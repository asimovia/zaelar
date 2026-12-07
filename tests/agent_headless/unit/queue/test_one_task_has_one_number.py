"""One task has ONE number: the one the turn that started it says is the one OPEN lists (INI-083 N10).

Measured: `start_task` said the errand door's internal id (a per-process counter that starts again at every boot) while
OPEN listed the row's durable `#n` — two numbers for one task, and after a restart «retoma la 1» reached ANOTHER task.
Now the row is numbered when it is born (`ledger.born` → `tasks_store.numbered_at_birth`), the queue keeps that number
when it adopts the row, the receipt says it, and a task answers only to its `#n` or its uid: the door's id never
resolves. ES and EN. Disarm: the receipt says the door's id again.
"""
from __future__ import annotations

import pytest

from memory import tasks_store as ts
from nucleo import queue
from nucleo.acts import errand
from nucleo.circuit import ledger
from nucleo.conversation_host import acts_tasks, open_block, routing
from nucleo.request import asked

SAID = {"es": "Búscame un vuelo a Roma para el viernes", "en": "Find me a flight to Rome for Friday"}


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    from nucleo import dispatch
    monkeypatch.setattr(dispatch, "_SESSIONS", {}, raising=False)
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))
    monkeypatch.setattr(asked, "_ask", lambda system, user: asked.REQUESTED)


def _boot(monkeypatch, boot: str) -> list:
    """A process of the engine: its door counts its errands from 1 again, as the real one does after a restart."""
    seq = [0]

    def door(req, context=None, **_k):
        seq[0] += 1
        ledger.born(seq[0], req, dict(context or {}))
        return seq[0]
    monkeypatch.setattr(ledger, "_boot_id", lambda: boot)
    monkeypatch.setattr(errand, "escalate_to_slowbrain", door)
    return seq


def _start(monkeypatch, lang: str):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    monkeypatch.setitem(routing._last, "said", SAID[lang])
    r = acts_tasks._start({"request": SAID[lang], "kind": "web", "class": "none"})
    assert r.status == "ok", r.data
    return r


def _adopted(tid) -> dict:
    """The dispatcher adopts the born row as a task of the queue (`ledger.opened` → `queue.add`)."""
    uid = ledger.task_uid(tid)
    queue.add("worker", "flight", goal="flight", task_id=uid, visible=True)
    return ts.task_get(uid)


def _same_number(r, row) -> bool:
    return r.data.get("task") == f"#{row['num']}" and f"#{row['num']} · worker" in open_block.text()


@pytest.mark.parametrize("lang", sorted(SAID))
def test_the_number_his_turn_says_is_the_one_open_lists_and_it_survives_a_restart(monkeypatch, lang):
    for t in ("older one", "older two", "older three"):         # the install's numbers are ahead of a fresh door's
        queue.add("worker", t)
    _boot(monkeypatch, "boot-a")
    first = _start(monkeypatch, lang)
    row = _adopted(1)
    assert _same_number(first, row), (first.data, open_block.text())
    _boot(monkeypatch, "boot-b")                                 # a restart: the door counts from 1 again
    second = _start(monkeypatch, lang)
    other = _adopted(1)
    assert _same_number(second, other) and other["num"] != row["num"]
    assert acts_tasks.numbered(first.data["task"])["id"] == row["id"], "his «#n» reaches that task after a restart"
    assert acts_tasks.numbered(row["id"])["id"] == row["id"], "and so does its uid"


def test_the_doors_internal_id_names_no_task(monkeypatch):
    """A live session's id is the door's, never said: words aimed at it reach nothing, and OPEN comes back."""
    from nucleo.switchboard import act, board
    _boot(monkeypatch, "boot-c")
    r = _start(monkeypatch, "en")
    row = _adopted(1)
    monkeypatch.setattr(board, "open_processes", lambda: [{"key": row["id"], "dispatch": "424242", "title": "flight",
                                                           "state": "running", "question": ""}])
    got = []
    monkeypatch.setattr(act, "deliver", lambda p, text, **_k: got.append(p["key"]) or True)
    assert acts_tasks._say({"task": "424242", "text": "cheaper"}).data.get("reason") == "not_open" and got == []
    assert acts_tasks._say({"task": r.data["task"], "text": "cheaper"}).status == "ok" and got == [row["id"]]


def test_disarm_the_receipt_says_the_doors_id_again(monkeypatch):
    for t in ("older one", "older two"):
        queue.add("worker", t)
    _boot(monkeypatch, "boot-d")
    monkeypatch.setattr(ledger, "number_of", lambda tid: int(tid))    # the door's own counter, as before
    r = _start(monkeypatch, "en")
    assert not _same_number(r, _adopted(1)), "the check sees two numbers for one task"
