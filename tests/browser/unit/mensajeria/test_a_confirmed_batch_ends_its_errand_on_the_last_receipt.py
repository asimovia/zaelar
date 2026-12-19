"""CRIT-T2f 🔒 — the playbook runs start to end in the worker: after his yes the asking worker always resumes, and only
its own final evaluation ends its errand (V2-965 live tests; operator order 2026-12-11).

Live (v3.226, v3.227): «reply to the three and archive them» — the three replies were asked once and went on his yes;
the engine then followed their receipts and ended the errand itself (`met`, its own «done» line), so the worker never
reached its last checkpoints and the archive never ran; the goal the engine trusted was one the worker had written
without the archive. Now every receipt of a worker's errand goes back to that worker (`errand_end`): the engine writes
no verdict and says no final line for it.

Exact live sequence (first case): reply ×3 asked once → his yes → the batch runs → parts 1, 2 (nothing) → part 3 →
the worker resumes with the receipt → it archives (its own act, followed) → its session closes (not judged: the
archive is out) → the archive's receipt → the worker resumes again → its own evaluation against his request (reply
and archive) holds → its close is the circuit's to judge, the engine having written nothing.

Also: a goal the worker wrote WITHOUT the archive (met by the replies alone) still hands the errand back, with the
re-brief pointing it at checkpoint 8 — verify against HIS REQUEST; a failed part resumes it with the failure (its
playbook retries, asks or reports; never `unmet` from the engine); a worker that cannot be resumed is resumed by id once
more, then the row ends `worker_lost` — never `met`; a row NO worker drives (a timed act) ends on its receipt.

Disarm: `no_session` back in the answer door → the first case ends `met` from the engine and the worker never resumes.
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
    monkeypatch.setattr(circuit, "settle", lambda **kw: settled.append(kw.get("verdict") or kw.get("why")) or
                        outcomes.append(kw.get("outcome")))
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
    for d in (errand_end._live, errand_end._closed, errand_end._outcomes, sr._taken):
        d.clear()
    errand_end._no_worker.clear()
    yield worker_api, worker_api_answer, settled, said, outcomes
    consent._reset_for_tests()
    for uid in ("errand-reply-archive", "errand-goal-without-archive", "errand-bounced", "errand-gone"):
        ledger.store().task_forget(uid)


def _part_lands(n: int, ok: bool = True) -> None:
    from widgets.messages import sent
    d = data.load_db()
    ref = next(r["ref"] for r in d["outbox"] if r.get("parts") == 3)
    sent.outbox_settle(d, ref, ok, "w_bounced" if not ok else "", part=f"email|{MAIL}")
    wstore.save("mensajeria", d)


def _resumed(monkeypatch, tid: int = 7) -> list:
    from nucleo.cli import worker_api_resume
    resumed = []
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda u, entry, src="answer", **k: resumed.append(
        (u, src, entry.get("receipt"), bool(k.get("fresh")))) or tid)
    return resumed


def _asked(worker_api, uid: str, corr: str) -> None:
    from nucleo.circuit import ledger
    ledger.store().task_put({"id": uid, "title": "w_errand", "state": "waiting"})   # its row waits on the question
    ledger.store().task_patch(uid, state="waiting", ask_id=corr)
    worker_api._ACTS[corr] = {"corr_id": corr, "ask_id": corr, "uid": uid, "task_id": uid, "state": "pending",
                              "question": "w_shall I send the three replies?",
                              "retained": {"action": "widget_data", "payload": CALL}}


REQUEST = {"all": [{"widget": "mensajeria", "collection": "outbox", "where": {"parts": 3, "state": "sent"}},
                   {"widget": "mensajeria", "collection": "outbox", "where": {"kind": "archive", "state": "sent"}}]}


def test_reply_three_and_archive_the_worker_resumes_archives_and_ends_it_itself(yes, monkeypatch):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    from nucleo.circuit import verify
    from nucleo.request import errand_end
    from widgets.messages import sent
    resumed = _resumed(monkeypatch)
    uid, corr = "errand-reply-archive", "1:widget_data:1:wq1"
    _asked(worker_api, uid, corr)
    d = data.load_db()                     # the mail the resumed worker archives
    d["items"].append({"platform": "email", "chatId": MAIL, "senderId": MAIL, "messageId": "4471", "uid": "4471",
                       "from": "Op", "subject": "Prueba uno", "ts": 9.0})
    wstore.save("mensajeria", d)

    async def run():
        assert await worker_api_answer.answer(corr, "Sí, mándalas.") is True
        assert [r.get("parts") for r in data.load_db()["outbox"]] == [3], "one question, one batch of three"
        for n in (1, 2):
            _part_lands(n)
            await asyncio.sleep(0.05)
            assert resumed == [] and settled == [], "handed back before its last part"
        _part_lands(3)
        await until(lambda: resumed, "the worker resumed after the last part")
        assert resumed == [(uid, "receipt", "sent", False)] and settled == [] and said == [], (resumed, settled, said)
        assert verify.check(REQUEST) is False, "his request is not done yet: the archive is owed"
        call = {"widget_id": "mensajeria", "action": "archive", "payload": {"messageId": f"email|{MAIL}|4471"}}
        assert (await worker_api._one_act(_Rec(uid), "widget_data", call)).get("ok")
        assert errand_end.session_closed(uid) is True, "a close with the archive still out is not judged"
        d2 = data.load_db()
        ref = next(r["ref"] for r in d2["outbox"] if r.get("kind") == "archive")
        sent.outbox_settle(d2, ref, True, part=f"email|{MAIL}")
        wstore.save("mensajeria", d2)
        await until(lambda: len(resumed) == 2, "the archive's receipt went back to the worker")
        assert resumed[1] == (uid, "receipt", "sent", False) and settled == [] and said == [], (resumed, settled)
        assert verify.check(REQUEST) is True, "its own evaluation against his request holds"
        assert errand_end.session_closed(uid) is False, "its last close is the circuit's to judge, as any session's"
        assert settled == [], "the engine wrote no verdict on the worker's errand"
    try:
        asyncio.run(run())
    finally:
        worker_api._ACTS.pop(corr, None)


def test_a_goal_that_forgot_the_archive_still_hands_the_errand_back_to_be_evaluated(yes, monkeypatch):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    from nucleo.circuit import spec, verify
    from nucleo.cli import worker_api_resume
    resumed = _resumed(monkeypatch)
    uid, corr = "errand-goal-without-archive", "1:widget_data:1:wq2"
    spec.persist(uid, {"done_when": REQUEST["all"][0], "source": "worker", "task_id": uid})   # met by the replies
    _asked(worker_api, uid, corr)

    async def run():
        assert await worker_api_answer.answer(corr, "Sí.") is True
        for n in (1, 2, 3):
            _part_lands(n)
        await until(lambda: resumed, "the worker resumed though its own goal holds")
        assert settled == [] and said == [], (settled, said)
        assert verify.check(REQUEST["all"][0]) is True and verify.check(REQUEST) is False
        brief = worker_api_resume.rebrief({"id": uid, "title": "w_errand"}, {
            "question": "w_q", "answer": "Sí", "retained": {"action": "widget_data"}, "result": {"ok": True},
            "receipt": resumed[0][2]})
        assert "receipt came back: sent" in brief and "checkpoint 8" in brief, brief
    try:
        asyncio.run(run())
    finally:
        worker_api._ACTS.pop(corr, None)


def test_a_failed_part_resumes_the_worker_with_the_failure(yes, monkeypatch):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    resumed = _resumed(monkeypatch)
    uid, corr = "errand-bounced", "1:widget_data:1:wq3"
    _asked(worker_api, uid, corr)

    async def run():
        assert await worker_api_answer.answer(corr, "Sí.") is True
        _part_lands(1, ok=False)
        await until(lambda: resumed, "the failure went back to the worker")
        assert resumed[0][2].startswith("failed") and settled == [] and said == [], (resumed, settled, said)
    try:
        asyncio.run(run())
    finally:
        worker_api._ACTS.pop(corr, None)


def test_a_worker_that_cannot_be_resumed_is_lost_never_met(yes, monkeypatch):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    resumed = _resumed(monkeypatch, tid=0)
    uid, corr = "errand-gone", "1:widget_data:1:wq4"
    _asked(worker_api, uid, corr)

    async def run():
        assert await worker_api_answer.answer(corr, "Sí.") is True
        for n in (1, 2, 3):
            _part_lands(n)
        await until(lambda: settled, "the row ended")
        assert [r[3] for r in resumed] == [False, True], "resumed by id once more (CRIT-T1)"
        assert settled == ["worker_lost"] and said == [], (settled, said)
    try:
        asyncio.run(run())
    finally:
        worker_api._ACTS.pop(corr, None)


def test_a_row_no_worker_drives_ends_on_its_receipt(yes, monkeypatch):
    worker_api, worker_api_answer, settled, said, outcomes = yes
    from nucleo.request import errand_end
    from nucleo.request import send_receipt as sr
    resumed = _resumed(monkeypatch)
    uid = "later-fired-send"

    async def run():
        res = await worker_api._exec_allow("widget_data", CALL, _Rec(uid))
        assert res.get("ok"), res
        from nucleo import on_his_behalf as _ob
        wid, act, inner = _ob._resolve(CALL)
        sr.follow_soon(uid, wid, act, inner, res, sr.end_state(wid, act, inner))
        errand_end.no_session(uid)                 # a timed act the engine fired: no worker drives it
        for n in (1, 2, 3):
            _part_lands(n)
        await until(lambda: settled, "the row ended on its receipt")
        assert settled == ["met"] and said == ["sent"] and resumed == [], (settled, said, resumed)
    asyncio.run(run())


def test_a_worker_row_nobody_carries_is_resumed_once_then_lost_never_met(monkeypatch):
    """CRIT-T2f + T1: a worker gone with its row live is not judged by the engine, even when its end state holds — its
    worker is resumed by id once to finish and judge it; gone again, the row is `worker_lost`. A row with no worker
    session (an inline row of a previous boot) is still judged once from its end state."""
    from types import SimpleNamespace
    from nucleo import circuit
    from nucleo.circuit import ledger, spec
    from nucleo.cli import worker_api_resume
    from nucleo.request import errand_end
    rows = {"w-row": {"id": "w-row", "session_id": "s-1"}, "abc123-i1": {"id": "abc123-i1"}}
    monkeypatch.setattr(ledger, "store", lambda: SimpleNamespace(task_get=rows.get))
    monkeypatch.setattr(spec, "of_task", lambda uid: {"done_when": {"w": 1}})
    monkeypatch.setattr(spec, "attest", lambda e, now=None: True)          # its end state reads met
    settled, resumed = [], []
    monkeypatch.setattr(circuit, "settle", lambda **kw: settled.append(kw.get("verdict") or kw.get("why")))
    monkeypatch.setattr(ledger, "_settle", lambda **kw: settled.append(kw.get("state")))
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda u, entry, **k: resumed.append(u) or 7)
    monkeypatch.setattr(errand_end, "_gone", set())
    assert ledger.settle_unclaimed("w-row", "w_gone", 1.0) == 1
    assert resumed == ["w-row"] and settled == [], "resumed by id once, not judged"
    assert ledger.settle_unclaimed("w-row", "w_gone", 2.0) == 1
    assert resumed == ["w-row"] and settled == ["worker_lost"], (resumed, settled)
    assert ledger.settle_unclaimed("abc123-i1", "w_restart", 3.0) == 1
    assert settled[-1] == "met" and resumed == ["w-row"], "an inline row is judged once from its end state"
