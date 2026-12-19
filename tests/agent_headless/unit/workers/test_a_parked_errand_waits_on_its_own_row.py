"""A parked errand waits on its OWN row through the one asker (V2-857 P0-1, architecture audit 2026-11-05).

The three start gates (an irreversible act, a card of his to build, a line that was not a request) used to FORGET the
row (`ledger.withdrawn` → `task_forget`) and keep the question only in this process: «pay the bill» → asked → a
restart → his «yes» went to nothing, and «how is it going?» found no task. Now the question is durable on the row
(`dispatch.confirm._ask` → `circuit.asker`), the yes relaunches the same request ON THAT ROW, and whichever
reader takes the answer — the in-memory gate or the bound durable ask — the errand starts once.
"""
from __future__ import annotations

from types import SimpleNamespace

import asyncio
import pytest

from nucleo.request import inline_ask
from tests.agent_headless.unit import heard

from nucleo.dispatch import confirm as dc
from tests.agent_headless.unit.asked_row import seed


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
def gate(monkeypatch):
    from nucleo.acts import errand
    from nucleo import circuit
    from nucleo.circuit import asker, ledger
    from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
    from nucleo.cli import worker_api_answer
    asked, launched, settled = [], [], []
    monkeypatch.setattr(asker, "ask", lambda uid, entry, bus_id="": asked.append((uid, entry)) or seed(uid, entry)["ask_id"])
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None: launched.append((req, context)) or 1)
    monkeypatch.setattr(circuit, "settle", lambda **k: settled.append(k))
    monkeypatch.setattr(ledger, "resumed", lambda uid: None)
    monkeypatch.setattr(worker_api_answer, "_says_yes", lambda q, t: t.lower().startswith(("sí", "si", "yes")))
    task = SimpleNamespace(kind="generic", trusted=True, context={"trace": "T1", "errand_class": "moves_money"})
    rec = SimpleNamespace(uid="row-1", task_id="k1")

    def park() -> str:                 # the gate parks on the record's row (`confirm.park` hands it its uid)
        return dc.remember_confirm("k1", "pay the electricity bill", task, uid=rec.uid)
    yield SimpleNamespace(rec=rec, park=park, asked=asked, launched=launched, settled=settled)
def test_the_question_is_durable_on_its_row(gate):
    ask_id = gate.park()
    (uid, entry), = gate.asked
    assert uid == "row-1" and ask_id == entry["ask_id"] and entry["said"] is True
    assert entry["retained"]["kind"] == "start" and entry["retained"]["pending"]["request"] == "pay the electricity bill"


def test_his_yes_relaunches_the_same_request_on_that_row(gate):
    yes = __import__("nucleo.request.consent_ask", fromlist=["x"]).yes_no()[0]                  # his declared yes (V2-878 §4b)
    gate.park()
    _uid, entry = gate.asked[0]
    heard.told(entry["ask_id"])
    heard.he_speaks()
    assert asyncio.run(inline_ask.rerun("row-1", entry, yes))["ok"] is True
    (req, ctx), = gate.launched
    assert req == "pay the electricity bill" and ctx["confirmed"] is True and ctx["task_uid"] == "row-1"


def test_after_a_restart_the_row_alone_relaunches_it(gate):
    gate.park()
    _uid, entry = gate.asked[0]
    assert asyncio.run(inline_ask.rerun("row-1", entry, "", choice=0))["ok"] is True
    assert gate.launched and gate.launched[0][1]["task_uid"] == "row-1"


def test_a_no_ends_the_row_and_starts_nothing(gate):
    gate.park()
    _uid, entry = gate.asked[0]
    heard.told(entry["ask_id"])
    heard.he_speaks()
    assert asyncio.run(inline_ask.rerun("row-1", entry, __import__("nucleo.request.consent_ask", fromlist=["x"]).yes_no()[1]))["ok"] is False
    assert not gate.launched and gate.settled[0]["state"] == "cancelled"


def test_two_readers_of_the_yes_start_it_once(gate):
    gate.park()
    _uid, entry = gate.asked[0]
    _answer(True, "k1")                                 # the task gate took it first
    asyncio.run(inline_ask.rerun("row-1", entry, "", choice=0))                   # …and the bound durable ask arrives
    assert len(gate.launched) == 1


def test_the_gates_no_longer_forget_the_row():
    import inspect
    from nucleo.dispatch import session
    src = inspect.getsource(session) + inspect.getsource(dc.unlicensed_gate)
    # the three start gates park through ONE door (`confirm.park`), which puts the question on its row BEFORE it is said
    assert '_task_row("withdrawn"' not in src and src.count("park(key, rec, lambda uid:") == 3
    park = inspect.getsource(dc.park)
    assert park.index("remember(") < park.index("_deliver_confirm(rec)"), "said before it was on its row"

