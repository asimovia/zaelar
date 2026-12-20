"""Words that are not a yes close a one-step question of OURS, and the act it held goes back to the model (node 2.1898).

A consent question the manager's own act opened (an inline row: no worker stands behind it) had no reader for
anything but its two declared answers: «no, remove all of them» was neither, so the answer door left the question
open and its gate said it again — three times in a row, with nothing done. Whoever drives the act reads the answer
to its question, and on an inline row that is the manager's model: `task_say` now hands words that are not a proven
yes to the answer door as NOT CONFIRMED (`switchboard.act.deliver(proven="no")`, the path his plain «no» takes), the
row ends `cancelled`, and the receipt carries the act that did not run (`not_done`) and no question — the same turn
acts on what he said. Only a proven yes runs it: his declared answer, or his longer yes vouched by `is: yes`.

Structural, never the model's `is`. Only one-step acts: an errand's start, a matter, a notice, a worker's row and an
act that leaves keep their own readers. The screen's answer door is untouched: free text there is still undecided.

Disarm: `consent_ask.unconfirmed` → False → the question is said again and the row keeps waiting → red.
"""
from __future__ import annotations

import asyncio

import pytest

from memory import tasks_store as ts
from nucleo.circuit import asker
from nucleo.cli import worker_api, worker_api_answer
from nucleo.request import consent_ask
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (  # noqa: F401
    _lang, _say_to, door)
from tests.agent_headless.unit.switchboard.test_the_models_yes_is_never_his import _question

NOT_A_YES = {"es": ["no, quítalas todas", "sí, pero solo la de hoy", "¿cuál era esa?"],
             "en": ["no, remove all of them", "yes, but only today's", "which one was that?"]}
HELD = [("contactos", "delete_group", {"group": "Climbing"}), ("musica", "delete_playlist", {"name": "Road trip"}),
        ("agenda", "dedupe_meetings", {"title": "Gym"})]


@pytest.fixture
def real(door, monkeypatch):
    """The REAL answer door and re-run; only the card's own handler is a double, recording what ran."""
    ran = []

    async def _act(wid, action, payload, **_k):
        ran.append((wid, action))
        return {"ok": True}
    from nucleo.acts import data_ops
    monkeypatch.setattr(data_ops, "dispatch_and_report", _act)
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))
    return ran


def _held(wid: str, action: str, payload: dict) -> dict:
    p = _question(wid, action)
    art = asker.artefact(p["key"])
    asker.keep(p["key"], {**art, "retained": {**(art.get("retained") or {}), "payload": payload}})
    return p


@pytest.mark.parametrize("declared", [{}, {"is": "other"}, {"is": "yes"}])
@pytest.mark.parametrize("lang, i", [(lang, i) for lang in ("es", "en") for i in range(3)])
@pytest.mark.parametrize("wid, action, payload", HELD)
def test_his_words_close_it_unconfirmed_and_the_held_act_goes_back(real, monkeypatch, wid, action, payload, lang, i,
                                                                    declared):
    if i == 1 and declared.get("is") == "yes":
        pytest.skip("a longer yes the model vouches IS his yes (INI-042 H2): its own test holds it")
    _lang(monkeypatch, lang)
    seen = []
    monkeypatch.setattr(consent_ask, "vouched_taken", lambda a, s: seen.append(a))
    p = _held(wid, action, payload)
    r = _say_to(p, NOT_A_YES[lang][i], monkeypatch, **declared)
    assert real == [], "an act ran on words that were not his yes"
    assert ts.task_get(p["key"])["state"] == "cancelled" and asker.artefact(p["key"])["decision"] == "no"
    assert r.status == "ok" and (r.data["answered"], r.data["done"]) == ("no", "cancelled"), r.data
    assert r.data["not_done"] == {"widget": wid, "action": action, "payload": payload}, "the model is told what did not run"
    assert not {"asked", "says", "ask_id", "answers"} & set(r.data), "the question came back: the model would say it again"
    assert seen == [], "counted as a yes the model vouched"


@pytest.mark.parametrize("lang, yes", [("es", "Sí."), ("en", "Yes.")])
def test_his_declared_yes_still_runs_it(real, monkeypatch, lang, yes):
    _lang(monkeypatch, lang)
    wid, action, payload = HELD[0]
    r = _say_to(_held(wid, action, payload), yes, monkeypatch)
    assert real == [(wid, action)] and r.data["answered"] == "yes" and "not_done" not in r.data, r.data


def test_a_cards_delete_is_closed_the_same_way(real, monkeypatch):
    """The acts that are not a card's data-op (`consent_ask.ACTS`): the same rule, and its door never runs."""
    deleted = []

    async def _delete(ret):
        deleted.append(ret)
        return {"ok": True}
    monkeypatch.setitem(consent_ask.ACTS, "delete", _delete)
    row, ask = consent_ask.ask_consent("trips", "delete", None, "Shall I delete the widget Trips?", kind="delete",
                                       retained={"widget": "trips"})
    from nucleo.switchboard import board
    from tests.agent_headless.unit.heard import heard
    heard(ask)
    p = {"key": row, "dispatch": "", "title": "delete", "state": board.WAITING, "question": "Shall I delete the widget Trips?",
         "ask_id": ask, "since": 1}
    r = _say_to(p, "no, hide it instead", monkeypatch)
    assert deleted == [] and ts.task_get(row)["state"] == "cancelled"
    assert r.status == "ok" and r.data["not_done"]["kind"] == "delete" and "asked" not in r.data, r.data


@pytest.mark.parametrize("art", [
    {"inline": True, "consent": "ask_consent", "retained": {"kind": "start"}},          # an errand parked on his yes
    {"inline": True, "consent": "ask_consent", "retained": {"kind": "matter"}},
    {"inline": True, "consent": "ask_consent", "retained": {"kind": "notice"}},
    {"consent": "ask_consent", "retained": {"action": "widget_data"}},                   # a worker's held act
    {"inline": True, "retained": {"widget": "contactos", "action": "call", "slot": "who"}},   # a «which one?»
    {"inline": True, "consent": "ask_consent", "retained": {"widget": "mensajeria", "action": "send_to"}},   # it leaves
])
def test_only_a_one_step_act_of_ours_is_closed_by_it(art):
    """Disarm: the `kind` filter dropped → a detail said to a parked errand cancels the errand → red."""
    assert consent_ask.unconfirmed(art, "for four people, not two") is False
    assert consent_ask.unconfirmed({"inline": True, "consent": "ask_consent", "retained": {"widget": "contactos",
                                    "action": "delete_group"}}, "for four people, not two") is True


def test_a_parked_errand_still_keeps_his_detail(real, monkeypatch):
    from nucleo.dispatch import confirm
    from nucleo.switchboard import board
    kept = []
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: kept.append(("door", k)) and False)
    monkeypatch.setattr(asker, "artefact", lambda uid: {"task_id": "t7", "ask_id": "ask-3", "inline": True, "consent": "ask_consent",
                                                        "retained": {"kind": "start"}})
    monkeypatch.setattr(confirm, "absorb_refinement", lambda tid, text, **kw: kept.append((tid, text)) or True)
    p = {"key": "b0-3", "dispatch": "", "title": "book the table", "state": board.WAITING, "question": "Shall I?",
         "ask_id": "ask-3", "since": 1}
    r = _say_to(p, "for four people, not two", monkeypatch, reads="changes")     # a detail changes what it does
    assert kept[0][0] == "door" and "choice" not in kept[0][1], "his detail was handed over as a no"
    assert kept[1] == ("t7", "for four people, not two") and "not_done" not in r.data


def test_the_screens_answer_door_is_untouched(real):
    """Free text at the answer door itself (the screen's path, `answer_task`) is still no decision: the row waits."""
    p = _held(*HELD[0])
    assert worker_api_answer.refusal(p["ask_id"], "no, remove all of them") == worker_api_answer.UNDECIDED
    assert asyncio.run(worker_api.answer_task(p["key"], p["ask_id"], "no, remove all of them")) is False
    assert ts.task_get(p["key"])["state"] == "waiting" and real == []


@pytest.mark.parametrize("reads", ["answers", "changes"])
def test_among_several_the_unconfirmed_one_is_named_never_covered(real, monkeypatch, reads):
    """«all»: a row closed unconfirmed is `not_taken` with its act, and the cover never speaks for it."""
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.switchboard import board
    a, b = _held(*HELD[0]), _held(*HELD[1])
    monkeypatch.setattr(board, "open_processes", lambda: [a, b])
    monkeypatch.setitem(routing._last, "said", "no, leave both")
    r = acts_tasks._say({"task": "all", "reads": reads})
    assert bool(r.data.get("declined")) is (reads == "answers")
    assert real == [] and r.status == "failed" and "says" not in r.data, r.data
    assert [n["not_done"]["action"] for n in r.data["not_taken"]] == [HELD[0][1], HELD[1][1]]


@pytest.mark.parametrize("reads,declined", [("answers", True), ("changes", False), ("neither", False)])
def test_only_a_negative_answer_closes_the_turn_to_substitutes(real, monkeypatch, reads, declined):
    result = _say_to(_held(*HELD[1]), "w_reply", monkeypatch, reads=reads)
    assert real == [] and result.data["answered"] == "no"
    assert bool(result.data.get("declined")) is declined
