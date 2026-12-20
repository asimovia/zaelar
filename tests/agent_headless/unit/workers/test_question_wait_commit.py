"""A question, its wait and its cursor must survive or roll back together."""

import pytest
from tests.agent_headless.unit.workers.test_a_question_waits_on_its_row import fresh, _rec  # noqa: F401
from memory import tasks_store as ts
from nucleo.cli import worker_api
from nucleo.circuit import asker


@pytest.mark.parametrize("failure", ["normal", "store_error", "refused", "before", "after"])
def test_handoff(fresh, monkeypatch, failure):
    rec = _rec()
    from nucleo import queue
    rec.uid = queue.add("worker", "Test wait")
    assert queue.signal(rec.uid, "start", by="owner")
    assert ts.task_get(rec.uid)["owner"] == "worker"
    real = ts.queue_patch
    writes = []
    def move(uid, **fields):
        if fields.get("state") == "waiting":
            writes.append(uid)
            if failure == "refused":
                return False
            if failure == "store_error":
                with monkeypatch.context() as m:
                    def fault():
                        raise OSError("storage unavailable")
                    m.setattr(ts._db_mod, "get_db", fault)
                    return real(uid, **fields)
            if failure == "before":
                raise OSError("simulated write failure")
            if failure == "after":
                real(uid, **fields)
                raise OSError("simulated lost receipt")
        return real(uid, **fields)
    monkeypatch.setattr(ts, "queue_patch", move)
    aid = worker_api._register_ask(rec, "Which option?", options=["A", "B"])
    assert writes == [rec.uid]
    row = ts.task_get(rec.uid)
    shown = [e for e in fresh.events if e["kind"] == "ask"]
    stored = asker.artefact(rec.uid)
    actual = (row["state"], bool(stored.get("ask_id")), bool(aid), rec.parked, len(shown))
    assert actual == (("waiting", True, True, True, 1) if failure in ("normal", "after") else ("running", False, False, False, 0))


def test_a_failed_checkpoint_rolls_back_question_and_wait(fresh, monkeypatch, tmp_path):
    from nucleo import queue
    from nucleo.queue import handoff
    uid = queue.add("worker", "research", session_id="native", playbook="research", cwd=str(tmp_path))
    assert queue.signal(uid, "start", by="owner")
    point = dict(session="native", playbook="research", cwd=str(tmp_path), at=12, plan=["compare"], done=0)
    real = ts._put_artifact
    attempted = []

    def interrupted(cur, task, slot, value, now):
        real(cur, task, slot, value, now)
        attempted.append(slot)
        raise OSError("interrupted before commit")

    with monkeypatch.context() as m:
        m.setattr(ts, "_put_artifact", interrupted)
        assert not asker.ask(uid, {"ask_id": "first", "question": "Which size?"}, checkpoint=point)
    assert attempted == [handoff.SLOT]
    assert ts.task_get(uid)["state"] == "running"
    assert not asker.artefact(uid) and not ts.artifact_read(uid, handoff.SLOT)
    assert not any(e["kind"] == "ask" for e in fresh.events)
    assert asker.ask(uid, {"ask_id": "retry", "question": "Which size?"}, checkpoint=point) == "retry"
    assert ts.artifact_read(uid, handoff.SLOT)["gen"] == asker.artefact(uid)["gen"]


def test_a_late_session_snapshot_cannot_move_a_question_or_its_answer(fresh):
    from nucleo.circuit import ledger
    rec = _rec()
    rec.status = "running"
    aid = worker_api._register_ask(rec, "Which option?")
    ledger.status_written({"uid": rec.uid, "waiting_on": ""})
    assert ts.task_get(rec.uid)["state"] == "waiting"
    assert ledger.resumed(rec.uid, receipt=asker.artefact(rec.uid))
    ledger.status_written({"uid": rec.uid, "waiting_on": "user", "question_parked": bool(aid)})
    ledger.closed(rec)
    assert ts.task_get(rec.uid)["state"] == "running"


def test_a_question_before_playbook_selection_still_belongs_to_its_session(fresh):
    from nucleo import queue
    from nucleo.queue import handoff
    uid = queue.add("worker", "research", session_id="native")
    assert queue.signal(uid, "start", by="owner")
    point = dict(session="stale", playbook="", cwd="", at=10, plan=[], done=0)
    assert not asker.ask(uid, {"ask_id": "stale", "question": "Which size?"}, checkpoint=point)
    assert ts.task_get(uid)["state"] == "running" and not asker.artefact(uid)
    point["session"] = "native"
    assert asker.ask(uid, {"ask_id": "current", "question": "Which size?"}, checkpoint=point)
    assert handoff._read(ts.task_get(uid))["ask_id"] == "current"


def test_unreadable_owner_cannot_park_without_a_checkpoint(fresh, monkeypatch):
    from nucleo import queue
    from nucleo.queue import handoff
    rec = _rec()
    rec.uid = queue.add("worker", "research", session_id=rec.native_sid)
    rec.session = object()
    assert queue.signal(rec.uid, "start", by="owner")
    real = ts.task_get
    reads = []

    def interrupted(uid, *, strict=False):
        if uid == rec.uid and not reads:
            reads.append(strict)
            if strict:
                raise OSError("owner unavailable")
            return None
        return real(uid, strict=strict)

    monkeypatch.setattr(ts, "task_get", interrupted)
    assert not worker_api._register_ask(rec, "Which option?")
    assert reads and not rec.parked and not asker.artefact(rec.uid)
    assert real(rec.uid)["state"] == "running" and not ts.artifact_read(rec.uid, handoff.SLOT)
