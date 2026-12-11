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

Disarm: drop `no_session` from the answer door → the row is never settled.
"""
from __future__ import annotations

import asyncio

import pytest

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
    settled, said = [], []
    monkeypatch.setattr(circuit, "settle", lambda **kw: settled.append(kw.get("verdict")))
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
    yield worker_api, worker_api_answer, settled, said
    consent._reset_for_tests()


def _part_lands(n: int) -> None:
    from widgets.messages import sent
    d = data.load_db()
    ref = next(r["ref"] for r in d["outbox"] if r.get("parts") == 3)
    sent.outbox_settle(d, ref, True, part=f"email|{MAIL}")
    wstore.save("mensajeria", d)


def test_the_last_part_of_a_confirmed_batch_ends_the_errand(yes):
    worker_api, worker_api_answer, settled, said = yes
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
        for _ in range(100):
            await asyncio.sleep(0.01)
            if settled:
                break
        await asyncio.sleep(0.02)
        assert settled == ["met"] and said == ["sent"], (settled, said)
    try:
        asyncio.run(run())
    finally:
        worker_api._ACTS.pop(corr, None)
