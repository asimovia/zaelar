"""A question he was asked lives ONLY on its row (C6, CRIT-T4) — node 2.1830.

Two in-memory registries used to say whether a question was still open, each with a clock of its own: the task gate's
(`dispatch/confirm._PENDING_CONFIRM`, 300 s) and the card gate's (`widgets/confirm._PENDING`, 90 s), both indexes over
the one asker's rows with lifetimes different from the row's rule. Two places said whether a question was alive, and
what one of them held (what he added while it waited, the sheet, whether it was said) a restart lost.

Now every reader asks the ROW: whether the question is open, what it asks and what his yes relaunches. The class, in
three cases: the process forgets everything (its modules re-executed) and the question is still answered from the row,
with what he added; a row that moved on elsewhere is closed for every reader at once; and neither module keeps a
registry to come back (no module-level dict, list or set).

Disarm (seen red): `dispatch.confirm._write` keeps a field only in this process (`asker.keep` dropped) → what he
added is lost across the restart → `test_a_restart_forgets_nothing_the_row_holds` red.
"""
from __future__ import annotations

import asyncio
import importlib
from types import SimpleNamespace

import pytest

from nucleo.circuit import asker
from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.dispatch import confirm as dc
from widgets import confirm as wc

BILL = "pay the gas bill before Friday"


@pytest.fixture
def launched(monkeypatch):
    sent: list = []
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain",
                        lambda req, context=None: sent.append((req, dict(context or {}))) or 1)
    yield sent
    wc.reset()


def _restart() -> None:
    """The process forgets: both gate modules are executed again, so nothing they held in memory survives."""
    importlib.reload(dc)
    importlib.reload(wc)


def _park() -> str:
    task = SimpleNamespace(kind="generic", trusted=True, context={"trace": "T1"})
    ask_id = dc.remember_confirm("k1", BILL, task, uid=asker.open_row(BILL, kind="generic"))
    assert ask_id, "the question is not on a row"
    dc.absorb_refinement("k1", "from the joint account")
    assert wc.request("delete", "meteo", "Delete the weather card?", notify_ui=False) == "meteo"
    return ask_id


def test_a_restart_forgets_nothing_the_row_holds(launched):
    _park()
    _restart()
    p = dc.pending_confirm("k1")
    assert p and p["request"] == BILL and p["refinements"] == ["from the joint account"], p
    assert "PENDIENTE" in dc.confirm_line()
    assert "meteo" in wc.pending() and wc.pending()["meteo"]["action"] == "delete"
    assert dc.resolve_confirm(True, "k1")["ok"] is True
    (req, ctx), = launched
    assert BILL in req and "from the joint account" in req and ctx["confirmed"] is True


def test_a_row_that_moved_on_is_closed_for_every_reader(launched):
    ask_id = _park()
    a = next(x for x in worker_api.open_asks() if x["ask_id"] == ask_id)
    assert asyncio.run(worker_api.answer(ask_id, a["candidates"][1], choice=1))        # his «no», on the screen
    w = wc.pending()["meteo"]
    assert asyncio.run(worker_api.answer(w["ask_id"], "no", choice=1))
    assert dc.pending_confirm("k1") is None and dc.parked() == [] and "meteo" not in wc.pending()
    assert dc.resolve_confirm(True, "k1") is None and wc.resolve("meteo", True) is None
    assert "DESCARTADA" in dc.confirm_line()                  # his «no» is read off the row that ended
    assert not launched


@pytest.mark.parametrize("mod", [dc, wc], ids=["dispatch.confirm", "widgets.confirm"])
def test_no_gate_keeps_a_registry_of_questions(mod):
    held = sorted(n for n, v in vars(mod).items() if not n.startswith("__") and isinstance(v, (dict, list, set)))
    assert held == [], f"{mod.__name__} keeps questions beside their rows: {held}"
