"""His yes is written BEFORE its act runs, and a cut never runs it twice nor leaves it spent forever (V2-950 E1).

Two holes of the closed circle, found against the code: on a worker's row his «answered» lived only in this process's
memory while the act ran and was written after it — a cut in between left the question open and another yes ran the
act again; on a one-step (inline) row «answered» was written before the act ran — a cut left the row waiting on a spent
question the answer door refuses for ever (the deadline used to end it; without one it never would).

Now the answer door writes `approved` on the row before the act runs and `answered` with its result after. A cut while
it runs leaves a spent question: a second answer runs nothing. At boot the one reader that puts open questions back on
screen (`asker.reshow`) finds an `approved` question with no result and NEVER runs it by deduction: it asks it AGAIN as
a new question on the same row (its own `ask_id`), saying it could not be confirmed. The relay says it like any open
question; once the mouth has delivered it, his spoken «Sí» answers it and runs the act once; an answer bound to the old
question finds it closed (sandbox pass 10: under the old id its notice had been said already, so it was never voiced
again). A row that ends closes the question left open on it, and the boot never takes a one-step question for a
worker's task. ES and EN, each with its disarm.
"""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

from nucleo.circuit import asker, waits
from nucleo.cli import worker_api
from nucleo.cli import worker_api_answer as wa
from nucleo.conversation_host import mouth
from nucleo.switchboard import board
from tests.agent_headless.unit.heard import he_speaks
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (  # noqa: F401
    _held, _lang, _say_to, door)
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
    """A new process: nothing in memory, the rows as they were; the questions go back on screen. Its open question."""
    worker_api._ACTS.clear()
    __import__("nucleo.request.inline_ask", fromlist=["x"])._TAKEN.clear()
    asker.reshow([a for a in worker_api.open_asks() if a["task_id"] == uid], born=time.time() + 1)
    return next((a for a in worker_api.open_asks() if a["task_id"] == uid), {})


def _voiced_then_yes(monkeypatch, a: dict, lang: str):
    """The relay says the open question (the mouth notes it under its notice key), then his «Sí» in the next turn."""
    from nucleo.conversation_host import turns
    assert any(p["ask_id"] == a["ask_id"] and not p["said"] for p in worker_api.pending_asks()), "nothing to voice"
    monkeypatch.setattr(mouth, "trace_of", lambda order: "t-said")
    mouth._ours(time.monotonic(), True, f"ask:{a['ask_id']}", SimpleNamespace(text="q", request_id="r"))
    monkeypatch.setattr(turns, "current", lambda: "t-his-yes")
    he_speaks()                                                      # his «Sí» begins after it sounded (P3)
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))
    p = {"key": a["task_id"], "dispatch": "", "title": "q", "state": board.WAITING, "question": a["question"],
         "ask_id": a["ask_id"], "since": 1}
    return _say_to(p, f"{YES[lang]}.", monkeypatch, **{"is": "yes"})


# ── a worker's row ───────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("lang", sorted(TURNS))
def test_a_workers_yes_cut_while_it_runs_is_asked_again_by_voice_and_runs_once(door, monkeypatch, lang):
    _lang(monkeypatch, lang)
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    ran, states = [], []
    act = _cut_once(ran)

    async def _exec(action, payload, rec):
        states.append(asker.artefact("b0-7").get("state"))
        act(payload)
        return {"ok": True}
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    old = _held("b0-7")
    with pytest.raises(Cut):
        asyncio.run(wa.answer(old, YES[lang], choice=0))
    assert states == [waits.APPROVED], "his yes was not on the row when its act ran"
    worker_api._ACTS.clear()                                         # the memory of the dead process is gone
    assert asyncio.run(wa.answer(old, YES[lang], choice=0)) is False and len(ran) == 1, "a cut ran it twice"
    a = _boot("b0-7")
    assert a and a["ask_id"] != old and a["question"].startswith(UNCONFIRMED[lang]), a
    assert asyncio.run(wa.answer(old, YES[lang], choice=0)) is False, "an answer bound to the old question ran it"
    assert _voiced_then_yes(monkeypatch, a, lang).status == "ok" and len(ran) == 2, "his spoken yes runs it once"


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
    from nucleo.circuit import answer_claim                          # …and no durable claim of the answer (V2-979)
    monkeypatch.setattr(answer_claim, "claim", lambda uid, ask_id, **k: (True, {}))
    monkeypatch.setattr(answer_claim, "start", lambda uid, ask_id, act=None: "")
    ask_id = _held("b0-8")
    with pytest.raises(Cut):
        asyncio.run(wa.answer(ask_id, "Yes", choice=0))
    worker_api._ACTS.clear()
    asyncio.run(wa.answer(ask_id, "Yes", choice=0))
    assert len(ran) == 2, "the cut test cannot see an act run twice"


# ── a one-step (inline) row ──────────────────────────────────────────────────────────────────────────────────────
def _inline_cut(world, monkeypatch, lang: str):
    from nucleo.acts import data_ops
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
    return row, ask_id, ran, states


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_an_inline_yes_cut_while_it_runs_is_asked_again_by_voice_and_runs_once(world, monkeypatch, lang):
    _lang(monkeypatch, lang)
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    row, old, ran, states = _inline_cut(world, monkeypatch, lang)
    assert states == [waits.APPROVED]
    assert asyncio.run(wa.answer(old, TURNS[lang][2], choice=0)) is False and len(ran) == 1, "a cut ran it twice"
    a = _boot(row)
    assert a and a["ask_id"] != old and a["question"].startswith(UNCONFIRMED[lang]), a
    assert _voiced_then_yes(monkeypatch, a, lang).status == "ok" and len(ran) == 2, "his spoken yes runs it once"


def test_disarm_a_boot_that_does_not_ask_again_leaves_it_spent(world, monkeypatch):
    monkeypatch.setattr(waits, "again_if_cut", lambda a, art, born: a)   # the boot shows it again and changes nothing
    row, old, _ran, _states = _inline_cut(world, monkeypatch, "es")
    _boot(row)
    assert asyncio.run(wa.answer(old, TURNS["es"][2], choice=0)) is False, "the boot test cannot see a spent question"


def test_the_question_asked_again_is_a_notice_never_said_and_its_old_one_was(world, monkeypatch):
    """Sandbox pass 10: the notice ledger never says the same key twice. The old question's key had been said before
    the cut; the new one's is fresh, so the relay's line reaches him. Disarm: asked again under the old id."""
    from nucleo.pulse import notices
    row, old, _ran, _states = _inline_cut(world, monkeypatch, "es")
    notices._claim(f"ask:{old}", "ask", "zaelar", "¿…?", "", {"ask_id": old})       # said before the cut
    a = _boot(row)
    assert notices.by_key(f"ask:{a['ask_id']}") is None, "the question asked again would be dropped as a duplicate"
    assert notices.by_key(f"ask:{old}") is not None, "the disarm: under its old id it is a notice already said"


# ── the rows that end, and the boot's queue ──────────────────────────────────────────────────────────────────────
def test_a_row_that_ends_closes_the_question_left_open_on_it(world, monkeypatch):
    from nucleo import circuit
    row, _ask_id = _ask(world, "en")
    circuit.settle(row=row, state="cancelled", outcome="he stopped it")
    assert asker.artefact(row)["state"] == "closed"


def test_disarm_an_ending_nobody_hears_leaves_the_question_pending(world, monkeypatch):
    from nucleo import circuit
    monkeypatch.setattr(waits, "closed", lambda uid: None)
    row, _ask_id = _ask(world, "en")
    circuit.settle(row=row, state="cancelled", outcome="he stopped it")
    assert asker.artefact(row)["state"] != "closed", "the ending test cannot see a question left pending"


def test_the_boot_never_takes_a_one_step_question_for_a_worker_task(world, monkeypatch):
    from nucleo.queue import boot
    row, _ask_id = _ask(world, "en")
    assert row not in boot.adopted(), "a direct act waiting for his yes became «#1 · worker · pending»"
    monkeypatch.setattr(boot, "_INLINE", "no-such-kind")
    assert row in boot.adopted(), "the disarm: without the rule the boot adopts it as a worker task"


def test_a_queue_task_that_waits_takes_the_question_asked_again(world, monkeypatch):
    """A worker's task of the queue is still WAITING when it boots: the new question must replace the spent one on its
    row, or the open questions list the old id and nothing says the new one. Disarm: no `wait` from waiting."""
    from nucleo import queue
    tid = queue.add("worker", "Group Trip", goal="create a group", kind="generic", origin="voz")
    assert queue.signal(tid, "start", by="pulse") and queue.signal(tid, "wait", by="owner", waiting_for="user_answer",
                                                                     ask_id="q-old", ask="¿Lo creo?")
    assert asker.ask(tid, {"ask_id": "q-new", "corr_id": "q-new", "uid": tid, "question": "¿Lo creo ahora?"}) == "q-new"
    assert [a["ask_id"] for a in worker_api.open_asks() if a["task_id"] == tid] == ["q-new"]
    monkeypatch.setitem(queue.JUMPS[queue.WAITING], "wait", None)
    monkeypatch.delitem(queue.JUMPS[queue.WAITING], "wait")
    asker.ask(tid, {"ask_id": "q-3", "corr_id": "q-3", "uid": tid, "question": "¿Y ahora?"})
    assert [a["ask_id"] for a in worker_api.open_asks() if a["task_id"] == tid] != ["q-3"], "the disarm did not bite"
