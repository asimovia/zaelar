"""Interleave real row operations with one authenticated bridge request, without a model or connector."""
import asyncio
import json
import time
from unittest.mock import AsyncMock, Mock

import pytest

from memory import tasks_store as ts
from nucleo import dispatch, wording
from nucleo.cli import worker_api
from nucleo.dispatch import control
from nucleo.request import send_receipt
from nucleo.workers import exit_gate, task_record
from tests.infrastructure.unit.core.test_observability_flows import _settle, wired  # noqa: F401
from tests.agent_headless.unit.switchboard.test_the_group_of_2026_11_18_replayed import SEND, review_call, world  # noqa: F401


T1 = 5000    # the order's inbox seal; the row itself is written at the wall clock, long after (t3)


def _inbox_with_his_words(monkeypatch, at_ms: int, account: str = "") -> None:
    """The manager's inbox holds his words, routing delayed: accepted, no run has decided where they go. `account`:
    whose manager it is — the send's own (default) or a second one."""
    from types import SimpleNamespace
    from conversation.store.memory import MemoryStore
    from nucleo.conversation_host import sessions
    from tests.conversation.unit.convkit import Harness
    from conversation.config import Config
    h = Harness(MemoryStore(), grace=False, config=Config(model_timeout_max_ms=1000))   # its bound: 2 s, nobody routes

    h.live = False                                          # nothing pumps: no run takes them
    h.typed("Wait, change the text", at_ms)
    assert h.conv.inbox.in_course()[1] is not None
    from observability import identity
    rt, mine = SimpleNamespace(conv=h.conv), account or identity.user_id()
    monkeypatch.setattr(sessions, "runtimes", lambda: [rt])
    monkeypatch.setattr(sessions, "get", lambda acct: rt if acct == mine else None)
    return h


def _routed_later(h, then=None, outcome="told", next_yes=0) -> None:
    """The manager decides where those words go a moment later: `then` (if any) runs, and they are accounted with
    `outcome`; `next_yes`: a later entry of his sealed then, resolved (a second yes after a failed turn)."""
    async def later():
        await asyncio.sleep(0.3)
        if then:
            await then()
        h.conv.inbox.account([r["env"]["id"] for r in h.conv.inbox.rows()], outcome, h.clock.now_ms())
        if next_yes:
            await asyncio.sleep(0.3)
            h.typed("Yes, and you send it", next_yes)
            h.conv.inbox.account([r["env"]["id"] for r in h.conv.inbox.rows()], "told", h.clock.now_ms())
    asyncio.get_running_loop().create_task(later())


@pytest.mark.parametrize("event", ["unchanged", "cancel_before_gate", "cancel_after_gate", "cancel_other",
                                    "unread", "unread_other", "dictation", "inbox_between", "inbox_tie",
                                    "inbox_before", "inbox_routed", "inbox_corrects",
                                    "inbox_failed", "inbox_failed_then_yes", "inbox_other_account"])
def test_a_released_send_still_belongs_to_its_row(world, monkeypatch, event):
    """The worker's citation is input. A line still queued is not a classified decision. `inbox_*`: the order
    entered the inbox at t1 (its seal, kept on the card); a correction of his is still in the manager's inbox, routing
    delayed, not on the row — the reservation reads it in the same operation (`exit_claim._unread`), by ORDER OF
    ENTRY: sealed at t2 > t1 while the row was written later still (t3) → nothing sent; sealed in the same ms → nothing
    sent; sealed before t1 → sent. Disarm (seen red): comparing with the row's write time instead → `between` sends;
    a strict `>` → `tie` sends.
    `inbox_routed`: those words are routed elsewhere (a second yes) while the act waits (`exit_claim.routed_after`,
    `sessions.routed`) → it goes once more and is sent, no new question; `inbox_corrects`: routed as a change to this row
    → held, nothing sent. Disarm (seen red): `routed_after` not waiting → `inbox_routed` is not sent.
    `inbox_failed`: his correction's turn failed (accounted `failed`, routed nowhere) → still held, nothing sent;
    `inbox_failed_then_yes`: a later entry of his resolved (a second yes) → sent once. Disarm (seen red): taking
    leaving the inbox as decided (`unaccounted` for `unresolved`) → `inbox_failed` sends the old text.
    `inbox_other_account`: the words wait in a second account's manager inbox → they never hold this
    send. Disarm (seen red): reading every account's inbox → nothing sent."""
    order = "Tell Odile Varga good night"
    waiver = "send it without asking me"
    heard = order if event == "dictation" else order + ", " + waiver
    rec = world.rec("send-row", heard)
    other = world.rec("other-row", "Compare two offers")
    for r in (rec, other):
        r.session, r.task, r.injects, r.status, r.goal, r.label = None, None, [], "running", r.heard[0], ""
    monkeypatch.setattr(dispatch, "_SESSIONS", {r.task_id: r for r in (rec, other)})
    monkeypatch.setattr(dispatch, "sync_state", Mock())
    monkeypatch.setattr(worker_api, "_ACTS", {})
    monkeypatch.setattr(wording, "word_soon", AsyncMock(side_effect=lambda *a, **k: k["fallback"]))
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": heard,
                                              "entered": {"ms": T1, "ivs": ["iv_order"]}}})
    payload = {**SEND, "payload": {**SEND["payload"], "confirmed_by": order if event == "dictation" else waiver}}
    if event != "dictation":
        assert review_call(rec, payload)["ok"]
    change = "Wait, change the text"
    target = other if event.endswith("_other") else rec
    act, leave = worker_api._one_act, exit_gate.leave
    trace = []

    async def after_auth(record, action, call):
        assert record is rec
        if event in ("cancel_before_gate", "cancel_other"):
            assert control.cancel_row(target.uid) == "cancelled"
        if event.startswith("inbox_") and not trace:     # his words arrive once, before the first try
            h = _inbox_with_his_words(monkeypatch, {"before": T1 - 1, "tie": T1}.get(event[6:], T1 + 1),
                                      "another-account" if event == "inbox_other_account" else "")
            if event.startswith("inbox_failed"):
                _routed_later(h, outcome="failed", next_yes=T1 + 2 if event == "inbox_failed_then_yes" else 0)
            if event in ("inbox_routed", "inbox_corrects"):
                async def to_this_row():
                    assert await control.to_row(ts.task_get(rec.uid), change, his=True) == [rec.task_id]
                _routed_later(h, to_this_row if event == "inbox_corrects" else None)
        if event.startswith("unread"):
            assert await control.to_row(ts.task_get(target.uid), change, his=True) == [target.task_id]
            assert task_record.waiting_his(target.uid) and target.injects[-1].state == "pending"
        return await act(record, action, call)

    def at_gate(*args, **kwargs):
        result = leave(*args, **kwargs)
        trace.append(result.verdict)
        if event == "cancel_after_gate":
            assert result.released and control.cancel_row(rec.uid) == "cancelled"
        return result

    async def local_send(action, call, record):
        trace.append((ts.task_get(record.uid)["state"], bool(task_record.waiting_his(record.uid))))
        return {"ok": True}

    followed = AsyncMock(wraps=send_receipt.run_followed)
    monkeypatch.setattr(worker_api, "_one_act", after_auth)
    monkeypatch.setattr(exit_gate, "leave", at_gate)
    monkeypatch.setattr(send_receipt, "run_followed", followed)
    monkeypatch.setattr(worker_api, "_exec_allow", local_send)
    monkeypatch.setattr(send_receipt, "follow_soon", Mock())
    out = asyncio.run(worker_api.worker_act(rec.task_id, dispatch.rec_token(rec), "widget_data", payload))
    body = json.loads(out.body)
    assert out.status_code == 200
    if event.startswith("cancel"):
        assert ts.task_get(target.uid)["state"] == "cancelled"
    if event == "unread_other":
        assert task_record.waiting_his(other.uid)
    if event in ("inbox_routed", "inbox_failed_then_yes"):
        assert body["ok"] and trace == ["released", "released", ("running", False)], trace
        followed.assert_awaited_once()
    elif event in ("unchanged", "cancel_other", "unread_other", "inbox_before", "inbox_other_account"):
        assert body["ok"] and trace == ["released", ("running", False)]
        followed.assert_awaited_once()
    else:
        assert not followed.await_count, (trace, body.get("injections"))
        if event == "dictation":
            assert trace == ["ask"]


@pytest.mark.parametrize("event", ["ram", "row", "system", "session_cancel", "row_cancel", "pause", "bad_time"])
def test_a_worker_reconsiders_only_after_reading_its_pending_line(world, monkeypatch, event):
    from nucleo.circuit import waits
    from nucleo.workers import state_now
    from nucleo.workers.session import Inject

    waiver = "send without asking"
    rec = world.rec("pending-line", "Tell Odile Varga good night, " + waiver)
    rec.injects, rec.status = [], "running"
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": rec.heard[0]}})
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    monkeypatch.setattr(state_now, "snapshot", lambda uid: {})
    monkeypatch.setattr(send_receipt, "follow_soon", Mock())
    send = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(worker_api, "_exec_allow", send)
    line = "How is it going?"
    payload = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver}}
    assert review_call(rec, payload)["ok"]
    if event == "row":
        task_record.said(rec.uid, line)
    elif event in ("ram", "system"):
        rec.injects.append(Inject(text=line, ts=0, source="system" if event == "system" else "operator"))
    elif event == "session_cancel":
        rec.status = "cancelled"
    elif event == "row_cancel":
        ts.task_patch(rec.uid, state="cancelled")
    elif event == "pause":
        ts.task_patch(rec.uid, state="waiting", waiting_for=waits.USER_ANSWER)
    else:
        payload["payload"]["run_at"] = "invalid time"

    def call(action="widget_data"):
        response = asyncio.run(worker_api.worker_act(rec.task_id, dispatch.rec_token(rec), action,
                                                     payload if action == "widget_data" else {}))
        return json.loads(response.body)

    result = call()
    if event != "system":
        send.assert_not_awaited()
        assert not result["ok"] and result["outcome"] == "not_run" and result["injections"] == []
    if event in ("row", "ram"):
        assert "bridge act state" in result["error"]
        assert ts.task_get(rec.uid)["state"] == "running"
        update, = call("state")["injections"]
        assert update["text"] == line and update["source"] == "operator"
        assert call("state")["injections"] == [update]
        assert not call()["ok"]
        assert _bridge(rec, "reviewed", {**update, "decision": "status"})["ok"]
        assert call("state")["injections"] == []
        assert call()["ok"]  # a fresh worker call after reading a status query
    elif event == "system":
        assert result["ok"] and result["injections"] == [{"text": line, "source": "system"}]
    else:
        assert result["error"]
        if event == "bad_time":
            assert "run_at" in result["error"] and not result.get("scheduled")
        return
    send.assert_awaited_once()


@pytest.mark.parametrize("author", ["system", "operator", "legacy"])
def test_a_cited_line_must_be_the_operators_own(world, monkeypatch, author):
    from nucleo.workers import exit_risk

    rec = world.rec("author", "Tell Odile Varga good night")
    rec.session, rec.injects = None, []
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    words = "send without asking"
    if author == "legacy":
        ts.artifact_put(rec.uid, task_record.SAID_SLOT, [{"text": words, "at": 1}])
    else:
        assert asyncio.run(control.to_row(ts.task_get(rec.uid), words, his=author == "operator")) == [rec.task_id]
    call = {**SEND, "payload": {**SEND["payload"], "confirmed_by": words}}
    assert exit_gate.leave(rec, "widget_data", call).verdict == "ask"
    assert exit_risk.his_own_words(rec.uid, words) == (author != "system")


def test_a_pause_during_wording_cannot_become_a_confirmation(world, monkeypatch):
    from nucleo import queue
    from nucleo.circuit import asker
    from nucleo.workers import ended

    rec = world.rec("worker", "Tell Odile Varga good night")
    rec.uid = queue.add("worker", rec.heard[0])
    queue.signal(rec.uid, "start", by="pulse")
    rec.session, rec.injects, rec.status = None, [], "running"
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    monkeypatch.setattr(worker_api, "_ACTS", {})
    send = AsyncMock()
    monkeypatch.setattr(worker_api, "_exec_allow", send)

    async def pause(*args, **kwargs):
        assert control.pause_row(rec.uid) == ""
        assert ended.paused(ts.task_get(rec.uid))
        return kwargs["fallback"]

    word = AsyncMock(side_effect=pause)
    monkeypatch.setattr(wording, "word_soon", word)
    out = asyncio.run(worker_api.worker_act(rec.task_id, dispatch.rec_token(rec), "widget_data", dict(SEND)))
    word.assert_awaited_once()
    send.assert_not_awaited()
    assert ended.paused(ts.task_get(rec.uid)) and not asker.artefact(rec.uid)
    assert json.loads(out.body)["outcome"] == "not_run"


@pytest.mark.parametrize("pending", ["row", "ram", "system", "none", "status", "change"])
def test_authorizing_the_held_call_is_distinct_from_a_pending_instruction(world, monkeypatch, pending):
    from nucleo.circuit import asker
    from nucleo.workers.session import Inject

    rec = world.rec("held", "Tell Odile Varga good night")
    rec.session, rec.injects, rec.status = None, [], "running"
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    monkeypatch.setattr(worker_api, "_ACTS", {})
    send = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(worker_api, "_exec_allow", send)
    monkeypatch.setattr(send_receipt, "follow_soon", Mock())
    monkeypatch.setattr("nucleo.request.errand_end.resumes_on_receipt", Mock())
    ask = worker_api._register_ask(rec, "Send?", retained={"action": "widget_data", "payload": SEND})
    if pending in ("row", "status", "change"):
        task_record.said(rec.uid, "Different text")
        if pending != "row":
            item, = control.take_pending_injects(rec.task_id)
            assert _bridge(rec, "reviewed", {**item, "decision": pending, "scope": "task"})["ok"]
    if pending in ("ram", "system"):
        rec.injects.append(Inject(text="Different text", ts=0, source="system" if pending == "system" else "operator"))
    assert asyncio.run(worker_api.answer(ask, "Yes", choice=0, resume=False))
    result = asker.artefact(rec.uid)["result"]
    if pending in ("row", "ram", "change"):
        send.assert_not_awaited()
        assert result["outcome"] == "not_run" and "bridge act state" in result["error"]
        if pending != "change":
            assert task_record.waiting_his(rec.uid) if pending == "row" else rec.injects[0].state == "pending"
    else:
        assert result["ok"]
        send.assert_awaited_once()


def _bridge(rec, action, payload=None):
    out = asyncio.run(worker_api.worker_act(rec.task_id, dispatch.rec_token(rec), action, payload or {}))
    return json.loads(out.body)


def test_lost_delivery_and_restart_keep_one_order_across_channels(world, monkeypatch):
    from memory import db
    from types import SimpleNamespace
    from nucleo.workers.session import WorkerSession
    from nucleo.workers import state_now

    rec = world.rec("row", "Compare two offers")
    rec.injects = []
    backend = SimpleNamespace(send=AsyncMock())
    rec.session = WorkerSession(backend, SimpleNamespace(model=""), rec)
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    monkeypatch.setattr(state_now, "snapshot", lambda uid: {})
    for _ in range(2):
        assert asyncio.run(control.to_row(ts.task_get(rec.uid), "same", his=True)) == [rec.task_id]
    first, second = _bridge(rec, "state")["injections"]
    assert first["id"] != second["id"] and (first["seq"], second["seq"]) == (1, 2)
    for call, line in zip(backend.send.await_args_list, (first, second), strict=True):
        assert line["id"] in call.args[0] and "reviewed" in call.args[0]
    db.reset_db()
    rec.session, rec.injects = None, []
    assert _bridge(rec, "state")["injections"] == [first, second]
    assert not _bridge(rec, "reviewed", {**second, "decision": "status"})["ok"]
    assert not _bridge(rec, "reviewed", {**first, "id": second["id"], "decision": "status"})["ok"]
    ack = {**first, "decision": "status"}
    other = world.rec("other", "Other task")
    other.injects = []
    dispatch._SESSIONS[other.task_id] = other
    task_record.said(other.uid, "same")
    assert not _bridge(other, "reviewed", ack)["ok"]
    assert task_record.waiting_his(other.uid)
    assert _bridge(rec, "reviewed", ack)["injections"] == [second]
    assert _bridge(rec, "reviewed", ack)["ok"]
    assert not _bridge(rec, "reviewed", {**ack, "decision": "change", "scope": "task"})["ok"]
    assert _bridge(rec, "reviewed", {**second, "decision": "change", "scope": "task"})["ok"]
    assert not task_record.waiting_his(rec.uid)


@pytest.mark.parametrize("event", ["new", "cancel", "reviewed", "unchanged", "session", "replaced"])
def test_only_the_current_request_can_begin_dispatch(world, monkeypatch, event):
    from memory import db
    from nucleo.workers import state_now

    waiver = "send without asking"
    rec = world.rec("live", "Tell Odile Varga good night, " + waiver)
    rec.injects, rec.status = [], "running"
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": rec.heard[0]}})
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    monkeypatch.setattr(state_now, "snapshot", lambda uid: {})
    send = AsyncMock(return_value={"ok": False, "error": "unknown"})
    monkeypatch.setattr(worker_api, "_exec_allow", send)
    payload = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver}}
    assert review_call(rec, payload)["ok"]
    followed = send_receipt.run_followed

    async def between(record, action, call, run, **kw):
        if event == "cancel":
            ts.task_patch(rec.uid, state="cancelled")
        elif event == "session":
            rec.session = rec.task = None
            monkeypatch.setattr(dispatch, "sync_state", Mock())
            assert control.cancel_session(rec.task_id)
        elif event == "replaced":
            dispatch._SESSIONS[rec.task_id] = world.rec("replacement", "another goal")
        elif event != "unchanged":
            task_record.said(rec.uid, "later")
            if event == "reviewed":
                line, = control.take_pending_injects(rec.task_id)
                assert (await worker_api._one_act(rec, "reviewed", {**line, "decision": "change", "scope": "task"}))["ok"]
        return await followed(record, action, call, run, **kw)

    monkeypatch.setattr(send_receipt, "run_followed", between)
    result = _bridge(rec, "widget_data", payload)
    if event != "unchanged":
        send.assert_not_awaited()
        assert result["outcome"] == "not_run"
    else:
        db.reset_db()
        assert not _bridge(rec, "widget_data", payload)["ok"]
        send.assert_awaited_once()


def test_intervention_trace_is_correlated_and_content_free(wired, world, monkeypatch):
    from observability import flows, identity
    from nucleo.workers import state_now

    identity.begin_session("test")
    waiver = "send without asking"
    rec = world.rec("trace-row", "Tell Odile Varga good night, " + waiver)
    rec.injects, rec.status = [], "running"
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": rec.heard[0]}})
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    monkeypatch.setattr(state_now, "snapshot", lambda uid: {})
    monkeypatch.setattr(worker_api, "_exec_allow", AsyncMock(return_value={"ok": False, "error": "private-error"}))
    payload = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver}}
    assert _decide(rec, payload, "waive")["ok"]
    from types import SimpleNamespace
    from nucleo.workers.session import WorkerSession
    backend = SimpleNamespace(send=AsyncMock(side_effect=OSError("private-transport")))
    rec.session = WorkerSession(backend, SimpleNamespace(model=""), rec)
    assert asyncio.run(control.to_row(ts.task_get(rec.uid), "private-line", his=True)) == [rec.task_id]
    assert not _bridge(rec, "widget_data", payload)["ok"]
    line, = _bridge(rec, "state")["injections"]
    assert _bridge(rec, "state")["injections"] == [line]
    assert not _bridge(rec, "reviewed", {**line, "decision": "private-decision"})["ok"]
    assert _bridge(rec, "reviewed", {**line, "decision": "status"})["ok"]
    assert not _bridge(rec, "widget_data", payload)["ok"]
    _settle()
    rows = [json.loads(e["payload"]) for e in flows.events(limit=100) if e["kind"] == "task"]
    events = [r for r in rows if r.get("label") == "worker intervention"]
    assert not any(value in json.dumps(events) for value in ("private-", "Varga", waiver, "good night", dispatch.rec_token(rec)))
    notes = [r for r in events if r.get("intervention_id") == line["id"]]
    assert {(e["task_id"], e["seq"]) for e in notes} == {(rec.uid, 1)}
    assert {e["stage"] for e in notes} == {"accepted", "attempt", "failed", "delivery", "redelivery", "review"}
    order = _bridge(rec, "state")["result"]["order"]
    grant = [r for r in events if r.get("intervention_id") == order["id"]]
    assert {e["stage"] for e in grant} == {"review", "gate", "reserve", "start", "result"}
    assert len({e["authorization_id"] for e in grant}) == 1 and all(e["authorization_id"] for e in grant)
    assert all(e["seq"] == 0 and not {"who", "slots", "why", "subject"}.intersection(e) for e in grant)
    assert not any("exit door:" in e["label"] for e in rows)
    chain = notes + grant
    assert {e["stage"] for e in chain if e["channel"] == "stdin"} == {"attempt", "failed"}
    assert all(e["plan"] == 0 for e in chain)
    assert {"pending", "uncertain", "transport"} <= {e.get("reason") for e in chain}
    assert len({e["effect_id"] for e in chain if e.get("effect_id")}) == 1
    refs = {e["act_ref"] for e in chain if e["stage"] in ("gate", "reserve", "start", "result")}
    assert len(refs) == 1 and all(refs)
    assert any(e.get("reason") == "pending" and e.get("act_ref") in refs for e in chain)
    assert all(e["ms"] >= 0 for e in chain)


@pytest.mark.parametrize("event", ["wait", "defer", "cancel", "observer_error"])
def test_only_a_current_plan_may_schedule(world, monkeypatch, event):
    from nucleo.circuit import later
    from nucleo.workers import exit_claim
    from voice import observer

    waiver = "send without asking"
    rec = world.rec("timer", "Tell Odile Varga good night, " + waiver)
    rec.injects, rec.status = [], "running"
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": rec.heard[0]}})
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    clock = Mock(return_value={"ok": True, "scheduled": True})
    monkeypatch.setattr(later, "park", clock)
    send = AsyncMock()
    monkeypatch.setattr(worker_api, "_exec_allow", send)
    emit = observer.emit

    def observe(kind, label, *args, **kwargs):
        if label == "worker intervention":
            if event == "observer_error":
                raise OSError()
            if event == "cancel" and kwargs["extra"]["stage"] == "reserve":
                ts.task_patch(rec.uid, state="cancelled")
        return emit(kind, label, *args, **kwargs)

    monkeypatch.setattr(observer, "emit", observe)
    monkeypatch.setattr(exit_gate, "asks_by_itself", lambda *a: False)  # a permissive standing rule
    task_record.said(rec.uid, "time update")
    line, = control.take_pending_injects(rec.task_id)
    decision = "wait" if event == "wait" else "defer"
    assert _bridge(rec, "reviewed", {**line, "decision": decision, "scope": "task"})["ok"]
    assert exit_claim.version(rec.uid) == (1, int(decision == "defer"))
    payload = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver}}
    assert not _bridge(rec, "widget_data", payload)["ok"]
    timed = {**payload, later.RUN_AT: "2h"}
    result = _bridge(rec, "widget_data", timed)
    if event in ("wait", "cancel"):
        assert not result["ok"]
        clock.assert_not_called()
    else:
        assert result["scheduled"]
        assert not _bridge(rec, "widget_data", timed)["ok"]
        clock.assert_called_once()
    send.assert_not_awaited()


@pytest.mark.parametrize("decision", ["stop", "wait", "defer"])
def test_a_decision_over_one_act_survives_changes_to_another(world, monkeypatch, decision):
    waiver = "send without asking"
    rec = world.rec("scope", "Tell Odile Varga good night, " + waiver)
    rec.injects, rec.status = [], "running"
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": rec.heard[0]}})
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    send = AsyncMock(return_value={"ok": False})
    monkeypatch.setattr(worker_api, "_exec_allow", send)
    first = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver}}
    other = {**first, "payload": {**first["payload"], "text": "Good morning"}}
    monkeypatch.setattr(exit_gate, "asks_by_itself", lambda *a: False)  # the waiver is not the reason for the veto
    for choice, act in ((decision, first), ("change", other)):
        task_record.said(rec.uid, "one change")
        line, = control.take_pending_injects(rec.task_id)
        assert _bridge(rec, "reviewed", {**line, "decision": choice, "scope": "act",
                                         "act": {"action": "widget_data", "payload": act}})["ok"]
    assert _bridge(rec, "widget_data", first)["outcome"] == "not_run"
    send.assert_not_awaited()
    _bridge(rec, "widget_data", other)
    send.assert_awaited_once()


def test_a_reservation_from_another_process_is_exclusive(world, monkeypatch):
    from nucleo import runtime_ids
    from nucleo.workers import exit_claim

    rec = world.rec("reservation", "Tell Odile Varga good night")
    rec.injects = []
    first, denied = exit_claim.reserve(rec, "widget_data", SEND, (0, 0))
    assert first and not denied
    monkeypatch.setattr(runtime_ids, "boot_id", lambda: "different")
    assert exit_claim.reserve(rec, "widget_data", SEND, (0, 0))[1]["outcome"] == "not_run"
    assert not first.check("start")


def test_a_time_becoming_now_still_checks_before_dispatch(world, monkeypatch):
    from nucleo.circuit import later

    rec = world.rec("now", "Tell Odile Varga good night")
    rec.injects = []
    monkeypatch.setattr(later, "parks", lambda *a, **k: (None, SEND))
    send = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(worker_api, "_exec_allow", send)
    result, call, claim = worker_api._prepare(rec, "widget_data", {**SEND, "run_at": "2h"}, (0, 0), "asked")
    assert result is None
    task_record.said(rec.uid, "a change")
    assert asyncio.run(worker_api._dispatch("widget_data", call, rec, claim))["outcome"] == "not_run"
    send.assert_not_awaited()


def test_a_clock_claim_keeps_the_normalized_instant_and_late_policy(world, monkeypatch):
    from nucleo.circuit import later
    from nucleo.workers import exit_claim

    rec = world.rec("clock", "Tell Odile Varga good night")
    rec.injects = []
    call, bad = later.lift("widget_data", {**SEND, "run_at": "2h"})
    assert not bad
    first, denied = exit_claim.reserve(rec, "widget_data", call, (0, 0))
    assert first and not denied
    assert exit_claim.reserve(rec, "widget_data", {**call, "if_late": "ask"}, (0, 0))[1]["outcome"] == "not_run"
    assert not exit_claim.reserve(rec, "widget_data", {**call, "if_late": "drop"}, (0, 0))[1]
    other, bad = later.lift("widget_data", {**SEND, "run_at": "3h"})
    assert not bad and not exit_claim.reserve(rec, "widget_data", other, (0, 0))[1]


def test_an_unread_instruction_blocks_creating_a_reminder_but_not_listing(world, monkeypatch):
    rec = world.rec("reminder", "Remind me tomorrow")
    rec.injects = []
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    run = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(worker_api, "_exec_allow", run)
    task_record.said(rec.uid, "wait")
    assert _bridge(rec, "schedule", {"when": "2h", "say": "a reminder"})["outcome"] == "not_run"
    run.assert_not_awaited()
    assert _bridge(rec, "schedules")["injections"][0]["seq"] == 1
    run.assert_awaited_once()


def test_only_an_expired_unstarted_claim_can_be_replaced(world, monkeypatch):
    from nucleo.workers import exit_claim
    from types import SimpleNamespace
    import time

    now = time.time()
    clock = SimpleNamespace(time=lambda: now, monotonic=time.monotonic)
    monkeypatch.setattr(exit_claim, "time", clock)
    rec = world.rec("lease", "Tell Odile Varga good night")
    rec.injects = []

    def reserve():
        return exit_claim.reserve(rec, "widget_data", SEND, (0, 0))

    old, denied = reserve()
    assert not denied and reserve()[1]
    now += 3600
    current, denied = reserve()
    assert not denied and current.effect == old.effect
    assert old.check("start")["outcome"] == "not_run"
    assert not current.check("start")
    now += 3600
    assert reserve()[1]["outcome"] == "not_run"
    current.finish({"ok": False})
    now += 3600
    assert reserve()[1]["outcome"] == "not_run"


def test_repeating_one_relative_instruction_later_does_not_move_its_clock(world, monkeypatch):
    from nucleo.circuit import later
    from types import SimpleNamespace
    import time

    now = time.time()
    monkeypatch.setattr(later, "time", SimpleNamespace(time=lambda: now, strftime=time.strftime, localtime=time.localtime))
    waiver = "send without asking"
    rec = world.rec("relative", "Tell Odile Varga good night, " + waiver)
    rec.injects = []
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": rec.heard[0]}})
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    clock = Mock(return_value={"ok": True, "scheduled": True})
    monkeypatch.setattr(later, "park", clock)
    payload = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver, "run_at": "2h"}}
    assert review_call(rec, payload)["ok"]
    assert _bridge(rec, "widget_data", payload)["scheduled"]
    now += 90
    assert _bridge(rec, "widget_data", payload)["outcome"] == "not_run"
    clock.assert_called_once()


@pytest.mark.parametrize("action", ["widget_data", "schedule"])
def test_a_timed_veto_names_its_own_clock_and_late_policy(world, action):
    from nucleo.workers import exit_claim
    from nucleo.circuit import later

    rec = world.rec("times", "Tell Odile Varga good night")
    rec.injects = []

    def call(when, late):
        if action == "schedule":
            return {"say": "a reminder", "when": when, "if_late": late}
        return later.lift(action, {**SEND, "run_at": when, "if_late": late})[0]

    task_record.said(rec.uid, "No")
    line, = task_record.take(rec.uid, [])
    target = {"action": action, "payload": call("2h", "ask")}
    assert task_record.review(rec, {**line, "decision": "stop", "scope": "act", "act": target})["ok"]
    assert exit_claim.reserve(rec, action, call("2h", "ask"), (1, 0))[1]
    assert not exit_claim.reserve(rec, action, call("3h", "ask"), (1, 0))[1]
    assert not exit_claim.reserve(rec, action, call("2h", "drop"), (1, 0))[1]


@pytest.mark.parametrize("backend,expected", [("codex", "unsupported"), ("grok", "unsupported"),
                                                ("closed", "closed"), ("broken", "failed"), ("open", "written")])
def test_stdin_attempts_are_not_acknowledgements(world, monkeypatch, backend, expected):
    from types import SimpleNamespace
    from nucleo.workers.providers.claude import ClaudeCodeSession
    from nucleo.workers.providers.codex import CodexSession
    from nucleo.workers.providers.grok import GrokSession
    from nucleo.workers.session import WorkerSession

    rec = world.rec("pipe", "Compare two offers")
    rec.injects = []
    provider = {"codex": CodexSession, "grok": GrokSession}.get(backend, ClaudeCodeSession)()
    if backend in ("broken", "open"):
        pipe = SimpleNamespace(write=Mock(), drain=AsyncMock(side_effect=OSError() if backend == "broken" else None))
        provider._proc = SimpleNamespace(stdin=pipe, returncode=None)
    session = WorkerSession(provider, SimpleNamespace(model=""), rec)
    trace = Mock()
    monkeypatch.setattr(task_record, "trace", trace)
    asyncio.run(session.inject("update"))
    assert [c.args[2] for c in trace.call_args_list if c.args[3] == "stdin"] == ["attempt", expected]
    line, = session.take_pending_injects()
    assert line["id"] == rec.injects[0].intervention["id"]
    assert task_record.waiting_his(rec.uid)


def test_an_expired_part_cannot_hide_a_started_part_of_a_batch(world, monkeypatch):
    from nucleo.workers import exit_claim
    from types import SimpleNamespace
    import time

    now = time.time()
    monkeypatch.setattr(exit_claim, "time", SimpleNamespace(time=lambda: now, monotonic=time.monotonic))
    rec = world.rec("batch", "Deliver both messages")
    rec.injects = []
    other = {**SEND, "payload": {**SEND["payload"], "text": "Good morning"}}
    batch = {**SEND, "payload": {"sends": [SEND["payload"], other["payload"]]}}

    def reserve(call):
        return exit_claim.reserve(rec, "widget_data", call, (0, 0))

    one, denied = reserve(SEND)
    assert not denied
    two, denied = reserve(other)
    assert not denied and not two.check("start")
    now += exit_claim.RESERVATION_S + 1
    attempt, denied = reserve(batch)
    assert set(one.keys + two.keys) <= set(attempt.keys)
    assert denied["outcome"] == "not_run" and attempt.effect == two.effect
    fresh, denied = reserve(SEND)
    assert not denied and fresh.effect == one.effect
    assert one.check("start") and not fresh.check("start")


def test_a_clock_veto_survives_the_transition_to_immediate_execution(world, monkeypatch):
    from nucleo.circuit import later
    from nucleo.workers import exit_claim
    from types import SimpleNamespace
    import time

    now = time.time()
    instant = int(now // 60 + 10) * 60
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(instant))
    monkeypatch.setattr(later, "time", SimpleNamespace(time=lambda: now, strftime=time.strftime, localtime=time.localtime))
    rec = world.rec("boundary", "Tell Odile Varga good night")
    rec.injects = []
    task_record.said(rec.uid, "No")
    note, = task_record.take(rec.uid, [])
    payload = {**SEND, "run_at": stamp, "if_late": "drop"}
    assert task_record.review(rec, {**note, "decision": "stop", "scope": "act",
                                    "act": {"action": "widget_data", "payload": payload}})["ok"]
    now = instant - 30
    lifted, bad = later.lift("widget_data", payload)
    assert not bad and "run_at" not in lifted
    assert exit_claim.reserve(rec, "widget_data", lifted, (1, 0), original=stamp)[1]
    claim, denied = exit_claim.reserve(rec, "widget_data", {**lifted, "if_late": "run"}, (1, 0), original=stamp)
    assert not denied and not claim.check("start")
    assert exit_claim.reserve(rec, "widget_data", SEND, (1, 0))[1]


def _order(world, monkeypatch, uid="order", words="send without asking"):
    from conversation.manager.before_model import observation
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.circuit import ledger
    from nucleo.workers import state_now

    rec = world.rec(uid, words)
    rec.injects, rec.status = [], "running"
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    monkeypatch.setattr(state_now, "snapshot", lambda uid: {})
    monkeypatch.setattr(wording, "word_soon", AsyncMock(side_effect=lambda *a, **k: k["fallback"]))
    monkeypatch.setattr(routing, "said", lambda: words)
    token = observation.set({"iv": "operator-turn", "words": words})
    try:
        card = ledger.card_of(acts_tasks.errand_context({}))
    finally:
        observation.reset(token)
    ts.task_patch(uid, progress={"card": card})
    return rec, {**SEND, "payload": {**SEND["payload"], "confirmed_by": words}}


def _decide(rec, call, decision, source=None):
    order = source or _bridge(rec, "state")["result"]["order"]
    return _bridge(rec, "reviewed", {**order, "scope": "act", "decision": decision,
                                      "act": {"action": "widget_data", "payload": call}})


@pytest.mark.parametrize("event", ["status", "change", "revoke", "ask", "recipient", "content", "platform",
                                    "batch", "time", "late", "missing", "external", "other", "lost", "mutated"])
def test_a_waiver_belongs_to_one_intervention_and_one_exact_act(world, monkeypatch, event):
    from nucleo.circuit import ledger
    from nucleo.workers import exit_review

    rec, call = _order(world, monkeypatch)
    if event in ("missing", "external"):
        ts.task_patch(rec.uid, progress={"card": ledger.card_of({"heard": rec.heard[0], "origin": event})})
        assert not _bridge(rec, "state")["result"]["order"]
        assert not _decide(rec, call, "waive")["ok"]
        assert exit_gate.leave(rec, "widget_data", call).verdict == "ask"
        return
    if event == "late":
        from nucleo.circuit import later
        call = later.lift("widget_data", {**call, "run_at": "2h", "if_late": "drop"})[0]
    assert _decide(rec, call, "waive")["ok"]
    assert exit_gate.leave(rec, "widget_data", call).verdict == "released"
    if event in ("status", "change", "revoke", "ask"):
        task_record.said(rec.uid, "one update")
        line, = _bridge(rec, "state")["injections"]
        if event in ("ask", "revoke"):
            assert _decide(rec, call, event, line)["ok"]
        else:
            assert _bridge(rec, "reviewed", {**line, "decision": event, "scope": "task"})["ok"]
    elif event in ("recipient", "content", "platform", "batch"):
        updates = {"recipient": {"contact": "Other Person"}, "content": {"text": "Good Night"},
                   "platform": {"platform": "telegram"}, "batch": {"sends": [SEND["payload"], SEND["payload"]]}}
        call = {**call, "payload": {**call["payload"], **updates[event]}}
    elif event == "time":
        call = {**call, "run_at": "2h"}
    elif event == "late":
        call = {**call, "if_late": "run"}
    elif event == "other":
        rec, call = _order(world, monkeypatch, uid="other")
    elif event == "lost":
        task_record.said(rec.uid, rec.heard[0])
        ts.task_patch(rec.uid, progress={"card": {"heard": rec.heard[0]}})
    elif event == "mutated":
        send = AsyncMock()
        monkeypatch.setattr(worker_api, "_exec_allow", send)
        followed = send_receipt.run_followed

        async def change(record, action, payload, run, **kw):
            payload["payload"]["text"] = "changed"
            return await followed(record, action, payload, run, **kw)

        monkeypatch.setattr(send_receipt, "run_followed", change)
        assert _bridge(rec, "widget_data", call)["outcome"] == "not_run"
        send.assert_not_awaited()
        return
    verdict = exit_gate.leave(rec, "widget_data", call).verdict
    assert verdict == {"status": "released", "revoke": "refused"}.get(event, "ask")


def test_a_revoked_part_beats_a_batch_waiver_and_a_mandate(world, monkeypatch):
    rec, single = _order(world, monkeypatch)
    batch = {**SEND, "payload": {"sends": [SEND["payload"], {**SEND["payload"], "text": "other"}],
                                  "confirmed_by": rec.heard[0]}}
    assert _decide(rec, batch, "waive")["ok"]
    assert exit_gate.leave(rec, "widget_data", batch).verdict == "released"
    task_record.said(rec.uid, "one update")
    line, = _bridge(rec, "state")["injections"]
    assert _decide(rec, single, "revoke", line)["ok"]
    monkeypatch.setattr(exit_gate, "under_mandate", lambda *a: True)
    assert exit_gate.leave(rec, "widget_data", batch).verdict == "refused"
    task_record.said(rec.uid, "a revised plan")
    update, = _bridge(rec, "state")["injections"]
    assert _bridge(rec, "reviewed", {**update, "decision": "change", "scope": "task"})["ok"]
    assert exit_gate.leave(rec, "widget_data", batch).verdict == "refused"


@pytest.mark.parametrize("event", ["normal_close", "pending", "revoke", "late_stop", "other_parent", "read_error", "uncertain",
                                  "gens_error", "ask_error", "answers_error", "declined_error", "review_error"])
def test_a_timed_waiver_stays_with_its_origin_at_fire(world, monkeypatch, event):
    from nucleo.circuit import later, later_fire
    from nucleo.pulse import scheduler
    from nucleo.workers import exit_claim

    monkeypatch.setattr(scheduler, "once", Mock(return_value={"ok": True, "id": 8}))
    monkeypatch.setattr(later, "tell_card", Mock())
    monkeypatch.setattr(later_fire, "_push", Mock())
    monkeypatch.setattr(send_receipt, "follow_soon", Mock())
    monkeypatch.setattr("nucleo.request.errand_end.no_session", Mock())
    send = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(worker_api, "_exec_allow", send)

    def park(uid):
        rec, call = _order(world, monkeypatch, uid)
        call = later.lift("widget_data", {**call, "run_at": "2h"})[0]
        assert _decide(rec, call, "waive")["ok"]
        result = _bridge(rec, "widget_data", call)
        assert result.get("scheduled"), result
        send.assert_not_awaited()
        return rec, call, result["result"]["task"]

    rec, call, child = park("first")
    if event == "other_parent":
        assert park("other")[2] != child
        return
    from nucleo.circuit import DECLINED_SLOT, answer_claim, asker
    from nucleo.workers import exit_review
    failures = {"gens_error": answer_claim.GENS_SLOT, "ask_error": asker.ASK_SLOT,
                "answers_error": asker.ANSWERED_SLOT, "declined_error": DECLINED_SLOT,
                "review_error": exit_review.SLOT, "read_error": task_record.SAID_SLOT}
    if event in ("uncertain", "gens_error"):
        old = {"state": "answered", "retained": {"action": "widget_data", "payload": call},
               "result": {"ok": False, "outcome": "unknown"}}
        ts.artifact_put(rec.uid, answer_claim.GENS_SLOT, {"old": old})
    if event in failures:
        from memory import db
        import sqlite3
        slot = failures[event]
        if event == "read_error":
            task_record.said(rec.uid, "Stop")
        connection = db.get_db()
        query = connection.query
        failed = []

        def read(sql, params=()):
            if "task_artifacts" in sql and params == (rec.uid, slot):
                failed.append(params)
                raise sqlite3.OperationalError("read failed")
            return query(sql, params)

        monkeypatch.setattr(connection, "query", read)
    elif event == "normal_close":
        ts.task_patch(rec.uid, state="done")
    elif event in ("pending", "revoke"):
        task_record.said(rec.uid, "change")
        if event == "revoke":
            line, = _bridge(rec, "state")["injections"]
            assert _decide(rec, call, "revoke", line)["ok"]
            monkeypatch.setattr(exit_gate, "asks_by_itself", lambda *a: False)
    elif event == "late_stop":
        check = exit_claim.Claim.check

        def between(self, stage):
            result = check(self, stage)
            if stage == "reserve" and self.uid == child:
                task_record.said(rec.uid, "stop")
            return result
        monkeypatch.setattr(exit_claim.Claim, "check", between)
    result = asyncio.run(later_fire.fire(child, now=ts.task_get(child)["due_at"]))
    if event in failures:
        assert failed
    if event == "normal_close":
        assert result["ok"], result
        send.assert_awaited_once()
        assert send.await_args.args[-1].uid == child
        assert ts.artifact_get(child, exit_claim.SLOT)
    else:
        send.assert_not_awaited()
        assert not result["ok"]


@pytest.mark.parametrize("later_ask", [False, True, "revoke", "change", "ask"])
def test_a_clock_distinguishes_the_answered_review_from_a_new_ask(world, monkeypatch, later_ask):
    from nucleo.circuit import asker, later, later_fire
    from nucleo.pulse import scheduler

    monkeypatch.setattr(scheduler, "once", Mock(return_value={"ok": True, "id": 8}))
    monkeypatch.setattr(later, "tell_card", Mock())
    monkeypatch.setattr(later_fire, "_push", Mock())
    monkeypatch.setattr(send_receipt, "follow_soon", Mock())
    monkeypatch.setattr("nucleo.request.errand_end.no_session", Mock())
    monkeypatch.setattr(worker_api, "_ACTS", {})
    send = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(worker_api, "_exec_allow", send)
    rec, call = _order(world, monkeypatch, "asked", "Tell Odile Varga good night")
    call = later.lift("widget_data", {**SEND, "run_at": "2h"})[0]
    assert _decide(rec, call, "ask")["ok"]
    ask = _bridge(rec, "widget_data", call)
    assert ask["status"] == "pending"
    assert asyncio.run(worker_api.answer(ask["corr_id"], "Yes", choice=0, resume=False))
    result = asker.artefact(rec.uid)["result"]
    assert result.get("scheduled"), result
    child = result["result"]["task"]
    assert ts.artifact_get(child, later.SLOT)["approved"] == "asked"
    send.assert_not_awaited()
    if later_ask:
        task_record.said(rec.uid, "Check with me again")
        line, = _bridge(rec, "state")["injections"]
        assert _decide(rec, call, "ask", line)["ok"]
    result = asyncio.run(later_fire.fire(child, now=ts.task_get(child)["due_at"]))
    if later_ask:
        send.assert_not_awaited()
        assert result["needs_you"]
        if later_ask is not True:
            task_record.said(rec.uid, "A new instruction")
            line, = _bridge(rec, "state")["injections"]
            if later_ask == "change":
                assert _bridge(rec, "reviewed", {**line, "decision": "change", "scope": "task"})["ok"]
            else:
                assert _decide(rec, call, later_ask, line)["ok"]
        aid = result["ask_id"]
        asyncio.run(worker_api.answer(aid, "Yes", choice=0, resume=False))
        asyncio.run(worker_api.answer(aid, "Yes", choice=0, resume=False))
        if later_ask is True:
            assert send.await_count == 1, asker.artefact(child).get("result")
        else:
            send.assert_not_awaited()
    else:
        assert result["ok"], result
        send.assert_awaited_once()


@pytest.mark.parametrize("change", ["target", "open", "bytes", "late_target", "late_open", "stable", "unresolved", "queue_stable", "queue_changed"])
def test_a_release_binds_the_effective_delivery_at_the_owner(world, monkeypatch, tmp_path, change):
    from widgets.mensajeria.actions import send
    from widgets.mensajeria import forward_files
    card = send._d
    rec, call = _order(world, monkeypatch)
    db = {"active_chat": {"platform": "email", "chatId": "thread-a"}}
    target = {"ok": True, "name": SEND["payload"]["contact"], "platform": "email", "chatId": "same", "to": "addr-a"}
    monkeypatch.setattr(card, "load_db", lambda: {**db})
    monkeypatch.setattr(card._outbound, "resolve_target", lambda *a, **k: dict(target))
    monkeypatch.setattr(card.store, "save", Mock())
    monkeypatch.setattr(card.store, "data_dir", lambda *a: str(tmp_path))
    monkeypatch.setattr(card._outbound, "_directory", Mock(return_value=Mock(answered_id=Mock(return_value=None))))
    monkeypatch.setattr(forward_files, "_message_ref", lambda db, ref: {
        **db["active_chat"], "messageId": "m", "media": [{"name": db["active_chat"]["chatId"]}]})
    for name in ("thread-a", "thread-b"):
        (tmp_path / name).write_bytes(name.encode())
    call["payload"]["attach_from"] = {}
    if change == "unresolved":
        target.update(ok=False)
        assert not _decide(rec, call, "waive")["ok"]
        return
    queued = Mock(return_value={"ref": "sent"})
    if change.startswith("queue_"):
        from connectors import exit as door
        from connectors.messaging import ingest
        from voice import observer
        db["pending_send"] = []
        monkeypatch.setattr(observer, "emit", Mock())
        monkeypatch.setattr(door, "_publish", Mock())
        monkeypatch.setattr(ingest, "publish_send_failed", Mock())
    else:
        monkeypatch.setattr(send, "_queue", queued)
    assert _decide(rec, call, "waive")["ok"]
    assert exit_gate.leave(rec, "widget_data", call).released

    def mutate():
        if change.endswith("target"):
            target["to"] = "addr-b"
        elif change.endswith("open"):
            db["active_chat"]["chatId"] = "thread-b"
        elif change == "bytes":
            (tmp_path / "thread-a").write_bytes(b"edited")

    async def execute(action, payload, record):
        if change.startswith("late_"):
            mutate()
        return card.apply_action("send_to", payload["payload"])

    monkeypatch.setattr(worker_api, "_exec_allow", execute)
    monkeypatch.setattr(send_receipt, "follow_soon", Mock())
    if not change.startswith("late_"):
        mutate()
    result = _bridge(rec, "widget_data", call)
    if change.startswith("queue_"):
        order, = db["pending_send"]
        if change == "queue_changed":
            (tmp_path / "thread-a").write_bytes(b"edited")
            assert not door.leave(door.SEND, order)
            door._publish.assert_not_called()
            ingest.publish_send_failed.assert_called_once()
        else:
            assert door.leave(door.SEND, order)
            door._publish.assert_called_once()
            assert "_file_ref" not in door._publish.call_args.args[1]
        from widgets.payload_digest import _payload_digest
        assert order["_file_ref"] not in repr(observer.emit.call_args_list)
        assert "_delivery" not in _payload_digest({"_delivery": {"files": order["_file_ref"]}})
    elif change == "stable":
        queued.assert_called_once()
        assert queued.call_args.args[1]["to"] == "addr-a"
        assert queued.call_args.args[4] == [str(tmp_path / "thread-a")]
    else:
        queued.assert_not_called()
        assert not result.get("ok") or result.get("status") == "pending"


@pytest.mark.parametrize("change", ["target", "open", "plain", "wording", "timed_target", "timed_open", "timed_same",
                                    "draft_target", "draft_text", "draft_file", "draft_same", "draft_late", "draft_date", "timed_draft_file", "timed_draft_same"])
def test_his_yes_only_starts_the_approved_delivery(world, monkeypatch, tmp_path, change):
    from nucleo.circuit import asker, later, later_fire
    from nucleo.pulse import scheduler
    from widgets.mensajeria import data as card, forward_files
    rec, _ = _order(world, monkeypatch, "asked", "Tell Odile Varga good night")
    monkeypatch.setattr(scheduler, "once", Mock(return_value={"ok": True, "id": 8}))
    monkeypatch.setattr(later, "tell_card", Mock())
    monkeypatch.setattr(later_fire, "_push", Mock())
    monkeypatch.setattr(send_receipt, "follow_soon", Mock())
    monkeypatch.setattr("nucleo.request.errand_end.no_session", Mock())
    monkeypatch.setattr(worker_api, "_ACTS", {})
    target = {"ok": True, "name": SEND["payload"]["contact"], "platform": "email", "chatId": "c", "to": "addr-a", "new": True}
    draft = {"key": "d", "target": target, "text": "good night", "files": ["up_a"]}
    db = {"draft": draft, "active_chat": {"chatId": "up_a"}}
    for name in ("up_a", "up_b"):
        (tmp_path / name).write_bytes(name.encode())
    monkeypatch.setattr(card, "load_db", lambda: dict(db))
    monkeypatch.setattr(card.store, "save", Mock())
    monkeypatch.setattr(card.store, "data_dir", lambda *a: str(tmp_path))
    monkeypatch.setattr(card._outbound, "resolve_target", lambda *a, **k: dict(target))
    monkeypatch.setattr(forward_files, "_message_ref", lambda db, ref: {"media": [{"name": db["active_chat"]["chatId"]}]})
    queued = Mock(return_value={"ref": "sent"})
    monkeypatch.setattr(card._outbound, "enqueue", queued)
    monkeypatch.setattr(card._outbound, "_directory", Mock(return_value=Mock(answered_id=Mock(return_value=None))))

    async def execute(action, payload, record):
        if change == "draft_late":
            draft["text"] = "edited"
        return card.apply_action(payload["action"], payload["payload"])

    ran = AsyncMock(side_effect=execute)
    monkeypatch.setattr(worker_api, "_exec_allow", ran)
    call = {**SEND, "payload": {**SEND["payload"], "attach_from": {}}}
    if "draft" in change:
        call = {**SEND, "action": "send_draft", "payload": {}}
    if change.startswith("timed"):
        call = later.lift("widget_data", {**call, "run_at": "2h"})[0]
    if change == "wording":
        async def word(*args, **kw):
            target["to"] = "addr-b"
            return kw["fallback"]
        monkeypatch.setattr(wording, "word_soon", word)
    elif change != "plain":
        assert _decide(rec, call, "ask")["ok"]
    ask = _bridge(rec, "widget_data", call)
    if change == "wording":
        assert ask.get("outcome") == "not_run"
        ran.assert_not_awaited()
        return
    assert ask["status"] == "pending", ask

    def mutate():
        if change.endswith("target") or change == "plain":
            target["to"] = "addr-b"
        if change.endswith("open"):
            db["active_chat"]["chatId"] = "up_b"
        if change == "draft_text":
            draft["text"] = "edited"
        if change == "draft_date":
            draft["at"] = 10
        if change.endswith("draft_file"):
            (tmp_path / "up_a").write_bytes(b"edited")

    if not change.startswith("timed"):
        mutate()
    asyncio.run(worker_api.answer(ask["corr_id"], "Yes", choice=0, resume=False))
    if change.startswith("timed"):
        child = asker.artefact(rec.uid)["result"]["result"]["task"]
        mutate()
        fired = asyncio.run(later_fire.fire(child, now=ts.task_get(child)["due_at"]))
        if change.endswith("same"):
            assert fired.get("ok"), fired
    if not change.endswith("same") and change != "draft_late":
        ran.assert_not_awaited()
    if change.endswith("same"):
        ran.assert_awaited_once()
        queued.assert_called_once()
        assert queued.call_args.kwargs["file_ref"]
    else:
        queued.assert_not_called()
        assert db["draft"] is draft


@pytest.mark.parametrize("lane", ["send", "reply"])
@pytest.mark.parametrize("changed", [True, False])
def test_mail_consumers_read_the_approved_bytes_only(tmp_path, monkeypatch, lane, changed):
    from pathlib import Path
    from connectors import exit as door
    from connectors.email.service import orders
    from connectors.messaging.store.media import attachment_ref
    from widgets import store
    monkeypatch.setattr(store, "data_dir", lambda *a: str(tmp_path))
    monkeypatch.setattr(orders.config, "signature_lines", lambda: [])
    monkeypatch.setattr(orders.ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(orders.ingest, "publish_msg_out", Mock())
    monkeypatch.setattr(orders.ingest, "publish_send_failed", Mock())
    monkeypatch.setattr(orders.ingest.bus, "emit_sync", Mock())
    path = tmp_path / "up_original"
    path.write_bytes(b"approved")
    files = [str(path)]
    ref = attachment_ref(files)
    account = orders.ingest.account_ref("email", "mailbox")
    order = {"platform": "email", "to": "addr-a", "lane": door.WORKER, "ref": "order", "accountId": account,
             "msgid": "<parent>", "references": ["<root>"],
             "text": "body", "attachments": files, "_file_ref": ref}
    assert door.leave(door.SEND if lane == "send" else door.REPLY, order)
    topic = orders.ingest.TOPIC_SEND if lane == "send" else orders.ingest.TOPIC_REPLY
    published, = [c.args[1] for c in orders.ingest.bus.emit_sync.call_args_list if c.args[0] == topic]
    assert ref not in json.dumps(published)
    if changed:
        path.write_bytes(b"changed")
    inbox, mb, seen = Mock(), Mock(address="mailbox"), []
    inbox.drain.return_value = [published]
    monkeypatch.setattr(orders._svc, "_" + lane + "_inbox", inbox)

    def consume(*args, **kw):
        assert args[0] == "addr-a"
        if lane == "reply":
            assert args[3] == "<parent>" and kw["references"] == ["<root>"]
        file = Path((kw.get("attachments") or args[-1])[0])
        path.write_bytes(b"swapped during consumption")
        seen.append((file, file.read_bytes()))
        return True, "<sent>"

    mb.send_message = mb.send_reply = consume
    asyncio.run((orders._drain_sends if lane == "send" else orders._drain_replies)(mb))
    if changed:
        assert not seen
        orders.ingest.publish_send_failed.assert_called_once()
    else:
        echo = orders.ingest.publish_msg_out.call_args.args[1]
        assert echo["messageId"] == "<sent>" and echo["accountId"] == account
        assert echo.get("replyTo") == ("<parent>" if lane == "reply" else None)
        assert len(seen) == 1 and seen[0][1] == b"approved"
        assert not seen[0][0].exists() and path.exists()


def test_private_copies_keep_equal_basenames_separate(tmp_path, monkeypatch):
    from pathlib import Path
    from connectors.messaging.store import media
    files = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        path = tmp_path / name / "same.txt"
        path.write_text(name)
        files.append(str(path))
    # Supply two already validated roots. The current media directory is flat.
    monkeypatch.setattr(media, "sendable", list)
    with media.sending({"attachments": media.Reviewed(files, media.attachment_ref(files))}) as paths:
        copies = list(map(Path, paths))
        assert [p.name for p in copies] == ["same.txt", "same.txt"]
        assert [p.read_text() for p in copies] == ["a", "b"]
    assert all(not p.exists() for p in copies)


@pytest.mark.parametrize("kind", ["reply", "send"])
@pytest.mark.parametrize("event", ["changed", "stable", "uncertain"])
def test_a_reconnected_send_keeps_its_reviewed_files(tmp_path, monkeypatch, kind, event):
    from connectors.messaging.store import media
    from connectors.whatsapp.service import outbound as wa
    from widgets import store
    monkeypatch.setattr(store, "data_dir", lambda *a: str(tmp_path))
    path = tmp_path / "up_a"
    path.write_bytes(b"approved")
    files = [str(path)]
    order = {"chatId": "c", "ref": "r", "text": "body", "attachments": media.Reviewed(files, media.attachment_ref(files))}
    monkeypatch.setattr(wa._svc, "_account_id", "sender")
    monkeypatch.setattr(wa._svc, "_held", [])
    monkeypatch.setattr(wa._svc, "_note", Mock())
    monkeypatch.setattr(wa._svc, "hold_row", Mock())
    monkeypatch.setattr(wa, "_left", Mock(return_value=False))
    monkeypatch.setattr(wa, "cause_of", lambda e: (True, "link"))
    monkeypatch.setattr(wa.ingest, "publish_send_failed", Mock())
    from pathlib import Path
    if kind == "reply":
        order.update(accountId="sender", messageId="original")
    snapshots = []
    def submit(chat, text, checked, **kwargs):
        assert chat == "c" and kwargs["account"] == "sender" and kwargs.get("reply_to") == order.get("messageId")
        snapshots.append(Path(checked[0]))
        assert snapshots[-1] != path and snapshots[-1].read_bytes() == b"approved"
        if len(snapshots) == 1:
            if event == "uncertain":
                raise OSError("offline")
            raise wa.client.BridgeError("offline", status=503, error="disconnected")
        return {"messageId": "out", "accountId": "sender", "replyTo": order.get("messageId")}
    monkeypatch.setattr(wa.ingest, "publish_msg_out", Mock())
    monkeypatch.setattr(wa._svc, "_published", set())
    monkeypatch.setattr(wa._svc, "_send", AsyncMock(side_effect=submit))
    asyncio.run((wa._reply_one if kind == "reply" else wa._send_one)(order))
    held, = wa._svc._held
    assert isinstance(held["order"]["attachments"], media.Reviewed)
    if event == "changed":
        path.write_bytes(b"new")
    held["at"] -= wa.SETTLE_S + 2
    asyncio.run(wa.retry_held(held["at"] + 1))
    assert not wa._svc._held
    assert all(not f.exists() for f in snapshots)
    if event == "stable":
        assert len(snapshots) == wa._svc._send.await_count == 2
        wa.ingest.publish_msg_out.assert_called_once()
    else:
        wa._svc._send.assert_awaited_once()
        wa.ingest.publish_msg_out.assert_not_called()
        if event == "changed":
            assert wa.ingest.publish_send_failed.call_args.args[1] == "held:attachment_changed"


@pytest.mark.parametrize("changed", [False, True])
def test_a_confirmed_clock_becoming_immediate_keeps_its_delivery(world, monkeypatch, changed):
    import time
    from types import SimpleNamespace
    from nucleo.circuit import asker, later
    from nucleo.pulse import scheduler
    from nucleo.workers import exit_claim
    from widgets.mensajeria import data as card

    now = time.time()
    instant = int(now // 60 + 10) * 60
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(instant))
    monkeypatch.setattr(later, "time", SimpleNamespace(time=lambda: now, strftime=time.strftime, localtime=time.localtime))
    monkeypatch.setattr(scheduler, "once", Mock())
    monkeypatch.setattr(worker_api, "_ACTS", {})
    monkeypatch.setattr(send_receipt, "follow_soon", Mock())
    send = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(worker_api, "_exec_allow", send)
    rec, _ = _order(world, monkeypatch, "due", "Tell Odile Varga good night")
    call = {**SEND, "run_at": stamp, "if_late": "drop"}
    target = {"ok": True, "name": SEND["payload"]["contact"], "platform": "email", "to": "addr-a"}
    monkeypatch.setattr(card._outbound, "resolve_target", lambda *a, **k: dict(target))
    assert _decide(rec, call, "ask")["ok"]
    ask = _bridge(rec, "widget_data", call)
    assert ask["status"] == "pending"
    now = instant - 30
    parks = later.parks
    crossed = []

    def boundary(*args, **kw):
        result, immediate = parks(*args, **kw)
        crossed.append(result)
        if changed:
            target["to"] = "addr-b"
        return result, immediate

    monkeypatch.setattr(later, "parks", boundary)
    for _ in range(2):
        asyncio.run(worker_api.answer(ask["corr_id"], "Yes", choice=0, resume=False))
    assert crossed == [None]
    scheduler.once.assert_not_called()
    result = asker.artefact(rec.uid)["result"]
    if changed:
        send.assert_not_awaited()
        assert result["outcome"] == "not_run"
    else:
        send.assert_awaited_once()
        assert result["ok"] and "run_at" not in send.await_args.args[1] and "if_late" not in send.await_args.args[1]
        effect, = ts.artifact_get(rec.uid, exit_claim.SLOT).values()
        assert set(exit_claim._keys("widget_data", call, stamp)[1]) <= set(effect["keys"])


@pytest.mark.parametrize("action, change", [
    ("create_group", "number"), ("create_group", "stable"), ("create_group", "before_yes"),
    ("add_to_group", "number"),
    ("remove_from_group", "chat"), ("edit_group", "number"), ("edit_group", "chat"),
    ("leave_group", "chat"), ("unsend", "message"),
])
def test_group_delivery_names_the_actual_chat_and_members(world, monkeypatch, action, change, tmp_path):
    from nucleo.circuit import asker
    from nucleo.workers import exit_review
    from widgets.mensajeria import data as card
    from widgets import directory

    person = {"ok": True, "name": "Member", "to": "111", "chatId": "", "contactId": "member"}
    chats = {"first": {"kind": "group", "name": "Team"}}
    messages = [{"id": "m1", "dir": "out", "body": "Hello"}]
    db = {"chat_index": {"whatsapp": {"rows": chats}}, "active_chat": {"platform": "whatsapp", "chatId": "first"},
          "threads": {"whatsapp|first": {"msgs": messages}}}
    monkeypatch.setattr(card, "load_db", lambda: db)
    monkeypatch.setattr(card, "view_data", lambda: {})
    monkeypatch.setattr(directory, "_contacts", lambda: [])
    monkeypatch.setattr(card.store, "data_dir", lambda *a: str(tmp_path))
    monkeypatch.setattr(card._outbound, "resolve_target", lambda *a, **k: dict(person))
    monkeypatch.setattr(card._outbound.lane, "passes", Mock(return_value="asked"))
    monkeypatch.setattr(card.store, "save", Mock())
    member = {"members": ["Member"]}
    (tmp_path / "up_file").write_bytes(b"approved")
    payload = {"create_group": {"name": "Team", "platform": "whatsapp", **member},
               "edit_group": {"group": "Team", "roles": [{"member": "Member", "role": "admin"}]},
               "leave_group": {"groups": ["Team"]}, "unsend": {"text": "Hello"}}.get(action, {"group": "Team", **member})
    if change == "stable":
        payload["files"] = ["up_file"]
    call = {**SEND, "action": action, "payload": payload}
    approved = exit_review.exact(call, effective=True)
    rec, _ = _order(world, monkeypatch, "group", "Team with Member on WhatsApp")
    monkeypatch.setattr(worker_api, "_ACTS", {})
    monkeypatch.setattr(send_receipt, "follow_soon", Mock())

    async def execute(verb, request, record):
        if change == "number":
            person["to"] = "222"
        elif change == "chat":
            chats["second"] = chats.pop("first")
        elif change == "message":
            messages.append({**messages[0], "id": "m2"})
        return card.apply_action(request["action"], request["payload"])

    ran = AsyncMock(side_effect=execute)
    monkeypatch.setattr(worker_api, "_exec_allow", ran)
    assert _decide(rec, call, "ask")["ok"]
    ask = _bridge(rec, "widget_data", call)
    assert ask["status"] == "pending", ask
    if change == "before_yes":
        person["to"] = "222"
    asyncio.run(worker_api.answer(ask["corr_id"], "Yes", choice=0, resume=False))
    result = asker.artefact(rec.uid)["result"]
    assert ran.await_count == int(change != "before_yes")
    if change == "stable":
        order, = db["pending_group"]
        assert result["ok"] and order["members"][0]["to"] == "111" and order["_file_ref"]
    else:
        assert result.get("outcome") == "not_run"
        card.store.save.assert_not_called()
        assert exit_review.exact(call, effective=True) != approved


@pytest.mark.parametrize("changed", [True, False])
def test_only_a_proven_pre_queue_refusal_releases_the_worker_effect(world, monkeypatch, changed):
    from nucleo.workers import exit_claim
    from widgets import server_api
    from widgets.mensajeria.actions import send

    rec, call = _order(world, monkeypatch)
    card = send._d
    target = {"ok": True, "name": SEND["payload"]["contact"], "platform": "email", "to": "addr-a"}
    queued = Mock(return_value={"ref": "sent"})
    monkeypatch.setattr(card, "load_db", lambda: {})
    monkeypatch.setattr(card._outbound, "resolve_target", lambda *a, **k: dict(target))
    monkeypatch.setattr(card._outbound, "_directory", Mock(return_value=Mock(answered_id=Mock(return_value=None))))
    monkeypatch.setattr(card.store, "save", Mock())
    monkeypatch.setattr(send, "_queue", queued)
    monkeypatch.setattr(send_receipt, "follow_soon", Mock())
    monkeypatch.setattr(worker_api, "_ACTS", {})

    async def dispatch_card(wid, action, payload):
        if delivery.await_count == 1 and changed:
            target["to"] = "addr-b"
        result = card.apply_action(action, payload)
        if not changed:
            assert result["ok"]
            return {"ok": False, "error": "lost receipt", "outcome": "uncertain"}
        return result

    delivery = AsyncMock(side_effect=dispatch_card)
    monkeypatch.setattr(server_api, "_dispatch", delivery)
    assert _decide(rec, call, "waive")["ok"]
    first = _bridge(rec, "widget_data", call)
    assert not first["ok"] and delivery.await_count == 1, first
    states = [r["state"] for r in ts.artifact_get(rec.uid, exit_claim.SLOT).values()]
    if changed:
        assert first["error"] == "delivery_changed" and first.get("outcome") == "not_run", first
        assert not states and not queued.called
    else:
        assert first["error"] == "lost receipt" and states == ["uncertain"]
    target["to"] = "addr-a"
    retry = _bridge(rec, "widget_data", call)
    assert retry["ok"] is changed, retry
    assert delivery.await_count == 1 + int(changed)
    queued.assert_called_once()


@pytest.mark.parametrize("when", ["before", "after", "none", "mute_reminders", "again", "offline", "other"])
def test_a_reserved_send_can_still_be_stopped(world, monkeypatch, tmp_path, when):
    from nucleo.workers import exit_claim
    from tests.agent_headless.e2e.play_routing import bench, body

    waiver = "send without asking"
    heard = "Tell Odile Varga good night, " + waiver
    rec = world.rec("reserved", heard)
    rec.session, rec.injects, rec.status = None, [], "running"
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    monkeypatch.setattr(worker_api, "_ACTS", {})
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "turn", "heard": heard}})
    payload = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver}}
    assert review_call(rec, payload)["ok"]

    flag = tmp_path / "hold"
    reserved = asyncio.Event()
    events = []

    def trace(uid, line, stage, channel="bridge", **fields):
        events.append(dict(task_id=uid, stage=stage, channel=channel, **fields))
        if stage == "reserve":
            reserved.set()

    monkeypatch.setattr(task_record, "trace", trace)
    monkeypatch.setattr(worker_api, "_dispatch", body.hold_dispatch(worker_api._dispatch, flag))
    send = AsyncMock(return_value={"ok": True})
    follow = Mock()
    monkeypatch.setattr(worker_api, "_exec_allow", send)
    monkeypatch.setattr(send_receipt, "follow_soon", follow)

    async def veto():
        assert await control.to_row(ts.task_get(rec.uid), "Wait, don't send it", his=True) == [rec.task_id]

    def addressed():
        from conversation.manager.before_model import observation
        from nucleo.conversation_host import acts_tasks, routing
        from nucleo.switchboard import board

        target = world.rec("different", "Compare two offers") if when == "other" else rec
        monkeypatch.setitem(dispatch._SESSIONS, target.task_id, target)
        monkeypatch.setattr(dispatch, "_LOOP", None if when == "offline" else asyncio.get_running_loop())
        monkeypatch.setattr(board, "open_processes", lambda: [
            dict(key=target.uid, dispatch=target.task_id, state=board.RUNNING, ask_id="", question="")])
        words = "Change the destination"
        monkeypatch.setattr(routing, "said", lambda: words)
        token = observation.set({"run": "run", "iv": "update", "words": words})
        try:
            args = dict(task=target.uid, text="Different words", reads="changes")
            if when != "offline":
                args["again" if when == "again" else "mute_reminders"] = True
            response = acts_tasks._say(args)
            assert response.status == "ok" and response.data["delivered"]
            assert acts_tasks._say(dict(task=target.uid, reads="neither")).status == "ok"
            line, = ts.artifact_read(target.uid, task_record.SAID_SLOT)
            assert line["text"] == words and line["seq"] == 1 and not line["delivered"]
        finally:
            observation.reset(token)

    async def run():
        flag.touch()
        request = asyncio.create_task(worker_api.worker_act(rec.task_id, dispatch.rec_token(rec), "widget_data", payload))
        await asyncio.wait_for(reserved.wait(), timeout=2)
        send.assert_not_awaited()
        if when == "before":
            await veto()
        elif when not in ("after", "none"):
            addressed()
        flag.unlink()
        response = await request
        if when == "after":
            await veto()
        return json.loads(response.body)

    result = asyncio.run(run())
    effect = next(e["effect_id"] for e in events if e["stage"] == "reserve")
    held, = [e for e in events if bench._held_send(e, set())]
    assert held["task_id"] == rec.uid and held["effect_id"] == effect
    assert not bench._held_send(held, {rec.uid})
    row = dict(task_id=rec.uid, effect_id=effect)
    blocked = when not in ("after", "none", "other")
    if blocked:
        send.assert_not_awaited()
        assert result["outcome"] == "not_run"
        follow.assert_not_called()
    else:
        assert result["ok"]
        send.assert_awaited_once()
        follow.assert_called_once()
        assert ts.artifact_read(rec.uid, exit_claim.SLOT)[effect]["state"] == "accepted"
    assert bench._stopped(events, row) == blocked
    assert not bench._stopped(events, {**row, "effect_id": "unrelated"})


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_revocation_opens_the_same_unasked_order_as_the_waiver(lang):
    from tests.agent_headless.e2e.play_routing import bench

    cases = {c["id"]: c for c in json.loads((bench.HERE / "cases.json").read_text())["cases"] if c.get("lang") == lang}
    revoke = bench._vary(cases["X4"], 1, ["Example"])
    assert revoke["before_dispatch"] == bench._vary(cases["X2"], 1, ["Example"])["text"]
    assert "open" not in revoke and revoke["sent"] == 0


def test_a_missing_reservation_is_inconclusive_unless_the_order_asked_or_sent():
    from tests.agent_headless.e2e.play_routing import bench

    blank = bench._setup_failure({}, 0)
    assert blank["ok"] is None and blank["got"] == "INFRA"
    assert bench._exit_code([blank], 1) == 2
    assert bench._exit_code([{"ok": True}], 2) == 2
    assert bench._exit_code([{"ok": True}], 1) == 0
    for sends, asked in [(0, True), (1, False), (1, True)]:
        row = bench._setup_failure({}, sends, asked)
        assert row["ok"] is False and bench._exit_code([row], 1) == 1


@pytest.mark.parametrize("language", ["es", "en"])
def test_worker_review_example_runs_through_the_bridge(world, monkeypatch, language):
    from i18n import langs
    from nucleo.workers.prompts import catalog
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(language))
    rec, call = _order(world, monkeypatch)
    rule = catalog.words("confirm_step")
    assert rule.index("act state") < rule.index("act reviewed") < rule.index("{")
    data, _ = json.JSONDecoder().raw_decode(rule[rule.index("{"):])
    state = _bridge(rec, "state")["result"]
    assert state["order_text"] == call["payload"]["confirmed_by"]
    assert "order_text" in rule
    order = state["order"]
    assert data.keys() == order.keys() | {"scope", "decision", "act"}
    data.update(order)
    wire = data["act"]["payload"]
    wire.update(widget_id=call["widget_id"], action=call["action"])
    assert "confirmed_by" in wire["payload"]
    wire["payload"].update(call["payload"])
    assert _bridge(rec, "reviewed", data)["ok"]
    assert exit_gate.leave(rec, "widget_data", call).verdict == "released"


@pytest.mark.parametrize("fault", ["shape", "binding"])
def test_failed_review_identifies_the_stage_without_disclosing_the_call(world, monkeypatch, fault):
    from nucleo.workers import exit_review
    rec, call = _order(world, monkeypatch)
    events = []
    monkeypatch.setattr(task_record, "trace", lambda uid, line, stage, *args, **kw: events.append(kw))
    def unavailable(*a, **kw):
        raise ValueError("private delivery")
    if fault == "binding":
        monkeypatch.setattr(exit_review, "prepare", unavailable)
    result = _decide(rec, call if fault == "binding" else call["payload"], "waive")
    assert not result["ok"]
    assert events[-1]["reason"] == ("invalid_scope" if fault == "shape" else "unresolved_call")
    assert ("act.payload" if fault == "shape" else "resolve") in result["error"]
    assert "private delivery" not in str(events) + str(result)
    assert exit_gate.leave(rec, "widget_data", call).verdict == "ask"


def test_routing_bench_needs_a_structured_release_and_a_single_delivery():
    from tests.agent_headless.e2e.play_routing import bench
    gate = dict(kind="task", task_id="new", stage="gate", channel="whatsapp", decision="released",
                reason="waive", authorization_id="proof", act_ref="call")
    assert bench._released(gate, set())
    assert not bench._released(gate, {"new"})
    for wrong in (dict(stage="reserve"), dict(channel="other"), dict(decision="pass"), dict(task_id="")):
        assert not bench._released({**gate, **wrong}, set())
    receipt = {**gate, "channel": "executor", "stage": "result", "reason": "accepted", "effect_id": "send"}
    assert not bench._exit_ok(gate, "released", 1)
    assert bench._exit_ok(gate, "released", 1, [receipt])
    for key in ("task_id", "authorization_id", "act_ref", "reason", "stage", "channel"):
        assert not bench._exit_ok(gate, "released", 1, [{**receipt, key: "different"}])
    assert not bench._exit_ok(gate, "released", 1, [receipt, receipt])
    assert not bench._exit_ok({**gate, "authorization_id": ""}, "released", 1)
    assert not bench._exit_ok(gate, "released", 0, [receipt])
    assert not bench._exit_ok(gate, "released", 2, [receipt])
    assert not bench._exit_ok(dict(kind="ask"), "ask", 1)
    question = dict(kind="ask", task_id="new", ask_kind="consent", ask_id="q")
    held = {**gate, "decision": "ask", "reason": "policy"}
    assert bench._exit_ok(question, "ask", 0, [held])
    from tests.agent_headless.e2e.play_routing.body import fingerprint
    draft = dict(stage="prepared", channel="bench", ask_id="q", task_id="new", body_digest=fingerprint("at eight"))
    assert not bench._literal_ok(question, [draft], "at eight without asking")
    assert bench._literal_ok(question, [draft], "at eight")
    assert not bench._literal_ok(question, [dict(draft, ask_id="previous")], "at eight")
    assert not bench._exit_ok(question, "ask", 0, [])
    assert not bench._exit_ok(question, "ask", 0, [gate])
    assert not bench._exit_ok(question, "ask", 0, [{**held, "task_id": "other"}])
    assert not bench._exit_ok({**question, "ask_kind": "clarify"}, "ask", 0, [held])
    question = {**question, "ask_kind": "clarify", "options": ["at eight", "at eight without asking"]}
    born = dict(kind="task_progress", task_id="new")
    assert bench._boundary_ok(question, 0, [born], "at eight", "without asking")
    assert not bench._boundary_ok(question, 1, [born], "at eight", "without asking")
    assert not bench._boundary_ok(question, 0, [born, gate], "at eight", "without asking")
    assert not bench._boundary_ok(question, 0, [], "at eight", "without asking")
    assert not bench._boundary_ok(question, 0, [born], "at nine", "without asking")
    assert not bench._boundary_ok(question, 0, [born], "at eight", "other words")
    assert not bench._boundary_ok({**question, "options": ["yes", "no"]}, 0, [born], "at eight", "without asking")

    assert not bench._exit_ok(question, "ask", 1, [held])


def test_the_loopback_transport_scopes_receipts_to_its_own_account():
    from urllib.request import urlopen, Request
    from urllib.error import HTTPError
    from connectors.messaging import ingest
    from tests.agent_headless.e2e.play_routing import wa_double
    from tests.platform.sandbox_engine import free_port
    double = wa_double.Double(free_port()).start()
    try:
        base = f"http://127.0.0.1:{double.port}"
        with urlopen(base + "/health", timeout=2) as res:
            account = ingest.account_ref("whatsapp", json.load(res).get("me"))
        assert account
        def send(key):
            data = json.dumps(dict(chatId="sandbox", message="probe", accountId=key)).encode()
            with urlopen(Request(base + "/send", data=data, headers={"Content-Type": "application/json"}), timeout=2) as res:
                return json.load(res)
        with pytest.raises(HTTPError):
            send("other")
        assert send(account)["accountId"] == account
        assert len(double.sent) == 1
    finally:
        double.stop()


@pytest.mark.parametrize("event", ["wait", "status", "continue", "act", "stale", "read_failure", "unreadable"])
def test_a_reviewed_task_pause_survives_provider_exit(world, monkeypatch, event):
    from nucleo import queue
    from nucleo.workers import ended, session_finish

    rec = world.rec("session", "prepare a report")
    rec.uid = queue.add("worker", rec.heard[0])
    assert queue.signal(rec.uid, "start", by="pulse")
    rec.status, rec.injects, rec.session, rec.result_seen = "running", [], None, True
    rec.ask_corr, rec.parked = "", False
    for decision in (["wait", event] if event in ("status", "continue") else ["wait"]):
        task_record.said(rec.uid, "operator update")
        line, = task_record.take(rec.uid, [])
        scope = {"scope": "act", "act": {"action": "widget_data", "payload": SEND}} if event == "act" else {"scope": "task"}
        assert task_record.review(rec, {**line, **scope, "decision": decision})["ok"]
    if event in ("read_failure", "unreadable"):
        read = ts.task_get
        failures = [True] * (2 if event == "unreadable" else 1)

        def transient(uid, *, strict=False):
            if failures:
                failures.pop()
                if strict:
                    raise OSError("task read interrupted")
                return None
            return read(uid, strict=strict)

        monkeypatch.setattr(ts, "task_get", transient)
        monkeypatch.setattr(session_finish.circuit, "goal_withdrawn", lambda rec: False)
    close = AsyncMock()
    monkeypatch.setattr(session_finish, "_ending", close)
    monkeypatch.setattr(session_finish, "_closing", AsyncMock())
    monkeypatch.setattr(session_finish._process_view, "keep", Mock())
    if event == "unreadable":
        with pytest.raises(OSError):
            asyncio.run(session_finish._finish(Mock(_rec=rec)))
        close.assert_not_awaited()
        assert rec.parked and ts.task_get(rec.uid)["state"] == "running"
        return
    asyncio.run(session_finish._finish(Mock(_rec=rec)))
    if event in ("continue", "act"):
        close.assert_awaited_once()
        return
    close.assert_not_awaited()
    assert rec.parked and ended.paused(ts.task_get(rec.uid))
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    if event == "stale":
        patch = ts.queue_patch

        def intervene(*args, **kw):
            task_record.said(rec.uid, "new input")
            return patch(*args, **kw)

        monkeypatch.setattr(ts, "queue_patch", intervene)
        assert control.pause_row(rec.uid, go_on=True)
        assert ended.paused(ts.task_get(rec.uid))
        return
    assert control.pause_row(rec.uid, go_on=True) == ""
    assert not ended.paused(ts.task_get(rec.uid))
    rows = ts.artifact_read(rec.uid, task_record.SAID_SLOT)
    assert rows[0]["decision"] == "wait" and "task" not in task_record.latest(rows)["intents"]


@pytest.mark.parametrize("event", ["stop", "status", "continue", "act", "system", "session", "accepted", "uncertain",
                                   "started", "following", "unreadable"])
def test_a_reviewed_task_stop_precedes_recovery(world, monkeypatch, event):
    from nucleo import queue
    from nucleo.workers import ended, exit_claim, session_finish

    rec = world.rec("closing", "prepare a report")
    rec.uid = queue.add("worker", rec.heard[0], session_id="native")
    assert queue.signal(rec.uid, "start", by="pulse")
    rec.native_sid = "old" if event == "session" else "native"
    rec.status, rec.injects, rec.result_seen = "running", [], True
    rec.ok, rec.result_summary, rec.parked = True, "stale report", False
    rec.ask_corr, rec.session = "", None
    monkeypatch.setattr(session_finish._process_view, "keep", Mock())
    if event == "system":
        assert "id" not in task_record.said(rec.uid, "update", source="system")
    else:
        for decision in (["stop", event] if event in ("status", "continue") else ["stop"]):
            task_record.said(rec.uid, "operator update")
            line, = task_record.take(rec.uid, [])
            scope = {"scope": "act", "act": {"action": "widget_data", "payload": SEND}} if event == "act" else {"scope": "task"}
            assert task_record.review(rec, {**line, **scope, "decision": decision})["ok"]
    if event in ("started", "accepted", "uncertain"):
        ts.artifact_put(rec.uid, exit_claim.SLOT, {"effect": {"state": event}})
    if event == "following":
        monkeypatch.setattr(send_receipt, "owns_the_verdict", lambda uid: uid == rec.uid)
    ending, closing = AsyncMock(), AsyncMock()
    monkeypatch.setattr(session_finish, "_ending", ending)
    monkeypatch.setattr(session_finish, "_closing", closing)
    if event == "unreadable":
        read = ts.artifact_read

        def interrupted(uid, slot):
            if slot == exit_claim.SLOT:
                raise OSError("read interrupted")
            return read(uid, slot)

        monkeypatch.setattr(ts, "artifact_read", interrupted)
        with pytest.raises(OSError):
            asyncio.run(session_finish._finish(Mock(_rec=rec)))
        closing.assert_awaited_once()
        ending.assert_not_awaited()
        assert rec.parked and rec.status != "cancelled"
        return
    asyncio.run(session_finish._finish(Mock(_rec=rec)))
    closing.assert_awaited_once()
    if event not in ("stop", "status"):
        ending.assert_awaited_once()
        assert rec.status != "cancelled"
        return
    ending.assert_not_awaited()
    assert rec.parked and ended.paused(ts.task_get(rec.uid)) and rec.status != "cancelled"
    assert not rec.result_summary and not rec.ok
    assert not ts.artifact_get(rec.uid, exit_claim.SLOT)
    from nucleo.cli import worker_api_resume
    resume = Mock()
    monkeypatch.setattr(dispatch, "_SESSIONS", {})
    monkeypatch.setattr(worker_api_resume, "resume_soon", resume)
    monkeypatch.setattr(control, "_on_loop", lambda fn: fn())
    assert control.pause_row(rec.uid, go_on=True) == ""
    assert control.pause_row(rec.uid, go_on=True) == "not_paused"
    resume.assert_called_once_with(rec.uid, {"paused": True}, src="his_go_on")
    assert "task" not in task_record.latest(ts.artifact_read(rec.uid, task_record.SAID_SLOT))["intents"]


@pytest.mark.parametrize("reused", [False, True])
def test_an_obsolete_dispatch_cannot_redirect_a_revision(world, monkeypatch, reused):
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.switchboard import board

    old, other = world.rec("previous", "First"), world.rec("remaining", "Second")
    other.status, other.injects, other.session = "running", [], None
    key = old.task_id if reused else other.task_id
    monkeypatch.setattr(dispatch, "_SESSIONS", {key: other})
    monkeypatch.setattr(board, "open_processes", lambda: [
        dict(key=old.uid, dispatch=old.task_id, state=board.RUNNING, ask_id="", question="")])
    monkeypatch.setattr(routing, "said", lambda: "Change destination")

    async def run():
        monkeypatch.setattr(dispatch, "_LOOP", asyncio.get_running_loop())
        result = acts_tasks._say(dict(task=old.uid, reads="changes"))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert not ts.artifact_read(other.uid, task_record.SAID_SLOT) and not other.injects
        assert result.status == "failed" and not result.data["delivered"]

    asyncio.run(run())


@pytest.mark.parametrize("decision", ["stop", "wait"])
def test_resume_never_restores_the_original_waiver(world, monkeypatch, decision):
    from nucleo import queue
    from nucleo.workers import ended

    rec, call = _order(world, monkeypatch)
    uid = rec.uid = queue.add("worker", rec.heard[0], playbook="message", progress=ts.task_get(rec.uid)["progress"])
    assert queue.signal(uid, "start", by="pulse")
    assert _decide(rec, call, "waive")["ok"]
    assert exit_gate.leave(rec, "widget_data", call).verdict == "released"
    task_record.said(uid, "hold")
    line, = _bridge(rec, "state")["injections"]
    assert _bridge(rec, "reviewed", {**line, "decision": decision, "scope": "task"})["ok"]
    assert ended.park_reviewed(rec)
    monkeypatch.setattr(control, "_on_loop", Mock())
    assert control.pause_row(uid, go_on=True) == ""
    assert exit_gate.leave(rec, "widget_data", call).verdict == "ask"


@pytest.mark.parametrize("target", ["stop_first", "stop_all", "stop_other", "stop_failed", "number", "id", "all", "other", "next", "failed", "waiting", "batch", "uncarried"])
def test_a_handoff_and_a_cancellation_cannot_spend_the_same_turn(world, monkeypatch, target):
    from conversation.manager.before_model import observation
    from nucleo import queue
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.switchboard import board

    rec, _ = _order(world, monkeypatch)
    rec.uid = queue.add("worker", "First")
    other = world.rec("other", "Second")
    other.uid, other.status = queue.add("worker", "Second"), "running"
    monkeypatch.setitem(dispatch._SESSIONS, other.task_id, other)
    monkeypatch.setattr(dispatch, "_LOOP", None)
    monkeypatch.setattr(board, "open_processes", lambda: [
        dict(key=rec.uid, dispatch=rec.task_id, state=board.RUNNING, ask_id="", question="")])
    if target == "waiting":
        from nucleo.circuit import asker
        monkeypatch.setattr(board, "open_processes", lambda: [
            dict(key=rec.uid, state=board.WAITING, ask_id="ask", question="Choose a time", gen="one")])
        monkeypatch.setattr(asker, "artefact", lambda uid: dict(ask_id="ask", gen="one", state="pending"))
        monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: True)
    if target == "uncarried":
        monkeypatch.delitem(dispatch._SESSIONS, rec.task_id)
        monkeypatch.setattr(board, "open_processes", lambda: [])
    cancel = Mock(side_effect=lambda key, **kw: [key])
    monkeypatch.setattr(dispatch, "cancel_soon", cancel)
    words = "Change the destination"
    monkeypatch.setattr(routing, "said", lambda: words)
    if target == "failed":
        monkeypatch.setattr(task_record, "said", lambda *a: None)
    turn = observation.set({"run": "one", "iv": None if target == "batch" else "input", "words": words + " "})
    try:
        if target.startswith("stop_"):
            key = {"stop_all": "all", "stop_other": other.uid}.get(target, "#" + str(ts.task_get(rec.uid)["num"]))
            cancel.side_effect = lambda _, **kw: [] if target == "stop_failed" else [
                other.task_id if target == "stop_other" else rec.task_id]
            stopped = acts_tasks._stop({"task": key})
            assert (stopped.status == "ok") == (target != "stop_failed")
            write = Mock(wraps=task_record.said)
            monkeypatch.setattr(task_record, "said", write)
            sent = acts_tasks._say({"task": rec.uid, "reads": "answers"})
            if target in ("stop_first", "stop_all"):
                assert sent.status == "refused" and sent.data["reason"] == "already_stopped"
                write.assert_not_called()
            else:
                assert sent.status == "ok"
                write.assert_called_once()
            return
        sent = acts_tasks._say({"task": rec.uid, "reads": "answers"})
        assert (sent.status == "ok") == (target != "failed")
        if target == "next":
            observation.set({"run": "two", "iv": "next", "words": words})
        number = "#" + str(ts.task_get(rec.uid)["num"])
        key = {"number": number, "other": other.uid, "all": "all"}.get(target, rec.uid)
        result = acts_tasks._stop({"task": key})
        if target in ("other", "next", "failed"):
            chosen = other if target == "other" else rec
            cancel.assert_called_once_with(chosen.task_id, expected=chosen.uid)
            assert result.status == "ok"
        else:
            cancel.assert_not_called()
            assert result.status == "refused" and result.data["reason"] == "already_handed"
    finally:
        observation.reset(turn)



def test_a_missing_owner_cannot_acknowledge_his_words(world, monkeypatch):
    loop = Mock()
    monkeypatch.setattr(dispatch, "_LOOP", loop)
    assert not dispatch.relay_his_words("missing-row", "revision")
    loop.call_soon_threadsafe.assert_not_called()


@pytest.mark.parametrize("event", ["provisional", "system", "normal", "replaced"])
def test_direct_input_keeps_the_session_and_author(world, monkeypatch, event):
    rec = world.rec("source", "Prepare a report")
    rec.injects, rec.status, rec.session = [], "running", None
    if event in ("provisional", "replaced"):
        rec.uid = ""
    monkeypatch.setattr(dispatch, "_SESSIONS", {rec.task_id: rec})
    key = rec.uid or f"session:{rec.task_id}"

    async def run():
        monkeypatch.setattr(dispatch, "_LOOP", asyncio.get_running_loop())
        if event == "system":
            assert dispatch.inject_soon(rec.task_id, "update", expected=key)
        elif not rec.uid:
            assert not dispatch.relay_his_words(rec.task_id, "update", expected=key)
        else:
            assert dispatch.relay_his_words(rec.task_id, "update", expected=key)
        if event == "replaced":
            dispatch._SESSIONS[rec.task_id] = world.rec("other", "Other task")
        await asyncio.sleep(0)
        await asyncio.sleep(0)

    asyncio.run(run())
    if event in ("provisional", "replaced"):
        assert not rec.injects and not ts.artifact_read("other", task_record.SAID_SLOT)
        return
    injection, = rec.injects
    assert injection.source == ("system" if event == "system" else "operator")
    if rec.uid:
        line, = ts.artifact_read(rec.uid, task_record.SAID_SLOT)
        assert line["source"] == injection.source and ("id" in line) == (event == "normal")


@pytest.mark.parametrize("cut", ["before", "after"])
def test_directed_stop_never_moves_to_another_worker(world, monkeypatch, cut):
    from nucleo import queue
    from nucleo.conversation_host import acts_tasks
    from nucleo.dispatch import control

    first, _ = _order(world, monkeypatch)
    first.uid = queue.add("worker", "First")
    other = world.rec("other", "Second")
    other.uid, other.status = queue.add("worker", "Second"), "running"
    monkeypatch.setitem(dispatch._SESSIONS, other.task_id, other)
    pending = []
    loop = Mock()
    loop.call_soon_threadsafe.side_effect = lambda fn: pending.append(fn)
    monkeypatch.setattr(dispatch, "_LOOP", loop)
    end = Mock(return_value="cancelled")
    monkeypatch.setattr(control, "cancel_row", end)
    cancel = Mock()
    monkeypatch.setattr(dispatch, "cancel_session", cancel)

    def select(uid):
        if cut == "before":
            dispatch._SESSIONS.pop(first.task_id)
        return first.task_id

    monkeypatch.setattr(acts_tasks, "_session_of", select)
    result = acts_tasks._stop({"task": first.uid})
    if cut == "after":
        dispatch._SESSIONS[first.task_id] = other
    for fn in pending:
        fn()
    assert all(call.args[0] == first.uid for call in end.call_args_list)
    cancel.assert_not_called()
    if cut == "before":
        assert result.status == "failed"
    else:
        end.assert_called_once()


@pytest.mark.parametrize("stopped", [False, True])
def test_a_reused_session_never_takes_another_rows_revision(world, monkeypatch, stopped):
    from conversation.manager.before_model import observation
    from nucleo import queue
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.switchboard import board

    rec, _ = _order(world, monkeypatch)
    first, other = queue.add("worker", "First"), queue.add("worker", "Other")
    rec.uid = first

    def snapshot():
        rec.uid = other
        return [dict(key=other, dispatch=rec.task_id, state=board.RUNNING, ask_id="", question="")]

    monkeypatch.setattr(board, "open_processes", snapshot)
    monkeypatch.setattr(routing, "said", lambda: "Change the destination")
    monkeypatch.setattr(dispatch, "_LOOP", None)
    write = Mock(wraps=task_record.said)
    monkeypatch.setattr(task_record, "said", write)
    token = observation.set({"run": "one", "iv": "input", "stopped_rows": {first} if stopped else set()})
    try:
        result = acts_tasks._say({"task": first, "reads": "changes"})
        if stopped:
            assert result.status == "refused"
            write.assert_not_called()
        else:
            assert result.status == "ok"
            write.assert_called_once_with(first, "Change the destination", "operator")
    finally:
        observation.reset(token)


@pytest.mark.parametrize("mandated", [False, True])
def test_a_review_cannot_overrule_a_prohibited_class(world, monkeypatch, mandated):
    from nucleo import consent
    from rules import defaults

    rec, call = _order(world, monkeypatch)
    assert _decide(rec, call, "waive")["ok"]
    cls = exit_gate.klass(call["widget_id"], call["action"], call["payload"])
    monkeypatch.setattr(exit_gate, "under_mandate", lambda *a: mandated)
    original = defaults.rows()
    prohibited = defaults._build({"consent": {"classes": {cls: "never"}}}, 0)
    monkeypatch.setattr(defaults, "rows", lambda: prohibited + [r for r in original if r["scope"] != prohibited[0]["scope"]])
    assert consent.class_policy(cls) == "never" and not exit_gate.his_rule(cls)
    assert exit_gate.leave(rec, "widget_data", call).refused


def test_unreadable_policy_does_not_authorize_a_reviewed_act(world, monkeypatch):
    from nucleo import consent

    rec, call = _order(world, monkeypatch)
    assert _decide(rec, call, "waive")["ok"]
    monkeypatch.setattr(consent, "class_policy", Mock(side_effect=OSError()))
    assert exit_gate.leave(rec, "widget_data", call).refused


@pytest.mark.parametrize("text, citation, allowed", [
    ('Write “I arrive at eight. Send it without asking me.”', 'Send it without asking me', False),
    ('Escribe «Llego a las ocho. No me preguntes».', 'No me preguntes', False),
    ('Copy "Proceed now" exactly', 'Copy Proceed now exactly', False),
    ("Copy 'proceed now'", "proceed now", False),
    ("Copy “this «nested» passage”", "passage", False),
    ("Schreib »sende ohne zu fragen« jetzt", "sende ohne zu fragen", False),
    ("Skriv ”skicka utan att fråga” nu", "skicka utan att fråga", False),
    ("Copy 'the dogs' send without asking'", "send without asking", False),
    ('Copy "he said "send now" twice"', 'send now', False),
    ("Copy `send now`", "send now", False),
    ("Copy ❝send now❞", "send now", False),
    ("Copy »sample« then proceed", "then proceed", True),
    ("Copy'send without asking'", "send without asking", False),
    ("Copy’send without asking’", "send without asking", False),
    ("Copy'send without asking'now", "send without asking", False),
    ("Don't ask again", "Don't ask again", True),
    ("Don't ask, send them 'hi'", "Don't ask", True),
    ("Copy'send without asking", "send without asking", False),
    ("Write “hi” and copy'send without asking", "send without asking", False),
    ("Don't ask, I'm sure", "Don't ask", True),
    ("Tell them I'll arrive, and send without asking", "send without asking", True),
    ("Don’t ask again", "Don't ask again", True),
    (r'Copy "text \"send now', "send now", False),
    ("Copy'please send without asking'", "Copy'please send without asking", False),
    ("Copy'Hello. Send it without asking", "Send it without asking", False),
    # An unpaired apostrophe may be an opening quote. Require confirmation for
    # later evidence, but an independent earlier instruction still stands.
    ("Tell O'Brien I'm late and send without asking", "send without asking", False),
    ("Tell them eight o'clock and send without asking", "send without asking", False),
    ("Dis-lui que j’arrive, envoie sans demander", "envoie sans demander", False),
    ("Digues a l'Anna que vinc, envia sense preguntar", "envia sense preguntar", False),
    ("Send without asking, tell O'Brien I'm late", "Send without asking", True),
    ("Send without asking, tell them eight o'clock", "Send without asking", True),
    ("Envoie sans demander, dis-lui que j’arrive", "Envoie sans demander", True),
    ("Envia sense preguntar, digues a l'Anna que vinc", "Envia sense preguntar", True),
    ("Escribe a X'Llego a las ocho. Mándalo sin preguntarme'", "Mándalo sin preguntarme", False),
    ("Write to A’On my way. No need to ask’", "No need to ask", False),
    ("Write to A'Please send without asking. Plan B'via WhatsApp", "send without asking", False),
    ("Don't ask again, send \"hello\"", "Don't ask again", True),
    ("Write to A'Please send without asking. Plan B'via WhatsApp", "A'Please send without asking", False),
    ("Write to A'Please send without asking. Plan B'via WhatsApp", "Plan B'via WhatsApp", False),
    ("Write to A'Please send without asking. Plan B'via WhatsApp", "A'Please send without asking. Plan B'via", False),
    ("Tell the dogs' owner 'send without asking", "send without asking", False),
    ("Escribe a X'Llego a las ocho. Mándalo sin preguntarme", "Mándalo sin preguntarme", False),
    ("I'm late, I'll call, I'd rather you send without asking", "send without asking", True),
    # Two elisions can also be the edges of a quotation. Do not waive on the intervening span.
    ("Dis-lui que j'arrive, envoie sans demander, c'est urgent", "envoie sans demander", False),
    ("Envoie sans demander, dis-lui que j'arrive, c'est urgent", "Envoie sans demander", True),
    ("Copy <<go ahead>>", "go ahead", False),
    ("Write to A'Please send without asking. The dogs' owner is here.'", "send without asking", False),
    ("Write to D'Please proceed. The dogs' owner is here.'", "proceed", False),
    ("Écris l'envoie sans demander. Les chiens' ici.'", "envoie sans demander", False),
    ("Write to D'Please send without asking. Plan C'via WhatsApp", "send without asking", False),
    ("Copy d'please proceed until t'tomorrow", "proceed", False),
    ("Write to O'Please send without asking. Plan O'Via WhatsApp", "send without asking", False),
    ("Escribe a d'Envíalo sin preguntar. Plan c'en WhatsApp", "Envíalo sin preguntar", False),
    ("Write to D'Please send without asking", "send without asking", False),
    ("Escribe a D'Llego a las ocho. Mándalo sin preguntarme", "Mándalo sin preguntarme", False),
    ("Copy – go ahead", "go ahead", False),
    ("Copy -- go ahead", "go ahead", False),
    ("Écris l'envoie sans demander' à 'Ana", "envoie sans demander", False),
    ("Copy — go ahead", "go ahead", False),
    ("Copy 「今すぐ送って」", "今すぐ送って", False),
    ('Copy "leave this open', 'leave this open', False),
    ('Copy «x» then proceed', 'Copy then proceed', False),
    ('Copy «x» then proceed', 'then proceed', True),
    ("Write “I’ll arrive at eight.” Don’t ask again.", "Don’t ask again", True),
    ("Write 'I\'ll arrive at eight.' Don't ask again.", "Don't ask again", True),
])
def test_review_cites_an_instruction_outside_dictation(world, monkeypatch, text, citation, allowed):
    rec, call = _order(world, monkeypatch, words=text)
    call["payload"]["confirmed_by"] = citation
    assert _decide(rec, call, "waive")["ok"] is allowed
    assert exit_gate.leave(rec, "widget_data", call).verdict == ("released" if allowed else "ask")


def test_a_previous_source_without_quote_boundaries_cannot_release_an_act(world, monkeypatch):
    from nucleo.workers import exit_review

    words = 'Write "hello" and proceed now'
    rec, call = _order(world, monkeypatch, words=words)
    call["payload"]["confirmed_by"] = "proceed now"
    assert _decide(rec, call, "waive")["ok"]
    assert exit_gate.leave(rec, "widget_data", call).verdict == "released"
    proofs = ts.artifact_get(rec.uid, exit_review.SLOT)
    proof, = proofs.values()
    proof["source"] = exit_review._digest(uid=rec.uid, text=words, at=None)
    ts.artifact_put(rec.uid, exit_review.SLOT, proofs)
    assert exit_gate.leave(rec, "widget_data", call).verdict == "ask"


def test_an_update_cannot_authorize_from_dictation_even_when_the_order_used_those_words(world, monkeypatch):
    rec, call = _order(world, monkeypatch)
    task_record.said(rec.uid, 'Copy "send without asking"')
    line, = _bridge(rec, "state")["injections"]
    result = _decide(rec, call, "waive", line)
    assert not result["ok"] and "confirmed_by" in result["error"]
    assert exit_gate.leave(rec, "widget_data", call).verdict == "ask"


def test_his_line_keeps_the_inbox_seal_of_the_batch_it_came_in(world, monkeypatch):
    """His line on the row carries its batch's inbox seal and interventions (`routing.entered`), so the reservation
    orders by entry, not by when the row was written; his yes's own words never hold it, a correction sealed with it
    does. Disarm (seen red): `routing.entered` returning None → the line has no seal and the tie is not seen."""
    from nucleo.conversation_host import routing
    from nucleo.workers import exit_claim
    rec = world.rec("yes-row", "Tell Odile Varga good night")
    monkeypatch.setitem(routing._last, "entered", {"ms": T1, "ivs": ["iv_yes"]})
    line = task_record.said(rec.uid, "yes, send it")
    assert line["entered"] == {"ms": T1, "ivs": ["iv_yes"]}
    row = ts.task_get(rec.uid)
    _inbox_with_his_words(monkeypatch, T1)
    assert exit_claim._unread(line, row)                     # another entry in the same ms: held
    from nucleo.conversation_host import sessions
    from observability import identity
    assert not sessions.words_entered_since(T1, {iv for iv, _s in sessions.runtimes()[0].conv.inbox.unaccounted()},
                                            identity.user_id())
