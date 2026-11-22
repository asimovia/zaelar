"""CRIT-C4 at its door (V2-851 F4): building or rewriting a card of his asks first at `dispatch._run_session`, the one
door a worker is lit — whatever decides that the errand is card code.

Written BEFORE `nucleo/request/kind.py` lost its regexes (the file that was the criterion's only support): the
commission carries the brief's `errand_kind` verdict, so this holds with the old reader and the new one. The door
parks the question and starts no worker; an errand that is not card code passes the gate. Disarm: drop the gate and
a worker starts (`test_disarmed_the_door_lets_a_worker_start`).
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo import dispatch
from nucleo.dispatch import confirm as _dconf
from nucleo.workers.session_record import SessionRecord


# ── the parked question is read and answered on its ROW (C6): the asker's one answer door ────────────────────
def _parked_of(tid: str):
    from nucleo.dispatch import confirm as _c
    return next((p for p in _c.parked() if tid in (p["task_id"], p["uid"])), None)


def _only():
    from nucleo.dispatch import confirm as _c
    waiting = _c.parked()
    return waiting[0] if len(waiting) == 1 else None


def _answer(yes: bool, tid: str = ""):
    """His yes (`#0`) or no (`#1`), bound by the brief to the row; None when nothing waits there."""
    import asyncio
    from nucleo.cli import worker_api
    p = _parked_of(tid) if tid else _only()
    if p is None:
        return None
    return {"ok": yes} if asyncio.run(worker_api.answer(p["ask_id"], "", choice=0 if yes else 1)) else None

COMMISSION = ("Modificar el widget `youtube` del operador en dos cosas concretas: rediseñar el HEADER de la app "
              "para que quede más bonito y limpio")
SURE = 0.95


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(dispatch, "_deliver_confirm", lambda rec: asyncio.sleep(0))
    monkeypatch.setattr(dispatch, "_task_row", lambda *a, **k: None)
    monkeypatch.setattr(dispatch, "sync_state", lambda *a, **k: None)
    yield
def _run(req: str, verdict: str, monkeypatch) -> dict:
    """Run the door; `passed` is True when the errand went beyond the card gate (towards a worker)."""
    seen = {"passed": False}

    async def _beyond(task, key, req_):
        seen["passed"] = True
        return True                       # stop here: what lies beyond is not this test's

    monkeypatch.setattr(_dconf, "unlicensed_gate", _beyond)
    task = dispatch.Task(id="c4", request=req, kind="generic", trusted=True,
                         context={"errand_kind": {"choice": verdict, "confidence": SURE},
                                  "errand_class": {"choice": "none", "confidence": SURE}})
    dispatch._SESSIONS["c4"] = SessionRecord(task_id="c4", goal=req[:200], kind="generic")
    try:
        asyncio.run(dispatch._run_session(task))
    finally:
        dispatch._SESSIONS.pop("c4", None)
    return seen


def test_rewriting_a_card_of_his_parks_the_question_and_starts_no_worker(monkeypatch):
    seen = _run(COMMISSION, "change_card", monkeypatch)
    assert not seen["passed"], "a app of his was going to be rewritten without asking"
    p = _only()
    assert p and p["task_id"] == "c4" and p["code_change"] == "modify" and p["question"]


def test_an_errand_that_is_not_card_code_passes_the_gate(monkeypatch):
    seen = _run("búscame vuelos a Roma para el jueves", "generic", monkeypatch)
    assert seen["passed"] and not _only()


# ── his sure order starts unasked; doubt asks once (his rule of 2026-11-18) ──────────────────────────────────────────
def _run_read(req: str, monkeypatch, *, sure: bool) -> tuple[dict, list]:
    """The same door, with or without the fact that the conversation manager's build act carries (`kind.SURE`)."""
    seen, rows = {"passed": False}, []

    async def _beyond(task, key, req_):
        seen["passed"] = True
        return True

    monkeypatch.setattr(_dconf, "unlicensed_gate", _beyond)
    monkeypatch.setattr(dispatch, "_task_row", lambda how, rec, **kw: rows.append((how, kw.get("state"))))
    task = dispatch.Task(id="c5", request=req, kind="generic", trusted=True,
                         context={"errand_kind": {"choice": "change_card", "confidence": SURE},
                                  "errand_class": {"choice": "none", "confidence": SURE},
                                  **({"sure_order": True} if sure else {})})
    dispatch._SESSIONS["c5"] = SessionRecord(task_id="c5", goal=req[:200], kind="generic")
    try:
        asyncio.run(dispatch._run_session(task))
        return seen, rows
    finally:
        dispatch._SESSIONS.pop("c5", None)


def test_a_sure_order_to_change_a_card_starts_with_no_question(monkeypatch):
    """His rule (2026-11-18): certainty that he asked needs no «shall I?». The model's build act carries it as a fact
    of the errand → the errand goes on to its worker, nothing is parked."""
    seen, rows = _run_read(COMMISSION, monkeypatch, sure=True)
    assert seen["passed"] and not _only() and rows == []


def test_doubt_asks_once(monkeypatch):
    """Without that fact: ONE question, on its row, and no worker."""
    seen, rows = _run_read(COMMISSION, monkeypatch, sure=False)
    p = _only()
    assert not seen["passed"] and p and p["task_id"] == "c5" and p["code_change"] == "modify" and rows == []
    from nucleo.request import kind as _kind
    assert not _kind.sure_order({"sure_order": True, "errand_kind": {"choice": "generic", "confidence": SURE}}), \
        "a sure order that is not card work is not this gate's"
    assert not _kind.sure_order({"errand_kind": {"choice": "change_card", "confidence": SURE}}), "no fact is doubt"
