"""An answer can precede the previous provider's exit. The same checkpoint owns both paths."""
import asyncio

import pytest

from memory import tasks_store as ts
from nucleo import dispatch, queue
from nucleo.acts import errand
from nucleo.circuit import asker
from nucleo.cli import worker_api, worker_api_resume
from nucleo.queue import handoff


@pytest.mark.parametrize("event", ["early", "late", "silence", "replacement", "boot", "retry", "declined", "aside"])
def test_resume_at_the_answered_step(monkeypatch, tmp_path, event):
    uid = queue.add("worker", "research", playbook="research", session_id="native", cwd=str(tmp_path))
    assert queue.signal(uid, "start", by="owner")
    point = dict(at=42, plan=["compare", "check"], done=1, note="compared",
                 next_step="check", refs=[], playbook="research", session="native", cwd=str(tmp_path))
    ask = asker.ask(uid, {"uid": uid, "ask_id": "w-test", "question": "Which option?"}, checkpoint=point)
    assert ask
    art = asker.artefact(uid)
    assert ts.artifact_read(uid, handoff.SLOT)["gen"] == art["gen"]
    sent = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context: sent.append(context) or 42)
    monkeypatch.setattr(dispatch, "_SESSIONS", {})
    old = dispatch.SessionRecord(task_id="old", goal="research", kind="research", uid=uid)
    if event == "early":
        dispatch._SESSIONS["old"] = old
    if event == "silence":
        assert not worker_api_resume.resume_soon(uid, {}, src="question_released")
        assert not sent and ts.task_get(uid)["state"] == "waiting"
        return
    if event == "late":
        assert not worker_api_resume.resume_soon(uid, {}, src="question_released")
    if event in ("early", "late"):
        assert asyncio.run(worker_api.answer_task(uid, ask, "second"))
        if event == "early":
            assert not sent
            from nucleo.dispatch import session_steps
            from unittest.mock import AsyncMock
            old.parked, old.parking_question, old.status = True, ask, "running"
            monkeypatch.setattr(dispatch, "_remember_ended", lambda *a, **kw: None)
            monkeypatch.setattr(dispatch, "sync_state", lambda: None)
            asyncio.run(session_steps.run_it_to_its_delivery(
                _dev=False, _dev_settings_path="", _wd="", brief=None, escalate=None, key="old", kind="research",
                nav_tid="", prompt="", rec=old, req="", resume={}, session=AsyncMock(), trusted=False))
            assert not dispatch._SESSIONS
    else:
        if event == "aside":
            art["aside"] = "How far?"
        else:
            art.update(state="answered", answer="second", claim={"state": "done"})
        if event == "declined":
            art.update(declined=True, answer="no", retained={"action": "widget_data"})
        if event == "replacement":
            art["gen"] = "later"
        ts.artifact_put(uid, asker.ASK_SLOT, art)
        assert queue.signal(uid, "back", by="owner")
        src = {"boot": "boot", "retry": "priority"}.get(event, "question_released")
        worker_api_resume.resume_soon(uid, {}, src=src, fresh=event == "boot")
        if event == "replacement":
            assert not sent
            return
    assert len(sent) == 1
    resume = sent[0]["resume"]
    assert resume["checkpoint"]["done"] == 1 and "compared" in resume["rebrief"]
    assert ("native_sid" in resume) == (event != "boot")
    if event == "aside":
        assert not resume["answer"] and "How far?" in resume["rebrief"]
    elif event == "declined":
        assert "did NOT run" in resume["rebrief"]
    else:
        assert resume["answer"] == "second" and "second" in resume["rebrief"]
    new = dispatch.SessionRecord(task_id="new", goal="research", kind="research", uid=uid)
    assert handoff.accept(new, sent[0])
    assert not handoff.accept(new, sent[0])
