"""A yes answers a row's question only while THAT question is the last one he was told (node 2.1828, CRIT-C13c).

V2-950 C1, read off the code by the Advisor (not yet seen in a session): a pending delete waited on its row, the
manager then asked something else of its own («¿te lo pongo?» — a free question, no row behind it), and his «sí» to
that ran the delete; after a restart every question was «the last one», so a bare yes ran whatever waited. Now a free
question of ours (a line that closes with a question mark, `langs.QUESTION_END`) of another turn displaces the row's
question, and an unknown question after a restart is never the last one: his yes runs nothing, the receipt hands the
question back and, said again, it is the last one and a yes runs it.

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

FREE = {"es": "¿Te pongo la música?", "en": "Shall I put the music on?"}


def _free_question(lang: str) -> None:
    """A line of ours that asks something with no row behind it, from another turn, sounded whole."""
    mouth._ours(__import__("time").monotonic(), True, "", SimpleNamespace(text=FREE[lang], request_id="r_other"))


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED)
def test_a_free_question_in_between_takes_the_yes(ran, monkeypatch, wid, action, lang):
    _lang(monkeypatch, lang)
    p = _question(wid, action)
    _free_question(lang)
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
    _lang(monkeypatch, lang)
    p = _question(wid, action)
    mouth._ours(__import__("time").monotonic(), True, "", SimpleNamespace(text="Hecho.", request_id="r_other"))
    assert _say_to(p, YES[lang], monkeypatch, **{"is": "yes"}).status == "ok" and len(ran) == 1, (wid, action)
