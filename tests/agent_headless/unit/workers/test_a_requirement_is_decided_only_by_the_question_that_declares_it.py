"""INI-083 F1: a central requirement that is impossible today is decided only by HIS YES to the question that declares
it (`ask --decides <requirement id>`), matched by identity — never any answered question of the row.

After N6 the install door took any answered question of the row as the decision: one about something else (the
colour), or his no to the substitute. Now the worker's question names the requirement it decides; it takes one of its
two declared answers (`decision`, the same reader as a consent question); the row's record keeps what it decided and
a declared no (`asker.keep`); and the door (`acceptance.unfit`) requires that id and refuses a no. None of his words
are read by the door.

Varied: ES and EN; his yes (installs), his no (refused), an answered question that decides nothing or another
requirement (refused), a yes with a condition (no declared answer: the question stays open). Disarm: the door taking
any answered question -> the other-question and no cases red.
"""
from __future__ import annotations

import asyncio
import json
import os
import time

import pytest

from memory import db as memdb
from memory import tasks_store as ts
from nucleo.circuit import asker
from widgets import acceptance

LIVE = {"id": "live-traffic", "what": "live traffic on the route", "fit": "impossible", "central": True,
        "by": "said request"}


@pytest.fixture
def row(tmp_path, monkeypatch):
    from i18n import langs
    from nucleo.circuit import asked_last
    from nucleo.cli import worker_api_asks
    from nucleo.workers.session import SessionRecord
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    monkeypatch.setattr(asked_last, "last", lambda ask_id, **_: True)   # the question is the last one asked
    ts.task_put({"id": "w-1", "title": "a route widget", "goal": "a route widget", "state": "running",
                 "created_at": int(time.time())})

    def ask(lang: str, question: str, decides: str = "") -> str:
        monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
        rec = SessionRecord(task_id="9", goal="x", kind="code", uid="w-1")
        opts = __import__("nucleo.request.consent_ask", fromlist=["x"]).yes_no() if decides else None
        return worker_api_asks._register_ask(rec, question, options=opts, decides=decides)
    return ask


def _answers(ask_id: str, text: str) -> bool:
    from nucleo.cli import worker_api_answer
    return asyncio.run(worker_api_answer.answer(ask_id, text, resume=False))


def _unfit(tmp_path, decided: str) -> str:
    folder = str(tmp_path / "draft")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, acceptance.REQUIREMENTS), "w", encoding="utf-8") as fh:
        json.dump({"requirements": [{**LIVE, "decided": decided}]}, fh)
    return acceptance.unfit(folder, asker.answered("w-1"))


LANGS = [("es", "¿Te vale el horario en vez del tráfico en directo?", "Sí", "No", "Sí, pero solo los lunes"),
         ("en", "Will the timetable do instead of live traffic?", "Yes", "No", "Yes, but only on Mondays")]


@pytest.mark.parametrize("lang, question, yes, no, but", LANGS)
def test_his_yes_to_the_question_that_decides_it_installs_and_his_no_does_not(tmp_path, row, lang, question, yes, no, but):
    said_yes = row(lang, question, decides=LIVE["id"])
    assert _answers(said_yes, yes) and _unfit(tmp_path, said_yes) == ""
    said_no = row(lang, question + " ", decides=LIVE["id"])
    assert _answers(said_no, no)
    assert asker.answered("w-1")[said_no]["declined"] is True
    assert "central and impossible" in _unfit(tmp_path, said_no)


@pytest.mark.parametrize("lang, question, yes, no, but", LANGS)
def test_an_answered_question_that_decides_something_else_decides_nothing(tmp_path, row, lang, question, yes, no, but):
    colour = row(lang, "blue?")                                  # a question of the worker's own: decides nothing
    assert _answers(colour, yes) and "central and impossible" in _unfit(tmp_path, colour)
    other = row(lang, question, decides="map")                   # his yes, to another requirement
    assert _answers(other, yes) and "central and impossible" in _unfit(tmp_path, other)


@pytest.mark.parametrize("lang, question, yes, no, but", LANGS)
def test_a_yes_with_a_condition_is_no_declared_answer(tmp_path, row, lang, question, yes, no, but):
    asked = row(lang, question, decides=LIVE["id"])
    assert not _answers(asked, but)                              # the question stays open; whoever asked reads it
    assert asked not in asker.answered("w-1") and "central and impossible" in _unfit(tmp_path, asked)
