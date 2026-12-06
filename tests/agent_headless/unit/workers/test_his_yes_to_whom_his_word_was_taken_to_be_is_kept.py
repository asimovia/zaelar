"""His yes to a question that SHOWED whom his word was taken to be makes it his word on her card (INI-084 E2, R3).

The class: after his «yes, Marta» nobody wrote his word, so «write to my sister» asked him every time; and the obedient
worker asked «is your sister Marta?» before the exit door asked again — two questions for one fact. Now one deduced
person goes straight to the exit door, whose question is led by one declared sentence, «I take «my sister» to be
«Marta Ruiz»» (`send_contact.shown`, marked on the task). His yes to THAT question makes the word lasting, through the
card's own `set_alias` (`directory.learn`: marked learned, its guards on), and the next task finds her by it.

Lasting only when all of it holds (the Advisor's A1–A5): the word is HIS on the task (`his_own_words`), not the
worker's; the question showed the binding (a yes to another question writes only the task's `said`); the word was one
person's (two sisters: never bound — his pick among them writes `said` on the task only). He sees it on her card and
removes it with the usual act; then the next task asks again.

Varied: ES and EN, a relation and a description, a message and an invitation.
Disarm: `_learns` without the `shown` mark, and «a yes to a question that did not show it» goes red.
"""
from __future__ import annotations

import pytest

from nucleo.request import send_contact
from nucleo.workers import exit_risk
from tests.agent_headless.unit.workers.test_a_deduced_recipient_is_asked_whatever_would_release_it import (  # noqa: F401
    ACTS, DEDUCED, _book, _leave, _remembers, world)


@pytest.fixture
def his(monkeypatch):
    """What HE said on each task (the commission and his answers), as `his_own_words` reads it."""
    said: dict[str, list[str]] = {}
    monkeypatch.setattr(exit_risk, "his_own_words", lambda uid, phrase: any(
        f" {' '.join(phrase.lower().split())} " in f" {' '.join(t.lower().split())} " for t in said.get(uid, [])))
    return said


def _aliases(cid: str) -> list[str]:
    from widgets import directory
    c = next((x for x in directory._contacts() if str(x.get("id")) == cid), {})
    return [str(a) for a in c.get("aliases") or []]


def _asked_and_yes(world, his, lang: str, n: int, wid: str, *, his_word: bool = True):
    word, says, name = DEDUCED[lang][n]
    cid = _book(name)
    _remembers(says, cid)
    rec = world.rec(f"e2-{lang}-{n}-{wid}")
    if his_word:
        his[rec.uid] = [f"{word} ok"]
    got = send_contact.find_contact(word)
    send_contact.keep(rec, got)
    ex = _leave(rec, wid, name)
    return rec, cid, word, name, got, ex


@pytest.mark.parametrize("wid", sorted(ACTS))
@pytest.mark.parametrize("lang", sorted(DEDUCED))
@pytest.mark.parametrize("n", [0, 1], ids=["relation", "description"])
def test_his_yes_to_the_question_that_showed_it_is_his_word_next_time(world, his, monkeypatch, lang, n, wid):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    rec, cid, word, name, got, ex = _asked_and_yes(world, his, lang, n, wid)
    assert "go on with her" in got["result"]["note"], "one deduced person: the worker does not ask (R3)"
    assert ex.verdict == "ask" and f"«{word}»" in ex.question and f"«{name}»" in ex.question, ex.question
    send_contact.said(rec, ex.on_yes)                       # his yes, on the retained path
    assert word in _aliases(cid)
    nxt = world.rec(f"e2-next-{lang}-{n}-{wid}")
    again = send_contact.find_contact(word)
    assert again["result"].get("match") == "one", again
    send_contact.keep(nxt, again)
    assert _leave(nxt, wid, name).verdict == "released", "his word: no question the next time"


def test_a_word_the_worker_chose_stays_on_the_task_only(world, his):
    rec, cid, word, name, _got, ex = _asked_and_yes(world, his, "es", 0, "mensajeria", his_word=False)
    send_contact.said(rec, ex.on_yes)
    assert _aliases(cid) == [] and send_contact.resolved(rec)[cid]["how"] == "said"     # A1


def test_a_yes_to_a_question_that_did_not_show_it_writes_nothing_lasting(world, his):
    word, says, name = DEDUCED["es"][0]
    cid = _book(name)
    _remembers(says, cid)
    rec = world.rec("e2-unshown")
    his[rec.uid] = [word]
    send_contact.keep(rec, send_contact.find_contact(word))
    act, payload = ACTS["mensajeria"]
    send_contact.said(rec, {"widget_id": "mensajeria", "action": act, "payload": payload(name)})   # never shown
    assert _aliases(cid) == [] and send_contact.resolved(rec)[cid]["how"] == "said"     # A2


def test_two_sisters_are_never_bound_and_his_pick_is_said_on_the_task(world, his):
    marta, laura = _book("Marta Ruiz"), _book("Laura Gil")
    _remembers("Marta es su hermana.", marta)
    _remembers("Laura es su hermana.", laura)
    rec = world.rec("e2-two")
    his[rec.uid] = ["mi hermana"]
    got = send_contact.find_contact("mi hermana")
    assert got["result"].get("match") == "deduced" and len(got["result"]["people"]) == 2, got
    assert "Ask him which" in got["result"]["note"]
    send_contact.keep(rec, got)
    send_contact.chose(rec.uid, "Laura Gil")                # his pick, an option as given (A3)
    assert send_contact.resolved(rec)[laura]["how"] == "said" and send_contact.resolved(rec)[marta]["how"] == "deduced"
    assert _leave(rec, "mensajeria", "Laura Gil").verdict == "released", "his pick: the door does not ask again"
    assert _aliases(laura) == [] and _aliases(marta) == []


def test_he_sees_it_on_her_card_and_removing_it_asks_again(world, his):
    from widgets.contactos import data as card
    rec, cid, word, name, _got, ex = _asked_and_yes(world, his, "en", 0, "mensajeria")
    send_contact.said(rec, ex.on_yes)
    row = card.apply_action("show_contact", {"contactId": cid})
    assert word in str(row), "on her card, as his word"
    card.apply_action("set_alias", {"contactId": cid, "alias": word, "remove": True})
    nxt = world.rec("e2-removed")
    again = send_contact.find_contact(word)
    send_contact.keep(nxt, again)
    assert again["result"].get("match") == "deduced" and _leave(nxt, "mensajeria", name).verdict == "ask"   # A5


def test_a_word_that_already_names_somebody_else_is_not_written(world, his):
    """The card's own guard (A4): one person per word."""
    from widgets.contactos import data as card
    other = _book("Clara Bas")
    card.apply_action("set_alias", {"contactId": other, "alias": "mi hermana"})
    word, says, name = DEDUCED["es"][0]
    cid = _book(name)
    _remembers(says, cid)
    from widgets import directory
    assert directory.learn(cid, word) == {} and _aliases(cid) == []


@pytest.mark.parametrize("heard, lasting", [("escríbele a mi hermana que llego tarde", True),
                                            ("escríbele que llego tarde", False)], ids=["his-word", "worker-word"])
def test_the_word_is_read_as_his_by_the_real_reader_over_his_task_row(world, heard, lasting):
    """Without the stand-in: `his_own_words` reads the task row the ledger keeps (the sentence that commissioned it),
    so a word he never said on that row is never made lasting, whatever the worker wrote."""
    import time
    from memory import tasks_store as ts
    word, says, name = DEDUCED["es"][0]
    cid = _book(name)
    _remembers(says, cid)
    rec = world.rec(f"e2-real-{lasting}")
    ts.task_put({"id": rec.uid, "title": heard[:60], "goal": heard, "state": "running", "created_at": int(time.time())})
    ts.task_patch(rec.uid, progress={"card": {"heard": heard}})
    assert exit_risk.his_own_words(rec.uid, word) is lasting
    got = send_contact.find_contact(word)
    send_contact.keep(rec, got)
    send_contact.said(rec, _leave(rec, "mensajeria", name).on_yes)
    assert (word in _aliases(cid)) is lasting
