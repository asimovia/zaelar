"""His words that continue a live row reach THAT row, by the identity the model names — never a second row (INI-090 S2).

Class: his words that continue a live row had no door that carried the row's identity. A restatement, an insistence or
a change of an open task could only become a new row (`start_task`); a change said to a parked START was refused
by the answer door (`undecided`), so the old row stayed beside the new one and its question was said again. Measured on
a cloud session: three workers for one order, and the same question asked after he had answered it.

Now the model names the row: `start_task{amends: #n or a question key from OPEN}` hands his words to that row by its
existing doors (a running worker's next words, a queued row's note, a waiting question's answer door), and opens
nothing; an ended row answers how it ended and names `reopen_task`; an unknown id gives OPEN back. A parked START
takes words that change it (`task_say{reads: changes}`, or `amends`) as its new order ON ITS OWN ROW: its start is
judged again by the start door's class (`errand.asks_first`) — it starts, or asks ONCE with the new wording — and the
old question is closed as superseded, never said again. Without `amends`, `start_task` opens a new row as before:
nothing is folded by his words (D: «flights to Rome» then «and a hotel in Rome» are two rows).

Spanish and English, with variants of the order (a price watch, a table, a hotel, a flight). Each test names its disarm.
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager

import pytest

from memory import tasks_store as ts
from nucleo import circuit, queue
from nucleo.circuit import asker
from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.conversation_host import acts_tasks, routing
from nucleo.request import consent_ask

ANSWERS = {"es": ["Sí", "No"], "en": ["Yes", "No"]}
#: (the offer's request, our question, his words that change it) — the order varies, the identity carries it
OFFERS = {
    "es": [("dime el precio del bitcoin cada dos minutos", "¿Lo monto con un proveedor que pide crear una cuenta?",
            "no, sin cuenta: hazlo tú con el navegador"),
           ("búscame hotel en Sevilla para el viernes", "¿Lo busco en Booking, que pide registrarte?",
            "no, mira directamente en la web del hotel")],
    "en": [("book me a table for two at the bistro tonight", "Shall I use the booking service? It needs an account",
            "no account, do it yourself in the browser"),
           ("find me a flight to Rome on Friday", "Shall I search with the airline app? It needs you to sign up",
            "no, just use the airline's website")],
}
CASES = [(lang, i) for lang in sorted(OFFERS) for i in range(len(OFFERS[lang]))]
INSIST = {"es": "ya te lo he dicho, hazlo", "en": "I already told you, go"}


@pytest.fixture
def launched(monkeypatch, tmp_path):
    """A store of its own; the errand door records what it launched; the answer door is the REAL one, run in place."""
    from memory import db as memdb
    from memory import embeddings as mememb
    from nucleo import dispatch
    from nucleo.circuit import asked_last
    from nucleo.request import asked
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    mememb.reset(), memdb.reset_db(), memdb.get_db()
    worker_api._ACTS.clear()
    asked_last.reset()
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    got: list = []
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain",
                        lambda req, context=None: got.append((req, dict(context or {}))) or 1)
    monkeypatch.setattr(asked, "read", lambda said, tool: asked.REQUESTED)
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, wait=0.0, changes=False, observed=None:
                        asyncio.run(worker_api.answer(a, t, choice=choice, changes=changes, addressed=True, observed=observed)))
    monkeypatch.setattr(dispatch, "_SESSIONS", {}, raising=False)
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", lambda *a, **k: 1)
    yield got
    worker_api._ACTS.clear()
    memdb.reset_db(), mememb.reset()


def _said(monkeypatch, words: str) -> None:
    monkeypatch.setattr(routing, "said", lambda: words)


def _lang(monkeypatch, lang: str) -> None:
    monkeypatch.setattr(consent_ask, "yes_no", lambda: list(ANSWERS[lang]))


def _offer(monkeypatch, lang: str, i: int) -> tuple[str, str, str]:
    """A START parked on its question, on its row: (row key, ask_id, his words that change it). It is parked through
    the one start parking there is (`confirm.require_consent`; INI-098 N2 retired the offer) — what parked it is not
    under test, only that his change to a parked start lands on its row."""
    from nucleo.dispatch import confirm
    request, question, change = OFFERS[lang][i]
    _said(monkeypatch, request)
    ask_id = confirm.require_consent(request, context={"kind": "web", "origin": "conversation"}, question=question)
    assert ask_id
    key = next(a["task_id"] for a in worker_api.open_asks() if a["ask_id"] == ask_id)
    return key, ask_id, change


def _asks_on(key: str) -> list[str]:
    return [a["ask_id"] for a in worker_api.open_asks() if a["task_id"] == key]


def _worker_row(title: str, *, started: bool) -> tuple[str, int]:
    tid = queue.add("worker", title, goal=title)
    if started:
        queue.signal(tid, "start", by="pulse")
    return tid, ts.task_get(tid)["num"]


# ── U1 · U2: a live row takes his words; nothing new opens ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("lang", sorted(INSIST))
def test_u1_a_running_row_named_by_amends_gets_his_words_and_no_second_row(launched, monkeypatch, lang):
    """Disarm: `amends` ignored → `escalate_to_slowbrain` opens a second row → red."""
    from nucleo import dispatch
    from nucleo.switchboard import board
    tid, n = _worker_row("w_the price every two minutes", started=True)
    monkeypatch.setattr(board, "open_processes", lambda: [{"key": tid, "dispatch": "9", "title": "w_price",
                                                          "state": board.RUNNING, "question": "", "ask_id": "",
                                                          "since": 1}])
    relayed = []
    monkeypatch.setattr(dispatch, "relay_his_words", lambda key, text, *, expected: relayed.append((key, text, expected)) or True)
    _said(monkeypatch, INSIST[lang])
    got = acts_tasks._start({"request": INSIST[lang], "amends": f"#{n}"})
    assert launched == [], "a second row was opened for words that continue #n"
    assert relayed == [("9", INSIST[lang], tid)] and got.status == "ok", got.data


@pytest.mark.parametrize("lang", sorted(INSIST))
def test_u2_a_queued_row_not_started_gets_his_words_noted_on_it(launched, monkeypatch, lang):
    """Disarm: `amends` ignored → a second row → red."""
    from nucleo import dispatch
    from nucleo.switchboard import board
    tid, n = _worker_row("w_a table for two tonight", started=False)
    monkeypatch.setattr(board, "open_processes", lambda: [])
    noted = []
    monkeypatch.setattr(dispatch, "relay_his_words", lambda key, text: noted.append((key, text)) or True)
    _said(monkeypatch, INSIST[lang])
    got = acts_tasks._start({"request": INSIST[lang], "amends": str(n)})
    assert launched == [] and noted == [(tid, INSIST[lang])], (launched, noted)
    assert got.status == "ok" and got.data.get("noted") is True and got.data["task"] == f"#{n}", got.data


# ── U3 · U4: a parked start offer takes his change as its new order, on its own row ────────────────────────────────
@contextmanager
def _edit(key, old, change, *, fault=None):
    """Supply the assessment for this invocation only. The real answer door checks its identity."""
    from conversation.manager import before_model as bm
    art = asker.artefact(key)
    assert art["ask_id"] == old
    proof = bm.Answer(ask_id=old, gen=art["gen"], words=change, reading="changes", judge="edit")
    if fault:
        proof = proof._replace(**{fault: "unrelated"})
    scope = bm.observation.set({"words": change})
    token = bm.answer.set(proof)
    try:
        yield
    finally:
        bm.answer.reset(token)
        bm.observation.reset(scope)


@pytest.mark.parametrize("lang", sorted(OFFERS))
@pytest.mark.parametrize("fault", ["gen", "ask_id", "words"])
def test_missing_or_mismatched_evidence_keeps_the_original_question(launched, monkeypatch, lang, fault):
    _lang(monkeypatch, lang)
    key, old, change = _offer(monkeypatch, lang, 0)
    _said(monkeypatch, change)
    args = {"request": change, "amends": key, "kind": "web"}
    missing = acts_tasks._start(args)
    with _edit(key, old, change, fault=fault):
        stale = acts_tasks._start(args)
    for result in (missing, stale):
        assert result.status == "failed" and result.data["reason"] == "uncertain_answer"
    assert not launched and _asks_on(key) == [old]


def _started_on_its_row(launched, key: str, old: str, change: str) -> None:
    (req, ctx), = launched
    assert ctx.get("task_uid") == key, "the order started on ANOTHER row than the offer's"
    assert change in req and ctx.get("offered") is True and not ctx.get("confirmed"), (req, ctx)
    assert _asks_on(key) == [], "the offer's question is still open"
    art = asker.artefact(key)
    assert art.get("ask_id") == old and art.get("state") == "answered" and art.get("decision") == "changed", art


@pytest.mark.parametrize("lang, i", CASES)
def test_u3_amends_a_parked_offer_starts_the_same_row_and_its_question_closes(launched, monkeypatch, lang, i):
    """Disarm: the answer door keeps `undecided` for a change → nothing starts and the question is said again → red."""
    _lang(monkeypatch, lang)
    key, old, change = _offer(monkeypatch, lang, i)
    _said(monkeypatch, change)
    with _edit(key, old, change):
        got = acts_tasks._start({"request": change, "amends": key, "kind": "web"})
    assert got.status == "ok" and "asked" not in got.data and got.data.get("done") == "started", got.data
    _started_on_its_row(launched, key, old, change)


@pytest.mark.parametrize("lang, i", CASES)
def test_u4_task_say_that_changes_a_parked_offer_does_the_same(launched, monkeypatch, lang, i):
    """Disarm: as U3 — the question comes back (`asked`) and the row keeps waiting → red."""
    _lang(monkeypatch, lang)
    key, old, change = _offer(monkeypatch, lang, i)
    _said(monkeypatch, change)
    with _edit(key, old, change):
        got = acts_tasks._say({"task": key, "reads": "changes"})
    assert got.status == "ok" and "asked" not in got.data, got.data
    _started_on_its_row(launched, key, old, change)


@pytest.mark.parametrize("lang, i", CASES)
def test_u5_a_change_whose_class_asks_first_is_asked_once_on_the_same_row(launched, monkeypatch, lang, i):
    """The new order moves money: the SAME row asks once, with the new wording; his yes starts it once, confirmed.
    Disarm: a second question row (or the old question left open beside the new one) → red."""
    _lang(monkeypatch, lang)
    key, old, change = _offer(monkeypatch, lang, i)
    _said(monkeypatch, change)
    with _edit(key, old, change):
        got = acts_tasks._start({"request": change, "amends": key, "class": "moves_money"})
    assert launched == [] and got.data.get("asked") and got.data.get("says") == "door", got.data
    assert got.data["ask_id"] != old and got.data["asked"] != OFFERS[lang][i][1], "the old question, said again"
    assert _asks_on(key) == [got.data["ask_id"]], "one question on the row: the old one is superseded"
    assert [a for a in worker_api.open_asks() if a["ask_id"] == old] == []
    _said(monkeypatch, ANSWERS[lang][0])
    assert asyncio.run(worker_api.answer(got.data["ask_id"], ANSWERS[lang][0], choice=0))
    (req, ctx), = launched
    assert ctx.get("task_uid") == key and ctx.get("confirmed") is True and change in req, (req, ctx)


# ── U6 · U7: an ended row and an unknown id open nothing ────────────────────────────────────────────────────────────
def test_u6_amends_an_ended_row_answers_how_it_ended_and_names_reopen(launched, monkeypatch):
    """Disarm: an ended row treated as live → a silent new row → red."""
    tid, n = _worker_row("w_ski boots under 300", started=True)
    circuit.settle(row=tid, state="done", outcome="five found")
    _said(monkeypatch, "otra vez, pero de menos de 200")
    got = acts_tasks._start({"request": "otra vez, pero de menos de 200", "amends": f"#{n}"})
    assert launched == [] and got.status == "failed", got.data
    assert got.data["relaunch"] == {"act": "reopen_task", "task": f"#{n}"} and got.data["delivered"] is False


@pytest.mark.parametrize("which", ["#99999", "zz-nope"])
def test_u7_amends_an_unknown_id_gives_open_back(launched, monkeypatch, which):
    """Disarm: an unknown id falls through to a new row → red."""
    _said(monkeypatch, "just do it already")
    got = acts_tasks._start({"request": "just do it already", "amends": which})
    assert launched == [] and got.status == "failed" and got.data["reason"] == "not_open", got.data
    assert got.data["asked_for"] == which and "open" in got.data


@pytest.mark.parametrize("spec, what, words", [
    ("every 2m", "Say the bitcoin price", "every five minutes instead"),
    ("cada 2m", "Di el precio del bitcoin", "mejor cada cinco minutos"),
    ("every 3h", "Water the plants", "until tonight only")])
def test_u6b_amends_a_scheduled_row_answers_by_its_number_and_names_task_change(launched, monkeypatch, spec, what,
                                                                                words):
    """A timed row rings on its clock and no worker reads words: his change goes to `task_change` by its #n.
    Disarm: the timed-row branch dropped → `not_open` («not open» for a row OPEN lists) → red."""
    from nucleo.circuit import later
    got = later.schedule("say", spec, say=what)
    assert got["ok"], got
    n = ts.task_get(got["task"])["num"]
    _said(monkeypatch, words)
    r = acts_tasks._start({"request": words, "amends": f"#{n}"})
    assert launched == [] and r.status == "failed" and r.data["delivered"] is False, r.data
    assert r.data["change"] == {"act": "task_change", "task": f"#{n}"} and r.data["task"] == f"#{n}", r.data
    later.stop(got["task"])


# ── U8: without `amends` nothing is folded by words ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("first, second", [("busca vuelos a Roma", "y un hotel en Roma"),
                                           ("look for flights to Rome", "and a hotel in Rome")])
def test_u8_a_new_order_near_an_open_one_is_a_new_row(launched, monkeypatch, first, second):
    """Disarm: a fold by word overlap → one row → red."""
    _worker_row(f"w_{first}", started=True)
    _said(monkeypatch, second)
    got = acts_tasks._start({"request": second})
    assert got.status == "ok" and len(launched) == 1 and "task_uid" not in launched[0][1], got.data


# ── U9: a one-step act of ours is unchanged (INI-042 E1) ───────────────────────────────────────────────────────────
@pytest.mark.parametrize("lang, words", [("es", "no, quítalas todas"), ("en", "no, remove all of them")])
def test_u9_a_change_to_a_cards_one_step_consent_still_comes_back_not_done(launched, monkeypatch, lang, words):
    """Only an errand START takes a change as its new order. Disarm: a card's act treated as an offer → red."""
    from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import \
        _say_to
    from tests.agent_headless.unit.switchboard.test_the_models_yes_is_never_his import _question
    ran = []

    async def _act(wid, action, payload, **_k):
        ran.append((wid, action))
        return {"ok": True}
    monkeypatch.setattr("nucleo.acts.data_ops.dispatch_and_report", _act)
    _lang(monkeypatch, lang)
    p = _question("contactos", "delete_group")
    r = _say_to(p, words, monkeypatch, reads="changes")
    assert ran == [] and launched == [] and r.data.get("not_done"), r.data
    assert ts.task_get(p["key"])["state"] == "cancelled"
