"""Deleting or restoring a card, connecting a cluster or a held cluster send waits on a ROW (V2-857 phase 3, the
operator's decision 2026-11-06: «sí, tarea con fila»).

These four used to wait in this process's memory (`widgets.confirm._PENDING`) and their yes was read by a word list
before the brief: a restart or a barge-in lost the question. Now each is asked through the one asker
(`consent_ask.ask_consent(kind=)`), and his yes — the brief's pick `#0`, the card's button, or his words — runs the
same door the in-memory resolver ran (`consent_ask.ACTS`), once; a no ends the row.
"""
from __future__ import annotations

import asyncio
import inspect

import pytest

from nucleo.request import consent_ask, inline_ask


@pytest.fixture
def doors(monkeypatch):
    from nucleo import circuit
    from nucleo.circuit import ledger
    from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
    from nucleo.cli import worker_api_answer
    from widgets import lifecycle
    ran, settled = [], []

    async def _del(wid, src="system"):
        ran.append(("delete", wid)); return {"ok": True}

    async def _res(wid, src="system"):
        ran.append(("restore", wid)); return {"ok": True}
    monkeypatch.setattr(lifecycle, "delete_widget", _del)
    monkeypatch.setattr(lifecycle, "restore_widget", _res)
    monkeypatch.setattr(circuit, "settle", lambda **k: settled.append(k))
    monkeypatch.setattr(ledger, "resumed", lambda uid: None)
    monkeypatch.setattr(worker_api_answer, "_says_yes", lambda q, t: t.lower().startswith(("sí", "si", "yes", "vale")))
    return ran, settled


def _entry(kind, wid="agenda", n=1):
    from tests.agent_headless.unit.asked_row import seed
    import time
    from nucleo.circuit import asked_last
    asked_last.reset()
    now = time.monotonic()
    asked_last.ours(now, now, True, f"r{n}-q")
    asked_last.began(time.time())
    return seed(f"r{n}", {"ask_id": f"r{n}-q", "question": "¿Seguro?", "inline": True, "consent": "ask_consent",
                          "retained": {"widget": wid, "action": kind, "payload": {}, "kind": kind, "op": {}}})


@pytest.mark.parametrize("kind", ["delete", "restore"])
def test_his_yes_runs_the_gesture_once(doors, kind):
    """His reply IS the row's declared yes (V2-878 §4b): a longer one is the brief's pick, never a word read here."""
    ran, settled = doors
    yes = consent_ask.yes_no()[0]
    e = _entry(kind)
    assert asyncio.run(inline_ask.rerun("r1", e, yes))["ok"] is True
    assert asyncio.run(inline_ask.rerun("r1", e, yes)) is None            # a second reader of the same yes: nothing
    assert ran == [(kind, "agenda")] and settled[-1]["state"] == "done"


def test_the_brief_pick_is_the_yes(doors):
    ran, _ = doors
    asyncio.run(inline_ask.rerun("r2", _entry("delete", n=2), "", choice=0))
    assert ran == [("delete", "agenda")]


def test_a_no_ends_the_row_and_runs_nothing(doors):
    ran, settled = doors
    assert asyncio.run(inline_ask.rerun("r3", _entry("delete", n=3), consent_ask.yes_no()[1]))["ok"] is False
    assert not ran and settled[-1]["state"] == "cancelled"


def test_disarmed_a_gesture_with_no_act_runs_nothing(doors, monkeypatch):
    ran, _ = doors
    monkeypatch.setattr(consent_ask, "ACTS", {})
    asyncio.run(inline_ask.rerun("r4", _entry("delete", n=4), "sí"))
    assert not ran


def test_the_browser_reads_no_yes_of_his_at_all():
    """The browser never waits for him or reads his answer: an act that needs his yes goes back to its worker
    (`widgets/navegador/click_gate`), and his answer is read where every answer is — on the task's row."""
    from widgets.navegador import click_gate
    from widgets.navegador.owner import browser_steps
    src = inspect.getsource(browser_steps) + inspect.getsource(click_gate)
    assert "says_yes(" not in src and "take_answer" not in src and "his_own_words(" in src


def test_a_textual_yes_cannot_resume_a_displaced_inline_question(doors):
    from nucleo.circuit import asker, ledger
    ran, settled = doors
    first = _entry("delete", n=31)
    _entry("restore", n=32)
    assert not asyncio.run(inline_ask.rerun("r31", first, consent_ask.yes_no()[0]))
    assert not ran and not settled
    for uid in ("r31", "r32"):
        assert ledger.get(uid)["state"] == "waiting"
        assert asker.artefact(uid)["state"] == "pending"
