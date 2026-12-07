"""A question we showed him out of band is answered by his bare words, not only by its button (INI-083 #573).

Tester 08, sixth round: a worker's exit question («¿Le mando la invitación a …?») reached him through the out-of-turn
door (`notices.notify` → `proactive.notify`, painted on the screen, no voice session). His «No.» went to the answer door
as words, and `decision()` takes a bare yes/no only while that question is the LAST one he was told
(`asked_last.last`) — which only the mouth noted. So it was never «last», the «No.» was `undecided`, the question was
repeated and the task stayed waiting: only the button could close it.

Now whatever shows a question out of band notes it as told the way the mouth does (`proactive._told`, by the notice's
identity `ask:<ask_id>`), and his bare answer decides it, ES and EN, yes and no. A line of ours after it still displaces
it; a question never shown is still never told (fail closed).
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.circuit import asked_last
from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.cli import worker_api_answer
from tests.agent_headless.unit.heard import he_speaks, told

ANSWERS = {"es": ["Sí", "No"], "en": ["Yes", "No"]}
SAID = {"es": ("Sí.", "No."), "en": ("Yes.", "No.")}
QUESTION = {"es": "¿Le mando la invitación a Tony para la reunión?", "en": "Want me to invite Tony to the meeting?"}


@pytest.fixture(autouse=True)
def door(monkeypatch):
    from voice import proactive
    monkeypatch.setattr(proactive, "_speaker", None)                  # no voice session: shown on screen only
    monkeypatch.setattr(proactive._consequence, "passes", lambda *a, **k: True)
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    monkeypatch.setattr("nucleo.conversation_host.wall_notes.notice", lambda *a, **k: None)
    asked_last.reset()
    yield proactive
    asked_last.reset()


def _shown(proactive, lang: str, ask_id: str) -> None:
    asyncio.run(proactive.notify("zaelar", QUESTION[lang], key=f"ask:{ask_id}"))


@pytest.mark.parametrize("lang", sorted(ANSWERS))
@pytest.mark.parametrize("answer", [0, 1], ids=["yes", "no"])
def test_his_bare_answer_decides_a_question_shown_out_of_band(door, lang, answer):
    _shown(door, lang, "q573")
    he_speaks()
    got = worker_api_answer.decision(QUESTION[lang], SAID[lang][answer], options=ANSWERS[lang], ask_id="q573")
    assert got == ("yes", "no")[answer], got


@pytest.mark.parametrize("lang", sorted(ANSWERS))
def test_a_line_of_ours_after_it_still_displaces_it(door, lang):
    _shown(door, lang, "q573")
    told("")                                                          # the mouth said something else after it
    he_speaks()
    assert worker_api_answer.decision(QUESTION[lang], SAID[lang][1], options=ANSWERS[lang], ask_id="q573") is None


def test_a_line_that_asks_nothing_is_not_noted_and_a_question_never_shown_is_never_told(door):
    asyncio.run(door.notify("zaelar", "Sigo con ello.", key="task:7:ab12"))
    he_speaks()
    assert not asked_last.last("q573")
    told("q1")
    asyncio.run(door.notify("zaelar", "Sigo con ello.", key="task:7:cd34"))   # shows no question: q1 stays last
    he_speaks()
    assert asked_last.last("q1")


def test_disarm_a_door_that_notes_nothing_leaves_his_no_undecided(door, monkeypatch):
    monkeypatch.setattr(door, "_told", lambda key: None)
    _shown(door, "es", "q573")
    he_speaks()
    assert worker_api_answer.decision(QUESTION["es"], "No.", options=ANSWERS["es"], ask_id="q573") is None
