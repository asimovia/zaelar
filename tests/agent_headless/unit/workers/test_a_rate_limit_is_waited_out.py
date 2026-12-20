"""A worker that ends on a transient rate limit is relaunched once, after a bounded jittered wait.

`providers.note_failure` returns no cause for a rate limit — on purpose, a healthy tier is not put on cooldown — so
the relay had nothing to relay to and the task died on the first blip. Only `rate` is retried: quota/credit, a
rejected key and a bad request fail the same way a second later, and retrying them burns the operator's wait.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.workers import rate_retry

Z_AI_1302 = "API Error: Request rejected (429) · [1302][Rate limit reached for requests][20261011025437c9]"


@pytest.mark.parametrize("text", [Z_AI_1302, "429 Too Many Requests", "rate limit reached, slow down",
                                  "agent failed [rate]: API Error: Request rejected (429) · [1302]"])
def test_a_transient_rate_limit_is_retryable(text):
    assert rate_retry.is_transient(text)


@pytest.mark.parametrize("text", [
    "402 Payment Required: insufficient balance",
    '{"error":{"message":"Insufficient Balance"}}',
    "API Error: Request rejected (429) · [1310][Weekly/Monthly Limit Exhausted. Your limit will reset at 2026-10-12",
    "Usage limit reached for 5 hour. Your limit will reset at 22:00",
    "HTTP 401 Unauthorized", "Invalid API key · Please run /login", "403 Forbidden",
    "API Error: 400 bad request: invalid parameter", "TypeError: cannot read the manifest", "", "the agent timed out",
])
def test_quota_auth_and_bad_requests_are_not_retried(text):
    assert not rate_retry.is_transient(text)


def test_the_backoff_is_jittered_exponential_and_bounded():
    lo = rate_retry.delays(3, base=4, cap_total=100, rng=lambda: 0.0)
    hi = rate_retry.delays(3, base=4, cap_total=100, rng=lambda: 1.0)
    assert lo == [3.0, 6.0, 12.0] and hi == [5.0, 10.0, 20.0]
    capped = rate_retry.delays(5, base=4, cap_total=20, rng=lambda: 0.5)
    assert sum(capped) <= 20.0 and capped[0] == 4.0
    # the shipped schedule fits a voice errand: a couple of retries, well under half a minute of waiting
    assert 1 <= len(rate_retry.delays()) <= 3 and sum(rate_retry.delays()) <= rate_retry.RATE_RETRY_MAX_TOTAL_S <= 30


def _rec(summary, **kw):
    from nucleo.workers.session import SessionRecord
    rec = SessionRecord(task_id="w1", goal="find me a flat in Madrid", kind="web")
    rec.ok, rec.status, rec.result_summary = False, "running", summary
    for k, v in kw.items():
        setattr(rec, k, v)
    return rec


def test_a_brain_worker_that_died_on_a_rate_limit_is_relaunched_once_after_a_wait(monkeypatch):
    from nucleo.acts import errand as escalate
    sent = []
    monkeypatch.setattr(escalate, "escalate_to_slowbrain", lambda req, context=None: sent.append((req, context)) or 7)
    planned = []
    rec = _rec(Z_AI_1302)
    assert rate_retry.relaunch_after_rate(rec, 2, schedule=lambda wait, fn: planned.append((wait, fn)))
    assert len(planned) == 1 and 0 < planned[0][0] <= rate_retry.RATE_RETRY_MAX_TOTAL_S
    assert rec.handoff and rec.result_summary == "" and rec.ok is False     # relayed, not delivered as a death
    planned[0][1]()
    assert sent == [("find me a flat in Madrid", sent[0][1])]
    assert sent[0][1]["relay_gen"] == 1 and sent[0][1]["src"] == "provider_failover"


@pytest.mark.parametrize("summary,kw", [
    ("402 Payment Required: insufficient balance", {}),
    ("HTTP 401 Unauthorized", {}),
    (Z_AI_1302, {"relay_gen": 3}),                                         # the one cap of relaunches still binds
    (Z_AI_1302, {"status": "cancelled"}),
    ("No pude crear el widget — el proveedor está saturado, prueba en un momento.", {}),   # generator already waited
])
def test_a_brain_worker_is_not_relaunched_for_anything_else(summary, kw):
    rec = _rec(summary, **kw)
    assert not rate_retry.relaunch_after_rate(rec, 2, schedule=lambda *a: pytest.fail("relaunched"))
    assert rec.handoff == ""


def test_the_relay_ladder_runs_the_rate_lane_on_the_loop(monkeypatch):
    """Through the real entry point `_finish` calls, with the real scheduler (the loop's `call_later`)."""
    from nucleo.acts import errand as escalate
    from nucleo.workers.relay import relay_out_of_fuel
    monkeypatch.setattr(rate_retry, "RATE_RETRY_BASE_S", 0.01)
    sent = []
    monkeypatch.setattr(escalate, "escalate_to_slowbrain", lambda req, context=None: sent.append(req) or 7)
    rec = _rec(Z_AI_1302)

    async def _run():
        relay_out_of_fuel(rec, 2)
        await asyncio.sleep(0.2)
    asyncio.run(_run())
    assert sent == ["find me a flat in Madrid"] and rec.handoff


@pytest.mark.parametrize("change", ["exception", "stopped", "accepted", "paused", "resumed", "cancelled", "done",
                                    "new_attempt", "reopened", "changed_during_refusal"])
@pytest.mark.parametrize("initial", ["pending", "running"])
def test_a_delayed_retry_still_belongs_to_the_same_attempt(tmp_path, monkeypatch, change, initial):
    from unittest.mock import Mock
    from memory import db
    from nucleo import circuit, queue, runstate
    from nucleo.acts import errand
    from nucleo.circuit import ledger
    from nucleo.pulse import say_soon

    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "test.db"))
    db.reset_db()
    monkeypatch.setattr(queue, "_remember", Mock())
    monkeypatch.setattr(queue, "_next", Mock())
    wall = Mock()
    monkeypatch.setattr(say_soon, "notify_soon", wall)
    monkeypatch.setattr(runstate, "blocks_new_work", lambda **kw: True)
    rec = _rec(Z_AI_1302)
    uid = queue.add("worker", rec.goal)
    rec.uid = uid
    if initial == "running":
        assert queue.signal(uid, "start", by="owner")
    planned = []
    try:
        assert rate_retry.relaunch_after_rate(rec, 2, schedule=lambda _, cb: planned.append(cb))
        if change in ("paused", "resumed"):
            assert queue.signal(uid, "wait", by="owner", waiting_for="user")
            if change == "resumed":
                assert queue.signal(uid, "back", by="owner")
        if change in ("done", "cancelled", "reopened"):
            circuit.settle(row=uid, state="done" if change == "done" else "cancelled")
            if change == "reopened":
                assert queue.signal(uid, "reopen", by="owner")
        if change == "new_attempt":
            queue.wrote(uid, "progress", attempts=2)
        dispatch = Mock(wraps=errand.escalate_to_slowbrain)
        if change == "exception":
            dispatch.side_effect = RuntimeError("unavailable")
        if change == "accepted":
            from concurrent.futures import ThreadPoolExecutor

            def concurrent_pause():
                if not queue._lock.acquire(blocking=False):
                    return False
                try:
                    return queue.signal(uid, "wait", by="owner", waiting_for="user")
                finally:
                    queue._lock.release()

            def accept(*a, **kw):
                with ThreadPoolExecutor(1) as pool:
                    return 0 if pool.submit(concurrent_pause).result(timeout=1) else 7
            dispatch.side_effect = accept
        if change == "changed_during_refusal":
            def refuse(*a, **kw):
                queue.signal(uid, "wait", by="owner", waiting_for="user")
                return 0
            dispatch.side_effect = refuse
        monkeypatch.setattr(errand, "escalate_to_slowbrain", dispatch)
        before = ledger.get(uid)
        planned[0]()
        row = ledger.get(uid)
        assert dispatch.call_count == int(change in ("accepted", "stopped", "exception", "changed_during_refusal"))
        assert wall.call_count == int(change in ("exception", "stopped"))
        if change == "exception":
            assert wall.call_args.kwargs["kind"] == "done" and wall.call_args.kwargs["task_id"] == uid
        if change in ("exception", "stopped"):
            from i18n.langs import words
            assert row["state"] == "failed" and row["outcome"] == words("circuit.gave_up")
            expected = "retry_failed" if change == "exception" else "retry_refused"
            assert circuit.ending_of(uid)["why"] == expected
        elif change == "changed_during_refusal":
            assert row["state"] == "waiting"
        else:
            assert row == before
    finally:
        db.reset_db()
