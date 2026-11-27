"""A yes answers a row's question only while THAT question is the last one he was told (node 2.1828, CRIT-C13c).

V2-950 C1, read off the code by the Advisor (not yet seen in a session): a pending delete waited on its row, the
manager then said something else of its own («si quieres te lo pongo» — an offer, no row behind it), and his «sí» to
that ran the delete; after a restart every question was «the last one», so a bare yes ran whatever waited. Now ANY
line of ours of another turn displaces the row's question — nothing reads whether a line asks (a mark misses an offer
and fails open) — and an unknown question after a restart is never the last one: his yes runs nothing, the receipt
hands the question back and, said again, it is the last one and a yes runs it. Accepted cost: anything else we said
in between makes the yes not count, and the question is asked again.

Over every action a manifest declares `confirm` or `fans_out`, ES and EN.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from nucleo.circuit import asked_last
from nucleo.conversation_host import mouth
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (  # noqa: F401
    _lang, _say_to, door)
from tests.agent_headless.unit.switchboard.test_the_models_yes_is_never_his import ASKED, YES, _question, ran  # noqa: F401

OFFER = {"es": "Si quieres te pongo la música.", "en": "I can put the music on if you like."}   # no question mark


def _another_turns_line(lang: str) -> None:
    """A line of ours with no row behind it — an offer that ends in no «?» — from another turn, sounded whole."""
    mouth._ours(__import__("time").monotonic(), True, "", SimpleNamespace(text=OFFER[lang], request_id="r_other"))


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED)
def test_a_line_of_ours_of_another_turn_in_between_takes_the_yes(ran, monkeypatch, wid, action, lang):
    _lang(monkeypatch, lang)
    p = _question(wid, action)
    _another_turns_line(lang)
    r = _say_to(p, YES[lang], monkeypatch, **{"is": "yes"})
    assert ran == [] and r.status == "failed" and "still open" in r.data["do"], (wid, action, r.data)


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED)
def test_after_a_restart_the_yes_runs_nothing_until_it_is_asked_again(ran, monkeypatch, wid, action, lang):
    _lang(monkeypatch, lang)
    p = _question(wid, action)
    asked_last.reset()                                          # a restart: nothing is known of what he was told
    r = _say_to(p, YES[lang], monkeypatch, **{"is": "yes"})
    assert ran == [] and r.status == "failed" and r.data["question"] == p["question"], (wid, action, r.data)
    assert _say_to(p, YES[lang], monkeypatch, **{"is": "yes"}).status == "ok" and len(ran) == 1, "asked again: it runs"


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED)
def test_the_normal_path_still_runs(ran, monkeypatch, wid, action, lang):
    """The question, then his yes straight after: it runs."""
    _lang(monkeypatch, lang)
    p = _question(wid, action)
    assert _say_to(p, YES[lang], monkeypatch, **{"is": "yes"}).status == "ok" and len(ran) == 1, (wid, action)


def test_an_unreadable_turn_fails_closed(monkeypatch):
    """The turn now running cannot be read: no question is the last one — his bare yes runs nothing (said, not
    swallowed: `asked_last._current` logs it)."""
    from nucleo.conversation_host import turns
    asked_last.reset()
    asked_last.ours(1.0, 2.0, True, "ask-a", turn="t1")
    assert asked_last.last("ask-a")
    monkeypatch.setattr(turns, "current", lambda: (_ for _ in ()).throw(RuntimeError("w_boom")))
    assert not asked_last.last("ask-a")
