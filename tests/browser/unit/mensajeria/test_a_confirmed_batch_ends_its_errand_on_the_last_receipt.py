"""His yes to a batch of sends ends the errand when its last part lands (V2-965 live test, CRIT-E9f).

Live (v3.224): three mails to his own address, one `send_to {sends}`; his yes ran the retained call, the card queued
ONE outbox row of three parts and the three receipts settled it `sent`. The row never ended: «running · following its
receipt · waits user_answer», and the next errand heard «they are still being sent». His yes to a send is FOLLOWED —
no worker session is resumed for it (`e.followed`) — and the errand's end (`errand_end`) waits for its session to
close before the last receipt may end the row. Nothing closed a session that was never resumed. Now the answer door,
which decides that no session resumes, says so to the errand (`errand_end.no_session`): the last receipt ends the row
`met`, and a receipt that already landed ends it at once. The same for a task for later that fires its send.

Exact sequence: the batch asked → his yes → the retained `send_to {sends}` runs (to_self, three parts, subject + text)
→ one outbox row of three → part 1, part 2 (still running) → part 3 → the row is `met`, once, with its one line.

Live again (v3.226): «reply to the three and archive them» — the three replies asked once, his yes, three receipts,
and the errand ended `done` with no archive at all: the followed act's last receipt is not the errand's end when its
own end state (the goal, kept beside the act's end state on the row) is not met. Then the session that asked resumes
with the act's result and its receipt, does what is left, and its own close ends the row.

Exact sequence (second case): reply batch asked → yes → 3 receipts → the session resumes (not settled) → it archives →
the archive's receipt and its close → met, once.

The goal also judges the RESUMED session's close: a session that closes without doing what was left ends `unmet`
with what is missing, never `met` (third case).

Disarm: drop `no_session` from the answer door → the row is never settled; drop the goal read at the end → the
second case ends `met` before the archive; drop the goal read at the resumed close → the third case ends `met`.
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
    errand_end._unresumed.clear()
    errand_end._resumed_for.clear()
    yield worker_api, worker_api_answer, settled, said, outcomes
    consent._reset_for_tests()


def _part_lands(n: int) -> None:
    from widgets.messages import sent
    d = data.load_db()
    ref = next(r["ref"] for r in d["outbox"] if r.get("parts") == 3)
    sent.outbox_settle(d, ref, True, part=f"email|{MAIL}")
    wstore.save("mensajeria", d)


def test_the_last_part_of_a_confirmed_batch_ends_the_errand(yes):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    uid, corr = "errand-batch", "1:widget_data:1:wq1"
    worker_api._ACTS[corr] = {"corr_id": corr, "ask_id": corr, "uid": uid, "task_id": uid, "state": "pending",
                              "question": "w_shall I send them?", "retained": {"action": "widget_data", "payload": CALL}}

    async def run():
        assert await worker_api_answer._answer(corr, "Sí, mándalos.") is True
        assert [r.get("parts") for r in data.load_db()["outbox"]] == [3], "one row of three parts"
        for n in (1, 2):
            _part_lands(n)
            await asyncio.sleep(0.05)
            assert settled == [], "the errand ended before its last part"
        _part_lands(3)
        await until(lambda: settled, "the errand settled after its last part")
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
    resumed = []
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda u, entry, src="answer", **k: resumed.append(
        (u, src, entry.get("receipt"))) or 7)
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


def test_a_resumed_session_that_closes_without_the_step_left_ends_unmet(yes, monkeypatch):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    from nucleo.circuit import spec
    from nucleo.cli import worker_api_resume
    from nucleo.request import errand_end
    uid, corr = "errand-reply-no-archive", "1:widget_data:1:wq3"
    goal = {"widget": "mensajeria", "collection": "outbox", "where": {"kind": "archive", "state": "sent"}}
    spec.persist(uid, {"done_when": goal, "source": "worker", "task_id": uid})
    resumed = []
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda u, entry, src="answer", **k: resumed.append(u) or 7)
    worker_api._ACTS[corr] = {"corr_id": corr, "ask_id": corr, "uid": uid, "task_id": uid, "state": "pending",
                              "question": "w_shall I send them?", "retained": {"action": "widget_data", "payload": CALL}}

    async def run():
        assert await worker_api_answer._answer(corr, "Sí.") is True
        for n in (1, 2, 3):
            _part_lands(n)
        await until(lambda: resumed, "the session resumed after the last receipt")
        assert settled == []
        assert errand_end.session_closed(uid) is True          # the resumed session closes, nothing archived
        await asyncio.sleep(0.02)
        assert settled == ["unmet"] and said == [], (settled, said)
        assert outcomes[-1], "what is missing is said with the verdict"
    try:
        asyncio.run(run())
    finally:
        worker_api._ACTS.pop(corr, None)
