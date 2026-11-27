"""His yes is written BEFORE its act runs, and a cut never runs it twice nor leaves it spent forever (V2-950 E1).

Two holes of the closed circle, found against the code: on a worker's row his «answered» lived only in this process's
memory while the act ran and was written after it — a cut in between left the question open and another yes ran the
act again; on a one-step (inline) row «answered» was written before the act ran — a cut left the row waiting on a spent
question the answer door refuses for ever (the deadline used to end it; without one it never would).

Now the answer door writes `approved` on the row before the act runs and `answered` with its result after. A cut while
it runs leaves a spent question: a second answer runs nothing. At boot the one reader that puts open questions back on
screen (`asker.reshow`) finds an `approved` question with no result and NEVER runs it by deduction: it opens the same
question again, saying it could not be confirmed, and his next answer decides — once. ES and EN, each with its disarm.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from nucleo.circuit import asker, waits
from nucleo.cli import worker_api
from nucleo.cli import worker_api_answer as wa
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (  # noqa: F401
    _held, _lang, door)
from tests.agent_headless.unit.workers.test_an_irreversible_act_waits_for_his_yes_on_its_row import (  # noqa: F401
    TURNS, _ask, world)

UNCONFIRMED = {"es": "No he podido confirmar", "en": "I couldn't confirm"}
YES = {"es": "Sí", "en": "Yes"}


class Cut(BaseException):
    """The process dies while the act runs: nothing after this line of the answer door is written."""


def _cut_once(ran: list):
    """An act that records it started, and the first time dies with the process."""
    def _act(record):
        ran.append(record)
        if len(ran) == 1:
            raise Cut()
    return _act


def _boot(uid: str) -> dict:
    """A new process: nothing in memory, the rows as they were; the open questions go back on screen."""
    worker_api._ACTS.clear()
    __import__("nucleo.request.inline_ask", fromlist=["x"])._TAKEN.clear()
    asker.reshow([a for a in worker_api.open_asks() if a["task_id"] == uid], born=time.time() + 1)
    return asker.artefact(uid)


# ── a worker's row ───────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("lang", sorted(TURNS))
def test_a_workers_yes_cut_while_it_runs_is_spent_then_asked_again(door, monkeypatch, lang):
    _lang(monkeypatch, lang)
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    ran, states = [], []
    act = _cut_once(ran)

    async def _exec(action, payload, rec):
        states.append(asker.artefact("b0-7").get("state"))
        act(payload)
        return {"ok": True}
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    ask_id = _held("b0-7")
    with pytest.raises(Cut):
        asyncio.run(wa.answer(ask_id, YES[lang], choice=0))
    assert states == [waits.APPROVED], "his yes was not on the row when its act ran"
    worker_api._ACTS.clear()                                         # the memory of the dead process is gone
    assert asyncio.run(wa.answer(ask_id, YES[lang], choice=0)) is False and len(ran) == 1, "a cut ran it twice"
    art = _boot("b0-7")
    assert art["state"] == "pending" and art["question"].startswith(UNCONFIRMED[lang]), art.get("question")
    assert asyncio.run(wa.answer(ask_id, YES[lang], choice=0)) is True and len(ran) == 2, "asked again, his yes runs it"


def test_disarm_a_workers_yes_written_after_its_act_runs_twice(door, monkeypatch):
    _lang(monkeypatch, "en")
    ran = []
    act = _cut_once(ran)

    async def _exec(action, payload, rec):
        act(payload)
        return {"ok": True}
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    real = waits.mark                                                # the old order: nothing written before it runs
    monkeypatch.setattr(waits, "mark", lambda uid, e, state: None if state == waits.APPROVED else real(uid, e, state))
    ask_id = _held("b0-8")
    with pytest.raises(Cut):
        asyncio.run(wa.answer(ask_id, "Yes", choice=0))
    worker_api._ACTS.clear()
    asyncio.run(wa.answer(ask_id, "Yes", choice=0))
    assert len(ran) == 2, "the cut test cannot see an act run twice"


# ── a one-step (inline) row ──────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("lang", sorted(TURNS))
def test_an_inline_yes_cut_while_it_runs_is_never_left_spent(world, monkeypatch, lang):
    from nucleo.acts import data_ops
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    ran, states = [], []
    row, ask_id = _ask(world, lang)
    act = _cut_once(ran)

    async def _dispatch(wid, action, payload, **kw):
        states.append(asker.artefact(row).get("state"))
        act((wid, action))
        return {"ok": True}
    monkeypatch.setattr(data_ops, "dispatch_and_report", _dispatch)
    with pytest.raises(Cut):
        asyncio.run(wa.answer(ask_id, TURNS[lang][2], choice=0))
    assert states == [waits.APPROVED]
    assert asyncio.run(wa.answer(ask_id, TURNS[lang][2], choice=0)) is False and len(ran) == 1, "a cut ran it twice"
    art = _boot(row)
    assert art["state"] == "pending" and art["question"].startswith(UNCONFIRMED[lang]), art.get("question")
    assert any(a["ask_id"] == ask_id and a["question"].startswith(UNCONFIRMED[lang]) for a in worker_api.open_asks())
    assert asyncio.run(wa.answer(ask_id, TURNS[lang][2], choice=0)) is True and len(ran) == 2


def test_disarm_a_boot_that_does_not_ask_again_leaves_it_spent(world, monkeypatch):
    from nucleo.acts import data_ops
    ran = []
    row, ask_id = _ask(world, "es")
    act = _cut_once(ran)

    async def _dispatch(wid, action, payload, **kw):
        act((wid, action))
        return {"ok": True}
    monkeypatch.setattr(data_ops, "dispatch_and_report", _dispatch)
    monkeypatch.setattr(waits, "again_if_cut", lambda a, art, born: a)   # the boot shows it again and changes nothing
    with pytest.raises(Cut):
        asyncio.run(wa.answer(ask_id, TURNS["es"][2], choice=0))
    _boot(row)
    assert asyncio.run(wa.answer(ask_id, TURNS["es"][2], choice=0)) is False, "the boot test cannot see a spent question"
