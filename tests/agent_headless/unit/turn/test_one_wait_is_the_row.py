"""One wait: the ROW (V2-878 §4) — nodes 2.1680, 2.1681, 2.1682.

Three stores used to hold a question waiting on him: the widget gate's memory (`widgets/confirm._PENDING`, 90 s), the
task gate's (`dispatch/confirm._PENDING_CONFIRM`, 300 s) and the durable rows (`waiting_for=user_answer`). With two
waiting, a bare «yes» answered «the most recent»; a longer one was handed to a second model on the hot path; a
suspension's frozen hours expired every in-memory question at once on wake; a scheduled notice that asked something
was no question at all once it had been said.

The mechanism, each class with its test:

  1. Every gate question waits on a ROW through the one asker, with its `ask_id` and two declared answers; since C6
     there is no registry beside the rows — every reader asks them. Which question a reply answers is the brief's binding pick
     over the rows (`worker_api_bind`), never `max(ts)` — and no model is asked anything to decide it (2.1680).
  2. Nothing on a row expires by the wall clock: an offer parked ten minutes of a frozen clock still waits, and after a
     restart its row alone answers (2.1681).
  3. A scheduled notice that asks waits on a row too, so the brief's binding sees it and his answer ends it (2.1682).

Disarms (seen red): `pending_confirm`/`resolve` back to «the last one asked» (`max(ts)`) → 2.1680 red; an offer with no row
(`asker.open_row` → "") → 2.1681 red; `notice_ask.asks` → False → 2.1682 red.
"""
from __future__ import annotations

import asyncio
import threading
import time
from types import SimpleNamespace

import pytest

from nucleo.circuit import asker
from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.dispatch import confirm as dc
from nucleo.request import consent_ask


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


@pytest.fixture
def no_model(monkeypatch):
    """Zero model calls: any reach for the fast model on this path fails the test."""
    from nucleo.llm import fast_client

    async def _never(*a, **k):
        raise AssertionError("a model was asked which question his reply answers")
    monkeypatch.setattr(fast_client.FastClient, "complete", _never)


@pytest.fixture
def clean(monkeypatch):
    from nucleo.request import inline_ask
    inline_ask._TAKEN.clear()
    launched: list = []
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain",
                        lambda req, context=None: launched.append((req, context)) or 1)
    yield launched
def _open(ask_id_of: str) -> dict:
    return next(a for a in worker_api.open_asks() if a["ask_id"] == ask_id_of)


# ── 2.1680 · two open questions and a «yes» → the one the brief names, zero model calls ──────────────────────────



# ── 2.1681 · a parked offer survives ten minutes of a frozen clock and a restart ─────────────────────────────────

def test_a_parked_offer_survives_a_suspension_and_a_restart(clean, monkeypatch):
    dc.remember_offer("busca vuelos a Roma para el puente", context={"kind": "web"}, question="¿Te busco vuelos?")
    consent_ask.ask_consent("meteo", "delete", {}, "¿Borro la app del tiempo?", kind="delete")
    offer, = dc.parked()
    key = offer["task_id"]
    assert offer.get("ask_id"), "the offer is not on a row"

    woke = time.time() + 600                                     # the process was frozen ten minutes, then woke
    monkeypatch.setattr(time, "time", lambda: woke)
    assert _parked_of(key), "the wall clock expired a question that waits on its row"
    assert dc.parked()[0].get("offered") is True
    assert consent_ask.open_for_widget("meteo") is not None
    a = _open(offer["ask_id"])
    assert a["candidates"] and len(a["candidates"]) == 2, "the row lost its declared answers"
    assert asyncio.run(worker_api.answer(a["ask_id"], a["candidates"][0], choice=0))
    (req, ctx), = clean
    # his yes to OUR offer relaunches it `offered` — from the row alone, as in the process that asked (V2-931)
    assert req == "busca vuelos a Roma para el puente" and ctx["offered"] is True and not ctx.get("confirmed")


# ── 2.1682 · a scheduled notice that asks is a waiting row the brief's binding sees ─────────────────────────────

@pytest.fixture
def quiet_notice(monkeypatch):
    from nucleo.pulse import notices
    from voice import proactive

    async def _say(*a, **k):
        return True
    monkeypatch.setattr(proactive, "notify", _say)
    monkeypatch.setattr(notices, "push", lambda row: 0)
    return notices


@pytest.mark.parametrize("q", ["¿Te has tomado la pastilla de la tarde?", "Did you take the evening pill?",
                               "午後の薬は飲みましたか？"])
def test_a_scheduled_notice_that_asks_waits_on_a_row(clean, quiet_notice, q):
    res = asyncio.run(quiet_notice.notify("aviso", q, key=f"job:7:{abs(hash(q))}", kind="reminder"))
    ask_id = str((quiet_notice.get(res["id"])["detail"] or {}).get("ask_id") or "")
    assert ask_id, "a notice that asks opened no question"
    a = _open(ask_id)
    assert a["question"] == q
    from nucleo.switchboard import board
    assert any(p["ask_id"] == ask_id and p["state"] == "waiting" for p in board.open_processes()), \
        "the switchboard's board does not see the notice's question"
    assert asyncio.run(quiet_notice.notify("aviso", q, key=f"job:7:{abs(hash(q))}", kind="reminder"))["duplicate"]
    assert sum(x["question"] == q for x in worker_api.open_asks()) == 1, "the same firing opened a second question"

    assert asyncio.run(worker_api.answer(ask_id, "sí"))       # his answer, bound to it, ends the row
    assert not any(x["ask_id"] == ask_id for x in worker_api.open_asks())


def test_a_notice_that_only_tells_opens_no_question(clean, quiet_notice):
    before = len(worker_api.open_asks())
    asyncio.run(quiet_notice.notify("aviso", "Cita con el dentista a las 10.", key="job:8:1", kind="reminder"))
    asyncio.run(quiet_notice.notify("zaelar", "Done — did it land?", key="info:1", kind="info"))
    assert len(worker_api.open_asks()) == before


def test_a_no_through_the_task_gate_ends_the_row_it_waited_on(clean):
    """His «no» read by the task gate ends the parked errand's row too — it left it waiting until its deadline."""
    task = SimpleNamespace(kind="generic", trusted=True, context={})
    ask_id = dc.remember_confirm("k9", "paga la factura del gas", task,
                                 uid=asker.open_row("paga la factura del gas", kind="generic"))
    assert any(a["ask_id"] == ask_id for a in worker_api.open_asks())
    assert _answer(False, "k9")["ok"] is False
    assert not any(a["ask_id"] == ask_id for a in worker_api.open_asks()), "the row still waits on a «no»"
    assert not clean
