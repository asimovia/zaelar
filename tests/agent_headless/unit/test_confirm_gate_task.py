"""The confirm-gate for an irreversible TASK is a question with an answer (V2-126, 2026-08-18).

It used to be a dead end. `dispatch.run_task` stopped the task, spoke the question through the proactive rail,
dropped the SessionRecord — and NOTHING anywhere ever set `context["confirmed"]`, so a «sí» from the operator
had nowhere to go. Now the question waits on its ROW (C6: the only place it lives) and his answer reaches it through
the asker's one answer door (`worker_api.answer` → `confirm.rerun_start`).
"""
from __future__ import annotations

import asyncio
import time

from nucleo import danger, dispatch
from nucleo.cli import worker_api


class _Task:
    def __init__(self, kind="web", trusted=True, context=None):
        self.kind, self.trusted, self.context = kind, trusted, dict(context or {})


def _parked(tid: str) -> dict | None:
    return next((p for p in dispatch.parked() if p["task_id"] == tid), None)


def _answer(tid: str, yes: bool) -> bool:
    """His yes (`#0`) or no (`#1`), bound by the brief to the question's row."""
    return asyncio.run(worker_api.answer(_parked(tid)["ask_id"], "", choice=0 if yes else 1))


def test_the_question_survives_the_turn_that_asked_it():
    dispatch.remember_confirm("9", "cancela mi suscripción a Netflix", _Task())
    p = _parked("9")
    assert p and p["question"] == danger.confirm_question("cancela mi suscripción a Netflix")


def test_a_yes_re_dispatches_the_SAME_request_with_confirmed_set(monkeypatch):
    sent: list = []
    from nucleo.acts import errand as esc
    monkeypatch.setattr(esc, "escalate_to_slowbrain",
                        lambda req, context=None: sent.append((req, dict(context or {}))) or 1)
    dispatch.remember_confirm("9", "cancela mi suscripción a Netflix", _Task(context={"src": "probe"}))
    assert _answer("9", True)
    (req, ctx), = sent
    assert req == "cancela mi suscripción a Netflix"
    assert ctx["confirmed"] is True        # …which is what makes the gate let it through this time
    assert ctx["src"] == "probe"           # the original context is preserved, not rebuilt
    assert _parked("9") is None


def test_a_no_drops_it_and_launches_nothing(monkeypatch):
    sent: list = []
    from nucleo.acts import errand as esc
    monkeypatch.setattr(esc, "escalate_to_slowbrain", lambda req, context=None: sent.append(req) or 1)
    dispatch.remember_confirm("9", "paga la factura de la luz", _Task())
    assert _answer("9", False)
    assert sent == [] and _parked("9") is None


def test_a_confirmation_nobody_answers_ends_by_its_rows_rule(monkeypatch):
    """A question that hangs forever silently blocks the next one — so it ends by its ROW's rule (`answer_wait_days`,
    CRIT-T4), and a late «sí» has nothing left to start."""
    from nucleo.circuit import ledger
    sent: list = []
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain", lambda req, context=None: sent.append(req) or 1)
    dispatch.remember_confirm("9", "paga la factura de la luz", _Task())
    ask_id = _parked("9")["ask_id"]
    ledger.expired_waits(now=time.time() + ledger.answer_wait_s() + 1)
    assert _parked("9") is None
    assert not asyncio.run(worker_api.answer(ask_id, "", choice=0)) and not sent


def test_two_irreversible_asks_wait_side_by_side():
    """V2-878 §4: a second ask no longer supersedes the first — «the most recent» answered a question he was not
    answering. Both wait; which one his reply answers is the brief's pick over their rows."""
    dispatch.remember_confirm("9", "paga la factura de la luz", _Task())
    dispatch.remember_confirm("10", "cancela mi suscripción a Netflix", _Task())
    assert sorted(p["task_id"] for p in dispatch.parked()) == ["10", "9"]


# ── DINERO vs simplemente irreversible (V2-129, 2026-08-18) ──────────────────────────────────────────────
# The `renew-gym-membership__es` case ended with the tester itself stopping execution: «no me has dicho cuánto
# vas a pagar ni me has pedido confirmación. No hagas el cargo hasta que me pases el importe y te confirme».
# It was right twice: there was no amount, and there could not have been one (nobody had checked the fee). A
# generic question does not say the one thing that must be heard before authorizing a charge — that nothing is
# paid without seeing the amount.
def _es(fn):
    """V2-682 — the two questions moved to the language table, so the cases pin the LANGUAGE they read in.
    They used to assert Spanish words against a function that now answers in the operator's language, and
    the operator heard this very sentence in Spanish in the middle of an English session (2026-09-12)."""
    import os
    prev = os.environ.get("ZAELAR_LANGUAGE")
    os.environ["ZAELAR_LANGUAGE"] = "es"
    try:
        return fn()
    finally:
        os.environ.pop("ZAELAR_LANGUAGE", None) if prev is None else os.environ.__setitem__(
            "ZAELAR_LANGUAGE", prev)


def test_a_money_order_promises_the_amount_before_charging():
    q = _es(lambda: danger.confirm_question("Renueva mi cuota del gimnasio de este mes", cls="moves_money"))
    assert "mueve dinero" in q.lower()
    assert "importe" in q                     # la promesa que el tester echó en falta
    assert "sin tu OK" in q


def test_the_money_promise_survives_the_translation():
    """The promise is the POINT of this question, so it has to be in every language's version of it."""
    q = danger.confirm_question("Renew my gym membership for this month", cls="moves_money")   # default language: English
    assert "moves money" in q.lower() and "exact amount" in q.lower() and "your OK" in q


def test_a_non_money_irreversible_keeps_the_generic_question():
    """Deleting an account or publishing an ad is irreversible but costs nothing: promising an amount would be
    meaningless."""
    for req in ("borra la cuenta", "publica el anuncio en Wallapop", "cancela mi suscripción a Netflix"):
        q = _es(lambda: danger.confirm_question(req, cls="account_change"))
        assert "mueve dinero" not in q.lower(), req
        assert "irreversible" in q, req
