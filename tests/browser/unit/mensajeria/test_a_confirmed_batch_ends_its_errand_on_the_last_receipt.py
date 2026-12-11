"""His yes to a worker's held batch of sends: the worker resumes on the last receipt and ends the errand itself
(V2-965 live tests, CRIT-E9f; one circuit, criteria §4).

Live (v3.224): three mails to his own address, one `send_to {sends}`; his yes ran the retained call, the card queued
ONE outbox row of three parts and the three receipts settled it `sent` — and the row never ended. Live (v3.226,
v3.227): «reply to the three and archive them» — the replies went on one yes and the errand ended with no archive:
the engine followed the receipts and closed the errand itself (`no_session`), and the goal it then trusted was one
the worker had written without the archive. The worker's playbook ends by evaluating the errand against HIS REQUEST
and iterating; the engine must not end it for the worker.

Now the answer door hands the errand back (`errand_end.resumes_on_receipt`): when the last part lands, the worker
that asked ALWAYS resumes with the receipt in its re-brief, whatever goal it declared; the engine says no final line
and writes no verdict, and the row's goal is the errand's again (the act's end state gives way), so the resumed
session's close is judged as any session's. Only a worker that cannot be resumed lets the receipt end the row.

Exact sequences: batch asked → yes → part 1, part 2 (nothing) → part 3 → the worker resumes, nothing settled, no line ·
reply batch → yes → 3 receipts → resume → it archives → the archive's receipt and its close → met, once · a goal that
forgot the archive (met by the sends alone) → the worker still resumes, and its close is the circuit's to judge.

Disarm: put `no_session` back in the answer door → the first case settles `met` and the worker never resumes.
"""
from __future__ import annotations

import asyncio

import pytest

from tests.waiting import until
from widgets import store as wstore
from widgets.mensajeria import data

MAIL = "operator@example.com"
CALL = {"widget_id": "mensajeria", "action": "send_to",
        "payload": {"to_self": True, "channel": "email", "contact": "mi propia dirección de correo",
                    "sends": [{"subject": f"Prueba {n}", "text": f"w_body {n}"} for n in ("uno", "dos", "tres")]}}


class _Rec:
    def __init__(self, uid):
        self.uid, self.task_id, self.title, self.goal, self.kind = uid, uid, "w_errand", "w_errand", "generic"
        self.surface, self.trace_id, self.mandate = "", "", {}


@pytest.fixture
def yes(tmp_path, monkeypatch):
    from connectors.messaging import store as msgstore
    from nucleo import circuit, consent
    from nucleo.circuit import ledger, waits
    from nucleo.cli import worker_api, worker_api_answer, worker_policy
    from nucleo.request import errand_end
    from nucleo.request import send_receipt as sr
    from nucleo.workers import exit_gate
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(wstore, "_last_hash", {})
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    consent._reset_for_tests()
    msgstore.set_platform_status("email", "connected", None, None, own=MAIL)
    settled, said, outcomes = [], [], []
    monkeypatch.setattr(circuit, "settle", lambda **kw: settled.append(kw.get("verdict")) or outcomes.append(kw.get("outcome")))
    monkeypatch.setattr(worker_api, "classify_act", lambda *a, **k: worker_policy.ALLOW)
    monkeypatch.setattr(exit_gate, "leave", lambda *a, **k: None)
    monkeypatch.setattr(worker_api_answer, "decision", lambda *a, **k: "yes")
    monkeypatch.setattr(worker_api_answer, "_record_for", lambda e: _Rec(e["uid"]))
    monkeypatch.setattr(waits, "mark", lambda *a, **k: None)
    monkeypatch.setattr(ledger, "resumed", lambda *a, **k: None)

    async def _say(uid, stage, key, **fmt):
        said.append(stage)
    monkeypatch.setattr(sr, "_say", _say)
    monkeypatch.setattr(sr, "_mark_landed", lambda *a, **k: None)
    monkeypatch.setattr(sr, "POLL_S", 0.01)
    monkeypatch.setattr(sr, "REREAD_S", 0.0)
    for d in (errand_end._live, errand_end._landed_n, errand_end._closed):
        d.clear()
    errand_end._failed.clear()
    errand_end._resumes.clear()
    yield worker_api, worker_api_answer, settled, said, outcomes
    consent._reset_for_tests()


def _part_lands(n: int) -> None:
    from widgets.messages import sent
    d = data.load_db()
    ref = next(r["ref"] for r in d["outbox"] if r.get("parts") == 3)
    sent.outbox_settle(d, ref, True, part=f"email|{MAIL}")
    wstore.save("mensajeria", d)


def _resumed(monkeypatch, tid: int = 7) -> list:
    from nucleo.cli import worker_api_resume
    resumed = []
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda u, entry, src="answer", **k: resumed.append(
        (u, src, entry.get("receipt"))) or tid)
    return resumed


def test_the_last_part_of_a_confirmed_batch_resumes_its_worker(yes, monkeypatch):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    resumed = _resumed(monkeypatch)
    uid, corr = "errand-batch", "1:widget_data:1:wq1"
    worker_api._ACTS[corr] = {"corr_id": corr, "ask_id": corr, "uid": uid, "task_id": uid, "state": "pending",
                              "question": "w_shall I send them?", "retained": {"action": "widget_data", "payload": CALL}}

    async def run():
        assert await worker_api_answer._answer(corr, "Sí, mándalos.") is True
        assert [r.get("parts") for r in data.load_db()["outbox"]] == [3], "one row of three parts"
        for n in (1, 2):
            _part_lands(n)
            await asyncio.sleep(0.05)
            assert resumed == [] and settled == [], "the worker resumed before the last part"
        _part_lands(3)
        await until(lambda: resumed, "the worker resumed after the last part")
        await asyncio.sleep(0.02)
        assert resumed == [(uid, "receipt", "sent")] and settled == [] and said == [], (resumed, settled, said)
    try:
        asyncio.run(run())
    finally:
        worker_api._ACTS.pop(corr, None)


def test_a_worker_that_cannot_be_resumed_lets_the_receipt_end_the_row(yes, monkeypatch):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    _resumed(monkeypatch, tid=0)
    uid, corr = "errand-gone", "1:widget_data:1:wq4"
    worker_api._ACTS[corr] = {"corr_id": corr, "ask_id": corr, "uid": uid, "task_id": uid, "state": "pending",
                              "question": "w_shall I send them?", "retained": {"action": "widget_data", "payload": CALL}}

    async def run():
        assert await worker_api_answer._answer(corr, "Sí.") is True
        for n in (1, 2, 3):
            _part_lands(n)
        await until(lambda: settled, "the row ended on its receipt")
        await asyncio.sleep(0.02)
        assert settled == ["met"] and said == ["sent"], (settled, said)
    try:
        asyncio.run(run())
    finally:
        worker_api._ACTS.pop(corr, None)


def test_an_errand_with_a_step_left_resumes_its_session_and_ends_after_it(yes, monkeypatch):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    from nucleo.circuit import spec
    from nucleo.cli import worker_api_resume
    from nucleo.request import errand_end
    from widgets.messages import sent
    uid, corr = "errand-reply-archive", "1:widget_data:1:wq2"
    goal = {"widget": "mensajeria", "collection": "outbox", "where": {"kind": "archive", "state": "sent"}}
    spec.persist(uid, {"done_when": goal, "source": "worker", "task_id": uid})       # the worker's declared goal
    resumed = _resumed(monkeypatch)
    worker_api._ACTS[corr] = {"corr_id": corr, "ask_id": corr, "uid": uid, "task_id": uid, "state": "pending",
                              "question": "w_shall I send them?", "retained": {"action": "widget_data", "payload": CALL}}
    d = data.load_db()                     # the mail the resumed session archives
    d["items"].append({"platform": "email", "chatId": MAIL, "senderId": MAIL, "messageId": "4471", "uid": "4471",
                       "from": "Op", "subject": "Prueba uno", "ts": 9.0})
    wstore.save("mensajeria", d)

    async def run():
        assert await worker_api_answer._answer(corr, "Sí.") is True
        for n in (1, 2, 3):
            _part_lands(n)
        await until(lambda: resumed, "the session resumed after the last receipt")
        await asyncio.sleep(0.02)
        assert resumed == [(uid, "receipt", "sent")] and settled == [], (resumed, settled)
        # the resumed session archives (its own act, followed like a send), then its session closes
        call = {"widget_id": "mensajeria", "action": "archive", "payload": {"messageId": f"email|{MAIL}|4471"}}
        res = await worker_api._one_act(_Rec(uid), "widget_data", call)
        assert res.get("ok"), res
        errand_end.session_closed(uid)
        await asyncio.sleep(0.05)
        assert settled == [], "met before the archive left"
        d2 = data.load_db()
        ref = next(r["ref"] for r in d2["outbox"] if r.get("kind") == "archive")
        sent.outbox_settle(d2, ref, True, part=f"email|{MAIL}")
        wstore.save("mensajeria", d2)
        await until(lambda: settled, "the errand settled after the archive")
        assert settled == ["met"], settled
    try:
        asyncio.run(run())
    finally:
        worker_api._ACTS.pop(corr, None)


def test_a_goal_that_forgot_the_archive_still_hands_the_errand_back(yes, monkeypatch):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    from nucleo.circuit import spec
    from nucleo.request import errand_end
    uid, corr = "errand-goal-without-archive", "1:widget_data:1:wq3"
    goal = {"widget": "mensajeria", "collection": "outbox", "where": {"kind": "send", "state": "sent"}}
    spec.persist(uid, {"done_when": goal, "source": "worker", "task_id": uid})   # met by the sends alone
    resumed = _resumed(monkeypatch)
    worker_api._ACTS[corr] = {"corr_id": corr, "ask_id": corr, "uid": uid, "task_id": uid, "state": "pending",
                              "question": "w_shall I send them?", "retained": {"action": "widget_data", "payload": CALL}}

    async def run():
        assert await worker_api_answer._answer(corr, "Sí.") is True
        for n in (1, 2, 3):
            _part_lands(n)
        await until(lambda: resumed, "the worker resumed though its goal holds")
        await asyncio.sleep(0.02)
        assert settled == [] and said == [], (settled, said)
        assert (spec.of_task(uid) or {}).get("done_when") == goal, "the row's goal is the errand's again"
        assert errand_end.session_closed(uid) is False, "the resumed session's close is the circuit's to judge"
        assert settled == []
    try:
        asyncio.run(run())
    finally:
        worker_api._ACTS.pop(corr, None)
