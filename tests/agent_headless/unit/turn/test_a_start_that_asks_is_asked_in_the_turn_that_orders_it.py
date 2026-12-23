"""An errand whose class asks before it starts is asked IN THE TURN THAT ORDERS IT, and his yes says it is under way.

Measured with the real model (a made-up shop, 2026-12-03): «buy me the blue shirt» → `start_task` answered «started»
and the manager said a filler line; only then the dispatcher found the errand's class asks first, parked it and sent
its question as a separate notice, which was never said while that turn was in course. His first «yes» found no
question he had been told and was refused; after the second one the errand started and the turn, with nothing to say,
spoke the line of a lost answer.

Now the start door decides before launching (`acts_tasks._start` with `errand.asks_first`): the question is the
gate's line of that turn, tied to its row; his yes relaunches the errand `confirmed`, once; and what his yes did is said
as the fixed «under way» (`acts_widget.ran`, `routing.answered`). Spanish and English. The last test is the disarm.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.conversation_host import acts_tasks, acts_widget
from nucleo.request import consent_ask

ANSWERS = {"es": ["Sí", "No"], "en": ["Yes", "No"]}
ORDER = {"es": "entra en la tienda y cómprame la taza azul", "en": "go to the shop and buy me the blue mug"}
MONEY = {"request": "", "class": "moves_money"}


@pytest.fixture(params=sorted(ANSWERS))
def lang(request, monkeypatch):
    monkeypatch.setattr(consent_ask, "yes_no", lambda: list(ANSWERS[request.param]))
    return request.param


@pytest.fixture
def launched(monkeypatch):
    from nucleo.conversation_host import routing
    from nucleo.request import asked
    got: list = []
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain",
                        lambda req, context=None: got.append((req, context)) or 1)
    monkeypatch.setattr(asked, "read", lambda said, tool: asked.REQUESTED)      # his words ordered it: not an offer
    monkeypatch.setattr(routing, "said", lambda: "w_his order")           # a turn of his: a call with no words is none
    return got


def test_the_question_is_this_turns_line_and_his_yes_starts_it_once_confirmed(lang, launched):
    got = acts_tasks._start({**MONEY, "request": ORDER[lang]})
    assert got.status == "ok" and got.data["says"] == "door" and got.data["asked"], got.data
    assert launched == [], "nothing starts before his yes — and the turn never says it is on it"
    a = next(x for x in worker_api.open_asks() if x["ask_id"] == got.data["ask_id"])
    assert a["question"] == got.data["asked"], "the line said is the row's own question"
    assert asyncio.run(worker_api.answer(a["ask_id"], a["candidates"][0], choice=0))
    asyncio.run(worker_api.answer(a["ask_id"], a["candidates"][0], choice=0))        # a second yes on its way
    (req, ctx), = launched
    assert req == ORDER[lang] and ctx.get("confirmed") is True and not ctx.get("offered"), \
        "his yes to the start question is the yes its start gate reads: asked once, launched once"


def test_his_no_starts_nothing(lang, launched):
    got = acts_tasks._start({**MONEY, "request": ORDER[lang]})
    a = next(x for x in worker_api.open_asks() if x["ask_id"] == got.data["ask_id"])
    assert asyncio.run(worker_api.answer(a["ask_id"], a["candidates"][1], choice=1)) and launched == []


def test_an_errand_of_no_such_class_starts_as_before(launched):
    got = acts_tasks._start({"request": ORDER["en"]})
    assert got.status == "ok" and got.data.get("started") and len(launched) == 1


@pytest.mark.parametrize("answer", [0, 1], ids=["yes", "no"])
def test_a_bare_answer_of_his_starts_no_task(lang, launched, monkeypatch, answer):
    """Measured with the real model: his «yes» to a worker's payment question was handed to that task AND the manager
    started a twin errand for what the question mentioned next — whose start question the voice then said instead of
    the payment's. A bare yes or no is an answer: it belongs to the task it answers and commissions nothing."""
    from nucleo.conversation_host import routing
    monkeypatch.setattr(routing, "said", lambda: ANSWERS[lang][answer])
    from nucleo.switchboard import board
    monkeypatch.setattr(board, "open_processes", lambda: [{"key": "r1", "question": "Pay 22.90?"}])   # a task waits
    got = acts_tasks._start({**MONEY, "request": ORDER[lang]})
    assert got.status == "ok" and got.data.get("no_task") and launched == [] and "asked" not in got.data, got.data
    monkeypatch.setattr(board, "open_processes", lambda: [])                      # …none does: an offer we only SAID
    got = acts_tasks._start({"request": ORDER[lang]})                            # is answered by his yes, as before
    assert not got.data.get("no_task") and len(launched) == 1


def test_a_yes_that_started_the_errand_is_said_as_under_way(monkeypatch):
    """`ran` names it (`errand`), and the host that took his exact yes says the fixed acknowledgement for it
    (`routing.answered`), never an act's receipt worded over nothing."""
    import inspect

    from nucleo.circuit import asker
    from nucleo.conversation_host import routing
    asked = {"ask_id": "q1", "retained": {"kind": "start"}}
    monkeypatch.setattr(asker, "artefact", lambda key: {"ask_id": "q1", "decision": "yes", "result": {"ok": True, "row": key}})
    assert acts_widget.ran("row-1", asked, "yes") == {"answered": "yes", "done": "started", "errand": True}
    src = inspect.getsource(routing.answered)
    assert '.get("errand")' in src and "started" in src


def test_disarmed_without_the_door_it_starts_and_the_question_comes_late(launched, monkeypatch):
    from nucleo.acts import errand
    monkeypatch.setattr(errand, "asks_first", lambda cls, **kw: False)
    got = acts_tasks._start({**MONEY, "request": ORDER["en"]})
    assert got.data.get("started") and len(launched) == 1
