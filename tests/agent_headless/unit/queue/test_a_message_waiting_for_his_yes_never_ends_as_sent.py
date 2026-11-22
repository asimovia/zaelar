"""A message waiting for his yes never ends `done` without having run (INI-078 C7).

The queue lets a WAITING task end `done`/`failed` — what it waited for came (an errand verified by the agenda's truth,
`nucleo/errands`). Before that jump existed, «a draft waiting for his yes is closed as sent» was impossible by the
queue's table; now the send lane's own doors are what keep it impossible: only a RUNNING message (his yes started it)
or one whose phase is `sending` is ever ended `done` (`send/row.busy`, `send/row.restore`). A waiting draft that
cannot be restored is CANCELLED, never reported as sent.
"""
from __future__ import annotations

import time

from nucleo import queue


def _waiting_draft(kept: dict | None = None) -> str:
    tid = queue.add("send", "✉ Ana · «llego tarde»", goal="dile a Ana que llego tarde",
                    progress={"draft": kept} if kept is not None else {})
    assert queue.signal(tid, "wait", by="owner", ask="¿Se lo mando?", waiting_for="user_answer")
    return tid


def test_the_lane_is_not_held_and_a_waiting_draft_is_never_ended_by_its_age(monkeypatch):
    from nucleo.send import row
    tid = _waiting_draft({"said": "dile a Ana que llego tarde", "kind": "message"})
    monkeypatch.setattr(time, "time", lambda: 10 ** 10)          # long past `SENDING_S`
    row.busy()                                                    # the lane's own sweep of a send with no receipt
    got = queue._store().task_get(tid)
    assert got["state"] == "waiting", "a draft waiting for his yes is not a send whose receipt never came"


def test_a_waiting_draft_that_cannot_come_back_at_boot_is_cancelled_not_sent():
    from nucleo.send import row
    tid = _waiting_draft()                                        # nothing kept to restore it from
    row.restore()
    got = queue._store().task_get(tid)
    assert (got["state"], got["outcome"]) == ("cancelled", "not restored after a restart")


def test_the_general_jump_is_there_for_what_waits_on_the_world():
    tid = queue.add("errand", "meet Iván", goal="arrange a meeting with Iván")
    assert queue.signal(tid, "wait", by="owner", waiting_for="reply")
    assert queue.signal(tid, "done", by="owner", outcome="met and verified")
    assert queue._store().task_get(tid)["state"] == "done"
