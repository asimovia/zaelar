"""An answer can precede the previous provider's exit. The same checkpoint owns both paths."""
import asyncio

import pytest

from memory import tasks_store as ts
from nucleo import dispatch, queue
from nucleo.acts import errand
from nucleo.circuit import asker
from nucleo.cli import worker_api, worker_api_resume
from nucleo.queue import handoff


@pytest.mark.parametrize("event", ["early", "stop_failure", "late", "silence", "replacement", "boot", "retry", "declined", "aside"])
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
    if event in ("early", "stop_failure"):
        dispatch._SESSIONS["old"] = old
    if event == "silence":
        assert not worker_api_resume.resume_soon(uid, {}, src="question_released")
        assert not sent and ts.task_get(uid)["state"] == "waiting"
        return
    if event == "late":
        assert not worker_api_resume.resume_soon(uid, {}, src="question_released")
    if event in ("early", "stop_failure", "late"):
        assert asyncio.run(worker_api.answer_task(uid, ask, "second"))
        if event in ("early", "stop_failure"):
            assert not sent
            from nucleo.dispatch import session_steps
            from unittest.mock import AsyncMock
            if event == "stop_failure":
                from types import SimpleNamespace
                old.session = SimpleNamespace(_b=SimpleNamespace(alive=True))
                old.question_reap_failed = True
            old.parked, old.parking_question, old.status = True, ask, "running"
            monkeypatch.setattr(dispatch, "_remember_ended", lambda *a, **kw: None)
            monkeypatch.setattr(dispatch, "sync_state", lambda: None)
            asyncio.run(session_steps.run_it_to_its_delivery(
                _dev=False, _dev_settings_path="", _wd="", brief=None, escalate=None, key="old", kind="research",
                nav_tid="", prompt="", rec=old, req="", resume={}, session=AsyncMock(), trusted=False))
            if event == "stop_failure":
                assert uid in dispatch.unclosed_uids()
                assert not worker_api_resume.resume_soon(uid, {}, src="question_released")
                assert not sent
                old.session._b.alive = False
                handoff.reconcile_exits(dispatch._SESSIONS)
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


def test_recount_after_exit(monkeypatch, tmp_path):
    from nucleo.request import consent_ask
    from nucleo.cli import worker_api_asks
    from widgets import confirm_gate
    uid = queue.add("worker", "compare", playbook="compare", session_id="native", cwd=str(tmp_path))
    assert queue.signal(uid, "start", by="owner")
    point = dict(at=42, plan=["compare", "check"], done=1, note="compared",
                 next_step="check", refs=[], playbook="compare", session="native", cwd=str(tmp_path))
    retained = {"action": "widget_data", "payload": {"widget_id": "agenda", "action": "clear_all", "payload": {}}, "n": 3}
    first = asker.ask(uid, {"uid": uid, "task_id": "closed", "ask_id": "old", "question": "Three?",
                           "retained": retained}, checkpoint=point)
    assert first
    old = asker.artefact(uid)
    monkeypatch.setattr(dispatch, "_SESSIONS", {})
    monkeypatch.setattr(confirm_gate, "decide", lambda *a: {"kind": "ask", "question": "Five?"})
    monkeypatch.setattr(consent_ask, "_count_of", lambda a: 5)
    moved = consent_ask.recount(old, rec=worker_api_asks._record_for(old))
    assert moved["outcome"] == "asked_again"
    new = asker.artefact(uid)
    assert new["ask_id"] != first and new["gen"] != old["gen"] and new["retained"]["n"] == 5
    sent = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context: sent.append(context) or 42)
    assert not asyncio.run(worker_api.answer_task(uid, first, "Yes"))
    assert not sent
    assert asyncio.run(worker_api.answer(new["ask_id"], "No", choice=1))
    assert len(sent) == 1 and sent[0]["resume"]["checkpoint"]["done"] == 1


@pytest.mark.parametrize("source", ["answer", "boot", "priority", "question_released", "replacement", "write"])
def test_verify_an_uncertain_dispatch_at_its_checkpoint(monkeypatch, tmp_path, source):
    uid = queue.add("worker", "research", playbook="research", session_id="native", cwd=str(tmp_path))
    assert queue.signal(uid, "start", by="owner")
    point = dict(at=42, plan=["compare", "check"], done=1, note="compared",
                 next_step="check", refs=[], playbook="research", session="native", cwd=str(tmp_path))
    ask = asker.ask(uid, dict(uid=uid, ask_id="dispatched", question="Do it?", options=["Yes", "No"],
                              retained={"action": "sample", "payload": {}}), checkpoint=point)
    calls, sent = [], []

    async def lost(*args):
        calls.append(True)
        raise OSError("lost receipt")

    if source == "write":
        from nucleo.cli import worker_api_retained
        keep = worker_api_retained._keep
        def unavailable(*args, **kw):
            if kw.get("finish"):
                return False
            return keep(*args, **kw)
        monkeypatch.setattr(worker_api_retained, "_keep", unavailable)
    monkeypatch.setattr(dispatch, "_SESSIONS", {})
    monkeypatch.setattr(worker_api, "_exec_allow", lost)
    monkeypatch.setattr("nucleo.workers.exit_risk.his_own_words", lambda *a: True)
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context: sent.append(context) or 42)
    assert not asyncio.run(worker_api.answer(ask, "Yes", choice=0, resume=source == "answer"))
    assert len(calls) == 1 and asker.artefact(uid)["claim"]["state"] == "unknown"
    if source == "replacement":
        assert asker.ask(uid, dict(uid=uid, ask_id="other", question="Which one?"))
        assert not worker_api_resume.resume_soon(uid, {}, src="boot") and not sent
        return
    if source != "answer":
        worker_api_resume.resume_soon(uid, {}, src="boot" if source == "write" else source, fresh=source in ("boot", "write"))
    assert len(sent) == 1
    assert sent[0]["resume"]["checkpoint"]["done"] == 1
    assert "do not send again" in sent[0]["resume"]["rebrief"]
    assert not asyncio.run(worker_api.answer(ask, "Yes", choice=0))
    assert len(calls) == len(sent) == 1


def test_expiration_retires_authority_but_explicit_return_recovers_the_step(tmp_path, monkeypatch):
    from nucleo.circuit import waits, reopen, answer_claim
    uid = queue.add("worker", "research", playbook="research", session_id="native", cwd=str(tmp_path))
    assert queue.signal(uid, "start", by="owner")
    point = dict(at=42, plan=["compare", "check"], done=1, note="compared",
                 next_step="check", refs=[], playbook="research", session="native", cwd=str(tmp_path))
    ask = asker.ask(uid, {"uid": uid, "ask_id": "w-expire", "question": "Which option?"}, checkpoint=point)
    sent = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context: sent.append((req, context)) or 42)
    assert waits.expired_waits(ts.task_get(uid)["deadline"])
    row = ts.task_get(uid)
    assert row["state"] == "cancelled" and not sent
    assert answer_claim.claim(uid, ask, channel="screen")[0] is None
    assert reopen.on_words(row, "continue the comparison") == 42
    assert handoff.brief(point) in sent[0][0]
    assert not sent[0][1].get("resume", {}).get("answer")
