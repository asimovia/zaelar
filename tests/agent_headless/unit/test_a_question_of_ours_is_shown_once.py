"""A question of ours is said ONCE: OPEN shows it as «YOU ASKED HIM LAST» to the first run after it, and never again
(`route.asked_once`). A run that was shown it and asks again carries the same question on: that one is not shown.

The failure (#565, measured with the real model): «Still need your answer on Toni…» at the end of every unrelated
turn ×3. Each re-ask ended in «?», so OPEN showed it again, and the model asked again. Nothing here reads words.
Disarm: `asked_once` showing whatever the last line is (no `shown`/`again`) → red.
"""
from __future__ import annotations

import pytest

from nucleo.conversation_host import route


@pytest.fixture
def runs(monkeypatch):
    now = {"run": ""}
    monkeypatch.setattr(route, "_run_now", lambda: now["run"])
    monkeypatch.setattr(route, "_last_said", {"text": "", "at": 0.0, "shown": "", "again": False, "seen": "",
                                              "carrier": ""})

    def enter(run: str):
        now["run"] = run
        return route.asked_once()[0]
    return enter


def test_a_question_reaches_the_first_run_after_it_and_no_other(runs):
    route.ours("Which Toni, Reyes or Vidal?")
    assert runs("r1") == "Which Toni, Reyes or Vidal?"
    assert runs("r1") == "Which Toni, Reyes or Vidal?", "the same run reads OPEN again: still shown"
    route.ours("Done, the lunch is at three.")
    assert runs("r2") == ""


def test_a_question_asked_again_by_a_run_that_was_shown_it_is_not_shown(runs):
    route.ours("¿Cuál Toni, Reyes o Vidal?")
    assert runs("r1")
    route.ours("Hecho. Por cierto, ¿cuál Toni?")             # r1 was shown the question and asks it again
    assert runs("r2") == "" and runs("r3") == ""


def test_a_new_question_from_a_run_that_was_shown_none_is_shown(runs):
    route.ours("¿Cuál Toni?")
    assert runs("r1")
    route.ours("Listo.")
    assert runs("r2") == ""
    route.ours("¿A qué hora lo pongo?")                     # r2 was shown nothing: a question of its own
    assert runs("r3") == "¿A qué hora lo pongo?"


def test_a_line_that_asks_nothing_is_never_shown(runs):
    route.ours("Done.")
    assert runs("r1") == ""
