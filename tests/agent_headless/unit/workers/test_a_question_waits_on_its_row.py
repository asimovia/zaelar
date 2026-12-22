"""V2-851 F1b §3 — a worker's question is DURABLE: the row waits, the retained act is an artefact, the screen sees an
`ask` event, the worker's process ends, and an answer by id (`POST /api/tasks/{id}/answer`) resumes THAT session.

On the frozen code the question lived in a RAM registry (`_ACTS`) and the worker's process polled for it in a loop;
a restart lost both, and the row read `running` while he was the one being waited for.
"""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

from memory import db as memdb
from memory import embeddings as mememb
from memory import tasks_store as ts
from nucleo.circuit import asker
from nucleo.cli import worker_api, worker_api_asks, worker_api_resume


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    mememb.reset()
    memdb.reset_db()
    memdb.get_db()
    worker_api._ACTS.clear()
    events, resumed = [], []
    from voice import observer
    monkeypatch.setattr(observer, "emit", lambda kind, label, text="", role="", extra=None:
                        events.append({"kind": kind, **(extra or {})}))
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda uid, e: resumed.append((uid, dict(e))) or 1)
    yield SimpleNamespace(events=events, resumed=resumed)
    worker_api._ACTS.clear()
    memdb.reset_db()
    mememb.reset()


def _rec(uid="b0-7", task_id="7", sid="sess-abc"):
    now = int(time.time())
    ts.task_put({"id": uid, "goal": "send Raquel the photos", "title": "Photos to Raquel", "state": "running",
                 "created_at": now - 60, "started_at": now - 60})
    return SimpleNamespace(task_id=task_id, uid=uid, native_sid=sid, waiting_on="", ask="", ask_corr="", parked=False)


def test_a_question_makes_the_row_wait_with_its_id(fresh):
    rec = _rec()
    ask_id = worker_api._register_ask(rec, "Which Raquel: Pérez or Ruiz?", options=["Raquel Pérez", "Raquel Ruiz"])
    row = ts.task_get("b0-7")
    assert (row["state"], row["waiting_for"], row["ask_id"], row["ask"]) == (
        "waiting", "user_answer", ask_id, "Which Raquel: Pérez or Ruiz?")
    assert rec.parked, "the session that asked ends: an answer resumes it by id"
    asks = [e for e in fresh.events if e["kind"] == "ask"]
    assert len(asks) == 1, "the `worker.ask` subscriber puts ONE question on screen"
    assert {k: asks[0][k] for k in ("task_id", "ask_id", "text", "session", "options")} == {
        "task_id": "b0-7", "ask_id": ask_id, "text": "Which Raquel: Pérez or Ruiz?", "session": "sess-abc",
        "options": ["Raquel Pérez", "Raquel Ruiz"]}
    assert "among" not in asks[0], "`among` is only an ASK_WHICH's"


def test_options_ride_only_when_the_asker_declared_them(fresh):
    worker_api._register_ask(_rec(), "Which day?")
    assert "options" not in [e for e in fresh.events if e["kind"] == "ask"][0]


def test_the_retained_act_is_on_the_row_not_only_in_ram(fresh):
    rec = _rec()
    act = {"action": "widget_data", "payload": {"widget_id": "mensajeria", "action": "send_to"}}
    ask_id = worker_api._register_ask(rec, "Send it?", action="widget_data", retained=act)
    worker_api._ACTS.clear()                                   # a restart empties the RAM cache
    art = ts.artifact_get("b0-7", asker.ASK_SLOT)
    assert art["ask_id"] == ask_id and art["retained"] == act
    assert [a["ask_id"] for a in worker_api.open_asks()] == [ask_id]


def test_the_screen_answer_by_id_resolves_and_resumes_that_task(fresh):
    rec = _rec()
    ask_id = worker_api._register_ask(rec, "Which Raquel?")
    worker_api._ACTS.clear()                                   # after a restart: same path, no new row
    assert asyncio.run(worker_api.answer_task("b0-7", ask_id, "Raquel Pérez")) is True
    assert ts.task_get("b0-7")["state"] == "running" and not ts.task_get("b0-7")["waiting_for"]
    assert fresh.resumed and fresh.resumed[0][0] == "b0-7" and fresh.resumed[0][1]["answer"] == "Raquel Pérez"
    assert asyncio.run(worker_api.answer_task("b0-7", ask_id, "again")) is False, "an answered question is closed"


def test_a_wrong_ask_id_is_not_an_answer(fresh):
    worker_api._register_ask(_rec(), "Which Raquel?")
    assert asyncio.run(worker_api.answer_task("b0-7", "another", "Raquel Pérez")) is False
    assert ts.task_get("b0-7")["state"] == "waiting" and not fresh.resumed


def test_the_answer_route_says_200_when_open_and_409_when_not(fresh):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from server import tasks_api
    app = FastAPI()
    app.include_router(tasks_api.router)
    c = TestClient(app)
    ask_id = worker_api._register_ask(_rec(), "Which Raquel?")
    r = c.post("/api/tasks/b0-7/answer", json={"ask_id": ask_id, "text": "Pérez"})
    assert (r.status_code, r.json()) == (200, {"ok": True})
    assert c.post("/api/tasks/b0-7/answer", json={"ask_id": ask_id, "text": "Pérez"}).status_code == 409


# ── a yes to a retained act: the confirmation recogniser, never a substring list (§15c) ────────────────────
def _retained(monkeypatch):
    ran = []

    async def _exec(action, payload, rec):
        ran.append(action)
        return {"ok": True}
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    rec = _rec()
    act = {"action": "widget_data", "payload": {"to": "683139819"}}
    return ran, worker_api._register_ask(rec, "¿Se lo envío a Raquel?", action="widget_data", retained=act)


def test_asi_no_never_runs_the_retained_act(fresh, monkeypatch):
    """«así no» CONTAINS «si»: the dead `_is_yes` read it as a yes and EXECUTED the act (§15c)."""
    ran, ask_id = _retained(monkeypatch)
    assert asyncio.run(worker_api.answer(ask_id, "así no")) is False, "no declared answer: its question stands"
    assert ran == []


def test_his_plain_yes_runs_it_once(fresh, monkeypatch):
    ran, ask_id = _retained(monkeypatch)
    from nucleo.request import consent_ask
    from tests.agent_headless.unit.heard import heard
    heard(ask_id)                                                     # delivered, then his words (P3)
    asyncio.run(worker_api.answer(ask_id, consent_ask.yes_no()[0]))   # the declared yes (V2-878 §4b)
    assert ran == ["widget_data"]
    assert fresh.resumed[0][1]["result"] == {"ok": True}, "the resumed session is told the act ran"


def test_the_substring_yes_is_dead(fresh):
    """Disarm: the nine-word substring reader is gone and nothing reads a yes by substring."""
    assert not hasattr(worker_api, "_is_yes") and not hasattr(worker_api_asks, "_is_yes")
    assert worker_api._says_yes("¿Se lo envío?", "así no") is False
    assert worker_api._says_yes("¿Se lo envío?", "okupa la sala") is False


# ── the session ends after asking, and its row learns its session at spawn ─────────────────────────────────
def test_a_parked_session_runs_no_ending(fresh, monkeypatch):
    from nucleo.workers import session_finish as sf
    rec = _rec()
    worker_api._register_ask(rec, "Which Raquel?")
    rec.status = "running"
    assert sf.parked(rec)
    rec.status = "cancelled"
    assert not sf.parked(rec), "a stop is an ending, asked or not"


def test_the_row_learns_its_session_id_and_cwd_at_spawn(fresh):
    from nucleo.workers import session_events as se
    rec = _rec(sid="sess-xyz")
    se._row_learns_its_session(rec, "/tmp/zaelar-task-b0-7")
    row = ts.task_get("b0-7")
    assert (row["session_id"], row["cwd"]) == ("sess-xyz", "/tmp/zaelar-task-b0-7")


def test_an_answer_resumes_the_stored_session_in_the_stored_cwd(fresh):
    _rec()
    ts.task_patch("b0-7", session_id="sess-xyz", cwd="/tmp/w", phase="choosing the recipient", ask="Which Raquel?",
                  waiting_for="user_answer")
    ctx = worker_api_resume.context_for(ts.task_get("b0-7"), {"question": "Which Raquel?", "answer": "Pérez"})
    assert ctx["task_uid"] == "b0-7", "the SAME row continues — no new row for the answer"
    assert (ctx["resume"]["native_sid"], ctx["resume"]["cwd"]) == ("sess-xyz", "/tmp/w")
    rb = ctx["resume"]["rebrief"]
    assert "choosing the recipient" in rb and "Which Raquel?" in rb and "Pérez" in rb, "re-briefed from the ROW"


def test_the_dispatcher_resumes_any_kind_by_id_when_answered():
    """Disarm: `--resume` was web-only; an answer resumes every kind, in the stored cwd."""
    import inspect
    from nucleo.dispatch import session_steps
    src = inspect.getsource(session_steps.build_what_it_runs_with)
    assert 'if (kind == "web" and trusted) or _answered' in src and 'resume.get("cwd")' in src



@pytest.mark.parametrize("refused, other", [
    ({"action": "browser_open", "payload": {"url": "https://mirror-a.example/file"}}, "mirror-b.example"),
    ({"widget": "agenda", "action": "delete", "payload": {"id": "ev-7"}}, "ev-8"),
])
def test_his_no_reaches_the_worker_as_the_identity_of_the_act_it_refused(refused, other):
    """INI-083 side class (pass 4): his no to ONE mirror reached the worker as «he said no», and it dropped every
    third-party source. The resume names the refused act by its identity (card, action, payload as declared), and
    that the no is scoped to it. Disarm: the line without `declined_act` → no identity → red."""
    row = {"id": "b0-8", "title": "w_get the file", "phase": "w_fetching", "waiting_for": "user_answer"}
    entry = {"question": "w_shall I?", "answer": "no", "declined": True, "retained": refused}
    rb = worker_api_resume.rebrief(row, entry)
    ident = refused["payload"].get("url") or refused["payload"].get("id")
    assert ident in rb and "did NOT run" in rb and "scoped to that act" in rb, rb
    assert other not in rb


@pytest.mark.parametrize("failure", ["dispatch", "record", "refused", "none"])
def test_confirm_send_reads_the_receipt_without_dispatching_again(fresh, monkeypatch, failure):
    from nucleo.workers import exit_risk, task_files

    rec = _rec()
    calls = []

    def lost(*args):
        raise OSError("receipt unavailable")

    async def dispatch(*args):
        calls.append(args[0])
        if failure == "dispatch":
            lost()
        return {"ok": failure != "refused", "result": "sample"}

    monkeypatch.setattr(worker_api, "_exec_allow", dispatch)
    monkeypatch.setattr(exit_risk, "his_own_words", lambda *args: True)
    if failure == "record":
        monkeypatch.setattr(task_files, "record", lost)
    ask_id = worker_api._register_ask(rec, "Continue?", action="sample", options=["Yes", "No"],
                                      retained={"action": "sample", "payload": {}})
    asyncio.run(worker_api.answer(ask_id, "Yes", choice=0, resume=False))
    entry = asker.artefact(rec.uid)
    worker_api._ACTS.clear()
    from nucleo.cli import worker_api_retained
    for _ in range(2):
        receipt = asyncio.run(worker_api_retained.confirm_retained(rec))
        assert calls == ["sample"]
        assert receipt == entry["result"]
    if failure in ("dispatch", "record"):
        assert not receipt["ok"] and receipt["outcome"] == "unknown"
        brief = worker_api_resume.rebrief(ts.task_get(rec.uid), entry)
        assert "do not send" in brief and " RAN;" not in brief
    else:
        assert receipt["ok"] == (failure == "none")


@pytest.mark.parametrize("flag", ["undecided", "changes"])
def test_confirm_send_without_approval_hands_his_words_to_the_worker(fresh, monkeypatch, flag):
    from nucleo.cli import worker_api_retained
    entry = {"state": "answered", "answer": "Maybe", "retained": {"action": "sample"}, "result": {flag: True}}
    monkeypatch.setattr(worker_api_retained, "_artefact", lambda uid: entry)
    monkeypatch.setattr("nucleo.workers.exit_risk.his_own_words", lambda *args: True)
    result = asyncio.run(worker_api_retained.confirm_retained(_rec()))
    assert not result["ok"] and result["outcome"] == "his_words"   # the worker decides (INI-103-T14)


@pytest.mark.parametrize("state,result,outcome", [
    ("approved", None, "unknown"),
    ("answered", {"ok": False, "error": "not run"}, "unknown"),
    ("answered", {"ok": False, "outcome": "not_run", "error": "not run"}, "not_run"),
])
def test_an_unavailable_receipt_never_claims_the_act_ran(fresh, monkeypatch, state, result, outcome):
    from nucleo.cli import worker_api_retained
    rec = _rec()
    entry = {"state": state, "retained": {"action": "sample"}, "result": result}
    monkeypatch.setattr(worker_api_retained, "_artefact", lambda uid: entry)
    receipt = asyncio.run(worker_api_retained.confirm_retained(rec))
    assert receipt["outcome"] == outcome
    brief = worker_api_resume.rebrief(ts.task_get(rec.uid), entry)
    assert " RAN;" not in brief and "he said no" not in brief
    assert receipt["error"] in brief


def test_a_failed_schedule_write_also_has_an_uncertain_effect(fresh, monkeypatch):
    from nucleo.circuit import later
    from nucleo.cli import worker_api_retained

    def park(*args, **kwargs):
        raise OSError("schedule receipt unavailable")

    monkeypatch.setattr(later, "park", park)
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3600))
    entry = {"retained": {"action": "sample", "payload": {later.RUN_AT: at}}}
    result = asyncio.run(worker_api_retained._run_held(entry, _rec()))
    assert result["outcome"] == "unknown"


def test_resume_after_an_exit_veto_keeps_the_reason_without_claiming_dispatch(fresh, monkeypatch):
    from unittest.mock import AsyncMock

    from nucleo.workers import exit_gate

    rec = _rec()
    dispatch = AsyncMock()
    monkeypatch.setattr(worker_api, "_exec_allow", dispatch)
    veto = exit_gate.Exit({}, refused="recipient unavailable")
    monkeypatch.setattr(exit_gate, "leave", lambda *args: veto)
    ask_id = worker_api._register_ask(rec, "Continue?", action="sample", options=["Yes", "No"],
                                      retained={"action": "sample", "payload": {}})
    asyncio.run(worker_api.answer(ask_id, "Yes", choice=0, resume=False))
    worker_api._ACTS.clear()
    entry = asker.artefact(rec.uid)
    brief = worker_api_resume.rebrief(ts.task_get(rec.uid), entry)
    dispatch.assert_not_called()
    assert " RAN;" not in brief and veto.refused in brief
    assert entry["result"]["outcome"] == "not_run"


def test_resume_after_run_at_expires_keeps_the_refusal_without_dispatch(fresh, monkeypatch):
    from unittest.mock import AsyncMock, Mock

    from nucleo.circuit import later

    rec = _rec()
    dispatch, park = AsyncMock(), Mock()
    monkeypatch.setattr(worker_api, "_exec_allow", dispatch)
    monkeypatch.setattr(later, "park", park)
    at = time.strftime("%Y-%m-%dT%H:%M:00Z", time.gmtime(time.time() - 3600))
    retained = {"action": "sample", "payload": {later.RUN_AT: at}}
    ask_id = worker_api._register_ask(rec, "Continue?", action="sample", options=["Yes", "No"], retained=retained)
    asyncio.run(worker_api.answer(ask_id, "Yes", choice=0, resume=False))
    worker_api._ACTS.clear()
    entry = asker.artefact(rec.uid)
    brief = worker_api_resume.rebrief(ts.task_get(rec.uid), entry)
    park.assert_not_called()
    dispatch.assert_not_called()
    assert at in entry["result"]["error"] and "(past)" in entry["result"]["error"]
    assert " RAN;" not in brief and entry["result"]["error"] in brief
    assert entry["result"]["outcome"] == "not_run"


def test_resume_after_the_scheduler_refuses_the_clock_does_not_claim_dispatch(fresh, monkeypatch):
    from unittest.mock import AsyncMock, Mock

    from nucleo import circuit
    from nucleo.circuit import later
    from nucleo.pulse import scheduler

    rec = _rec()
    dispatch = AsyncMock()
    settle = Mock(wraps=circuit.settle)
    monkeypatch.setattr(worker_api, "_exec_allow", dispatch)
    monkeypatch.setattr(circuit, "settle", settle)
    monkeypatch.setattr(scheduler, "once", lambda *args, **kwargs: {"ok": False, "id": None, "error": "invalid schedule"})
    at = time.strftime("%Y-%m-%dT%H:%M:00Z", time.gmtime(time.time() + 3600))
    retained = {"action": "sample", "payload": {later.RUN_AT: at}}
    ask_id = worker_api._register_ask(rec, "Continue?", action="sample", options=["Yes", "No"], retained=retained)
    asyncio.run(worker_api.answer(ask_id, "Yes", choice=0, resume=False))
    worker_api._ACTS.clear()
    entry = asker.artefact(rec.uid)
    brief = worker_api_resume.rebrief(ts.task_get(rec.uid), entry)
    dispatch.assert_not_called()
    settle.assert_called_once()
    assert settle.call_args.kwargs["state"] == "failed"
    assert settle.call_args.kwargs["why"] == "clock_not_written"
    assert " RAN;" not in brief and entry["result"]["error"] in brief
    assert entry["result"]["outcome"] == "not_run"


@pytest.mark.parametrize("stream, failed", [(False, False), (True, False), (False, True)])
def test_the_asking_provider_retires_after_the_last_bridge_reply(fresh, monkeypatch, stream, failed):
    from unittest.mock import AsyncMock, Mock
    from starlette.requests import Request
    from nucleo.queue import handoff
    from nucleo.workers.base import WorkerEvent, WorkerSpec
    from nucleo.workers.session import WorkerSession, SessionRecord

    async def probe():
        started, silence, closed = asyncio.Event(), asyncio.Event(), asyncio.Event()
        rec = SessionRecord(task_id="probe", uid="worker-row", goal="Choose a size", native_sid="sid",
                            plan=["Measure", "Choose"], done=1, note="Measured")
        from nucleo import queue
        assert queue.add("worker", rec.goal, task_id=rec.uid)
        assert queue.signal(rec.uid, "start", by="pulse")
        assert queue.signal(rec.uid, "progress", by="owner", session_id=rec.native_sid, playbook="measure", cwd="work")
        monkeypatch.setattr(worker_api, "_verify", lambda key, token: rec)
        calls = []

        class Provider:
            name, paused, alive = "probe", False, False

            async def start(self, prompt, spec):
                self.alive = True

            async def events(self):
                started.set()
                if not stream:
                    await silence.wait()
                while self.alive:
                    await asyncio.sleep(0)
                    yield WorkerEvent(rec.task_id, "progress", {"pct": 1})

            async def stop(self, *, grace):
                calls.append("stop")
                self.alive = failed
                closed.set()

        provider = Provider()
        rec.session = session = WorkerSession(provider, WorkerSpec(), rec)
        session._emit_chip, session._bus, session._finish = Mock(), Mock(), AsyncMock()
        run = asyncio.create_task(session.run(rec.goal))
        try:
            await asyncio.wait_for(started.wait(), 2)
            request = Request({"type": "http"})
            other = await worker_api.worker_act("probe", "token", "files", {}, request=request)
            reply = await worker_api.worker_act("probe", "token", "ask_user", {"question": "Which size?"}, request=request)
            assert rec.parked and rec.waiting_on == "user" and rec.parking_question == rec.ask_corr
            assert not handoff.enter(rec)
            row = ts.task_get(rec.uid)
            point = handoff._read(row)
            assert row["state"] == "waiting" and point["ask_id"] == row["ask_id"]
            assert point["gen"] == asker.artefact(rec.uid)["gen"]
            assert (point["plan"], point["done"], point["next_step"]) == (rec.plan, 1, "Choose")

            async def send(message):
                if message["type"] == "http.response.body":
                    calls.append("body")
                    await asyncio.sleep(0)
                    assert session.alive

            await reply(request.scope, None, send)
            await asyncio.sleep(0)
            assert calls == ["body"] and rec.active_calls == 1
            rec.waiting_on = rec.ask_corr = ""  # the answer can arrive before the first client disconnects
            await other(request.scope, None, send)
            await asyncio.wait_for(closed.wait(), 2)
            await asyncio.wait_for(asyncio.shield(run), 2)
            assert calls == ["body", "body", "stop"] and provider.alive == failed
            assert rec.question_reap_failed == session.alive == failed
            assert rec.status != "cancelled" and rec.active_calls == 0
            session._finish.assert_awaited_once()
        finally:
            silence.set()
            if not session._retired.done():
                session._retired.set_result(None)
            if not run.done():
                run.cancel()
                await asyncio.gather(run, return_exceptions=True)

    asyncio.run(probe())
