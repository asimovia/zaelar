"""A line of the VOICE that never sounded binds no answer (V2-979 step 7).

The voice may end a line it never started (`SayEnded` with no `SayStarted`): the mouth shows it whole on the wall, so
it was told (`told_at`), but nothing says he heard it. Its presentation closes `unknown`, never `whole`, so `bound`
binds no answer of his to it; a question that sounded whole still binds. Disarmed (the never-started branch closes
`whole` again) → red.
"""
from __future__ import annotations

from nucleo.circuit import asked_last
from tests.agent_headless.unit.turn.test_a_question_of_ours_that_sounded_whole_opens_his_window import (  # noqa: F401
    _mouth, _sound, room,
)


def test_a_voice_line_that_never_sounded_binds_no_answer_but_was_told(room):
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1", outcome="unknown", started=False)
    assert [r["outcome"] for r in asked_last._ROWS if r["ask_id"] == "q1"] == [asked_last.UNKNOWN]
    assert asked_last.told_at("q1"), "a line shown on the wall was not counted as told"
    asked_last.began(end + 0.8, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None, "his voice was bound to a question that never sounded"


def test_a_question_that_sounded_whole_still_binds(room):
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1")
    asked_last.began(end + 0.8, iv="iv1", endpoint="holder")
    assert (asked_last.bound("iv1") or {}).get("ask_id") == "q1"
