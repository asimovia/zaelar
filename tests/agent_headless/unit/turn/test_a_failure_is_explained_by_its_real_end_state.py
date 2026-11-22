"""A failure is explained by the errand's real end state, never by an invented one (node 2.458).

three-tasks-at-once (EN, 2026-10-11 02:58), t7: «the widget got built and then everything got wiped in a reset» —
`resets_during_round: 0`. The game had been DROPPED by a «no» the gate read off a sentence about monitors, and from
then on the state said nothing about it; asked, the model made a cause up. Later, the rebuilt game's worker died on
«the agent timed out» (every platform-game build of the last days hit the generator's cap) and the operator was told
only «I couldn't build the widget».

  · a declined confirmation is a FACT in the live state (like an expired one) until the errand is asked again;
  · the generator's timeout reaches him as its reason.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from nucleo.dispatch import confirm as dc

GAME = "Build a playable platform game widget, Super Mario style, with coins"


def _park(tid: str = "2", request: str = GAME) -> None:
    from types import SimpleNamespace
    dc.remember_code_change(tid, request, SimpleNamespace(kind="code", trusted=True, context={}), question="Shall I?")


def test_a_declined_errand_is_said_as_declined():
    _park()
    assert dc.resolve_confirm(False)["ok"] is False
    line = dc.confirm_line()
    assert "DESCARTADA" in line and "Super Mario" in line and "reinicio" in line, line


def test_asking_again_retires_the_old_no(monkeypatch):
    _park()
    dc.resolve_confirm(False)
    dc.remember_offer(GAME + " and a higher jump", context={"kind": "code"}, question="Shall I?")
    assert "DESCARTADA" not in dc.confirm_line()
    sent = []
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain", lambda req, context=None: sent.append(req) or 1)
    dc.resolve_confirm(True)                     # the newer question answered: the old «no» is still not the fact
    assert sent and "DESCARTADA" not in dc.confirm_line()


def test_a_declined_fact_ages_out():
    from nucleo.circuit import ledger
    _park()
    uid = dc.pending_confirm("2")["uid"]
    dc.resolve_confirm(False)
    ledger.store().task_patch(uid, finished_at=int(time.time() - dc._EXPIRED_MEMORY_S - 5))
    assert dc.confirm_line() == ""


def test_the_generator_timeout_is_said(monkeypatch):
    from widgets import generator
    from nucleo.agentes import code as _code
    from nucleo.workers.providers import generator as gs
    monkeypatch.setattr(generator, "generate_widget", lambda *a, **k: {"ok": False, "error": "the agent timed out"})
    monkeypatch.setattr(_code, "widget_action", lambda req: ("create", ""))
    b = gs.GeneratorBackend()
    b._task_id = "8"
    asyncio.run(b._drive(GAME))
    results = []
    while not b._q.empty():
        ev = b._q.get_nowait()
        if ev.type == "result":
            results.append(ev.data.get("summary"))
    assert results and "se le acabó el tiempo" in results[0], results
