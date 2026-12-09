"""The first-run presentation is declared once as CONTENT, and its only fixed text is the opener (V2-929, INI-080).

What it tells lives in the genome (`persona.presentation.points`: an id and what to convey), never as a sentence in a
language pack: the words are the turn's model's, in his language. Each language carries one short opener with the
agent's name in it. Every point a person may ask about again has its own `about_self` topic, so «one person» is one.
"""
from __future__ import annotations

import pytest

from i18n import langs
from nucleo.self import about, presentation

#: the five points of the first run: who it is, name and voice are his to change, word activation, one person, his name
FIVE = ["who", "name_and_voice", "wake_word", "one_person", "his_name"]


def test_the_points_are_declared_once_as_content():
    pts = presentation.points()
    assert [p["id"] for p in pts] == FIVE
    assert all(str(p.get("tell") or "").strip() for p in pts)
    assert [p for p in pts if p.get("unless")] == [p for p in pts if p["id"] == "his_name"]


@pytest.mark.parametrize("code", ["es", "en"])
def test_each_language_carries_one_short_opener_and_no_fixed_presentation(code):
    opener = langs.words("introduction.opener", code)
    assert "{name}" in opener and len(opener.split()) <= 5, opener
    assert not langs.words("introduction.presentation", code, default=""), "a fixed presentation text is back"
    named = langs.words("introduction.opener_named", code)            # his name known: the opener greets him by it
    assert "{name}" in named and "{user}" in named and len(named.split()) <= 6, named


@pytest.mark.parametrize("code", ["es", "en"])
def test_one_person_is_a_topic_the_agent_can_answer(code):
    assert "one_person" in about.topics()
    assert (about.words(code).get("topics") or {}).get("one_person", {}).get("what")


def test_the_bound_is_declared_next_to_the_points_and_no_point_asserts_the_current_mode():
    """A reply never tells every point (the monologue in new words); and a point states what is always true, never the
    mode that may be on already (word activation) — that comes from STATE."""
    from genome import persona
    cap = persona.presentation().get("max_points_per_reply")
    assert isinstance(cap, int) and 0 < cap < len(presentation.points())
    wake = next(p for p in presentation.points() if p["id"] == "wake_word")["tell"]
    assert "STATE" in wake and "for now" not in wake and "answer everything" not in wake
