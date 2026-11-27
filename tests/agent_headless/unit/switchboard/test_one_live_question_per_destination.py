"""One live question per destination (node 2.1889, V2-950 P7a, test 30).

The destination of an act is its card plus the value of the selector its manifest declares (`refs.id_field_for_action`),
compared on the payload already bound (`confirm_gate.bound`). A new act on a destination whose question is open and said
supersedes it: its row asks the new one (`asker.ask` → `ask_trace.superseded`), so ONE question stays open, his yes runs
only the new act, and a yes with the old id is refused (409). Another selector value is another destination.

Over every pair of `confirm` / `fans_out` actions of one card that declare the same selector, ES and EN.
"""
from __future__ import annotations

import asyncio

import pytest

from tests.agent_headless.unit.heard import heard

from nucleo.circuit import asker
from nucleo.cli import worker_api
from nucleo.conversation_host import acts_widget
from nucleo.request import consent_ask
from widgets import refs
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (  # noqa: F401
    _lang, _say_to, door)
from tests.agent_headless.unit.switchboard.test_the_models_yes_is_never_his import ASKED, YES, ran  # noqa: F401
from tests.agent_headless.unit.switchboard.test_the_same_act_asked_again_is_one_question import asks  # noqa: F401


def _selector(wid: str, action: str) -> str | None:
    return refs.id_field_for_action(wid, action)


PAIRS = [(w, a, b) for w, a in ASKED for w2, b in ASKED
         if w == w2 and a != b and _selector(w, a) and _selector(w, a) == _selector(w, b)]


def test_there_are_pairs_on_one_destination():
    assert PAIRS, "no two asked actions of one card share a selector"


@pytest.fixture
def which(ran, monkeypatch):
    """What his yes ran: the action of the entry the re-run took."""
    from nucleo.request import inline_ask
    real, got = inline_ask.rerun, []

    async def _rerun(uid, entry, text, choice=None):
        got.append(str((entry.get("retained") or {}).get("action") or ""))
        return await real(uid, entry, text, choice)
    monkeypatch.setattr(inline_ask, "rerun", _rerun)
    return got


def _open(wid: str) -> list[dict]:
    return [a for a in worker_api.open_asks()
            if consent_ask.base((asker.artefact(a["task_id"]).get("retained") or {}).get("widget")) == wid]


def _process(a: dict) -> dict:
    from nucleo.switchboard import board
    return {"key": a["task_id"], "dispatch": "", "title": "", "state": board.WAITING, "question": a["question"],
            "ask_id": a["ask_id"], "since": 1}


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, first, second", PAIRS)
def test_another_act_on_the_same_destination_supersedes_the_open_question(which, asks, monkeypatch, wid, first,
                                                                          second, lang):
    _lang(monkeypatch, lang)
    old = acts_widget._ask(wid, first, {_selector(wid, first): "W_Uno"})
    heard(old.data["ask_id"])
    new = acts_widget._ask(wid, second, {_selector(wid, second): "w_uno"})
    assert new.status == "ok" and new.data["ask_id"] != old.data["ask_id"]
    live = _open(wid)
    assert len(live) == 1 and live[0]["ask_id"] == new.data["ask_id"], "ONE live question per destination"
    row = live[0]["task_id"]
    stale = asyncio.run(worker_api.answer_task(row, old.data["ask_id"], YES[lang]))
    assert stale is False, "a yes with the superseded question's id is refused (409)"
    heard(new.data["ask_id"])
    assert _say_to(_process(live[0]), YES[lang], monkeypatch, **{"is": "yes"}).status == "ok"
    assert which == [second], (wid, first, second, which)


@pytest.mark.parametrize("wid, first, second", PAIRS)
def test_another_selector_value_is_another_question(ran, asks, wid, first, second):
    heard(acts_widget._ask(wid, first, {_selector(wid, first): "W_Uno"}).data["ask_id"])
    acts_widget._ask(wid, second, {_selector(wid, second): "W_Dos"})
    assert len(_open(wid)) == 2, "another selector value is another destination"


@pytest.mark.parametrize("wid, action", [(w, a) for w, a in ASKED if not _selector(w, a)])
def test_an_act_that_declares_no_selector_has_no_destination(wid, action):
    assert consent_ask.destination(wid, action, {"anything": "W_Uno"}) == ""
