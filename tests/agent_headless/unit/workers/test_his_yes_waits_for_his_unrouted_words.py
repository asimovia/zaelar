"""INI-103-T2: the act his yes runs, held only by his words the manager has not routed yet, waits for that decision and
goes once more — never told «reassess» while his yes stands (`worker_api_retained._run_held`, `exit_claim.routed_after`)."""
import asyncio
from types import SimpleNamespace

import pytest

from nucleo.cli import worker_api, worker_api_retained
from nucleo.conversation_host import sessions
from nucleo.request import consent_ask
from nucleo.workers import task_files, taint

HELD = {"ok": False, "error": "Nothing ran.", "outcome": "not_run", "his_words": {"ivs": ["iv_w"], "account": "acct"}}


@pytest.mark.parametrize("routed", [True, False])
def test_his_yes_waits_for_his_unrouted_words_then_runs_once(monkeypatch, routed):
    """Routed in time → the reservation is tried once more and the act runs once; not routed → nothing runs.
    Disarm (seen red): `routed_after` returning False → the act never runs after his yes."""
    tries, ran = [], []

    def prepare(rec, action, payload, expected, verdict, original="", review=None):
        tries.append(action)
        return (HELD if len(tries) == 1 else None), payload, None

    async def dispatch(action, payload, rec, claim):
        ran.append(action)
        return {"ok": True}

    async def decided(ivs, account):
        assert (ivs, account) == (["iv_w"], "acct")
        return routed

    async def written(*a, **k):
        return None
    monkeypatch.setattr(worker_api, "_prepare", prepare)
    monkeypatch.setattr(worker_api, "_dispatch", dispatch)
    monkeypatch.setattr(sessions, "routed", decided)
    monkeypatch.setattr(consent_ask, "recount", lambda e, rec=None: None)
    monkeypatch.setattr(taint, "cleared", lambda rec: None)
    monkeypatch.setattr(task_files, "write", written)
    e = {"retained": {"action": "schedule", "payload": {}}, "uid": "w_u1"}
    got = asyncio.run(worker_api_retained._run_held(e, None))
    if routed:
        assert (len(tries), ran, got) == (2, ["schedule"], {"ok": True})
    else:
        assert (len(tries), ran, got.get("his_words")) == (1, [], {"ivs": ["iv_w"], "account": "acct"})


def test_the_wait_is_bounded_by_the_managers_two_declared_transport_timeouts(monkeypatch):
    """No loose literal: the manager ends a run with data or an error within its request and its stand-in, so the wait
    is two of its declared transport timeouts (`Config.model_timeout_max_ms`). Disarm (seen red): a literal bound."""
    from conversation.config import Config
    monkeypatch.setattr(sessions, "runtimes", lambda: [SimpleNamespace(conv=SimpleNamespace(cfg=Config()))])
    assert sessions.decided_within_s() == 2 * Config().model_timeout_max_ms / 1000
    monkeypatch.setattr(sessions, "runtimes", lambda: [SimpleNamespace(conv=SimpleNamespace(cfg=Config(model_timeout_max_ms=7000)))])
    assert sessions.decided_within_s() == 14.0
