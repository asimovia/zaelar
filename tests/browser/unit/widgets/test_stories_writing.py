"""Stories budgets and continuity are properties of the stored manuscript."""
import json

import pytest

from widgets.stories import writing


def prose(n):
    return [{"text": " ".join(f"word{i}" for i in range(n)), "speaker": "Guide"}]


def test_short_draft_is_flagged_but_the_author_can_finish_it():
    book = writing.create("Kite", "child")
    chapter = writing.update(book, title="Flight", lines=prose(100))
    state = writing.progress(book)
    assert state["target_words"] == 1320
    assert state["remaining_words"] == 1220
    assert state["next_chapter"] == chapter["id"]
    assert not state["complete"]
    assert state["guidance"] == "below_estimate"
    writing.update(book, final=True)
    assert writing.progress(book)["complete"]
    writing.update(book, chapter=1, lines=prose(1220), final=True)
    assert writing.progress(book)["complete"]
    writing.update(book, chapter=chapter["id"], replace=True, lines=prose(20))
    assert writing.progress(book)["words"] == 20
    assert not writing.progress(book)["complete"]


@pytest.mark.parametrize("profile", ["child", "story", "novel", "essay", "memoir"])
def test_duration_override_and_outline(profile):
    book = writing.create("Storm", profile, minutes=120, outline=["A", "B", "C"])
    state = writing.progress(book)
    expected = 120 * writing.PROFILES[profile]["wpm"]
    assert sum(c["target_words"] for c in state["chapters"]) == expected
    assert state["target_words"] == expected
    assert len({c["id"] for c in state["chapters"]}) == 3


def test_resume_preserves_source_and_prioritizes_an_open_question():
    book = writing.create("Life", "memoir", outline=["Home", "Away"])
    chapter = writing.update(book, chapter=2, notes="Left by train", summary="Moving",
                             question="Who came to the station?")
    stored = json.loads(json.dumps(book))
    state = writing.progress(stored)
    assert state["next_chapter"] == chapter["id"]
    assert "Who came to the station?" in state["guidance"]
    writing.update(stored, chapter="2", notes="My aunt", question="")
    assert stored["chapters"][1]["notes"] == ["Left by train", "My aunt"]
    assert stored["chapters"][1]["summary"] == "Moving"
    assert writing.progress(stored)["words"] == 0


def test_long_chapter_cannot_hide_missing_chapter_or_unresolved_sources():
    book = writing.create("Trip", "memoir", minutes=2, outline=["Start", "End"])
    writing.update(book, chapter=1, lines=prose(270), notes="I set out")
    with pytest.raises(ValueError):
        writing.update(book, final=True)
    writing.update(book, chapter=2, lines=prose(90), notes="I returned", question="When?")
    with pytest.raises(ValueError):
        writing.update(book, final=True)
    writing.update(book, chapter=2, question="", final=True)
    assert writing.progress(book)["complete"]


def test_invalid_edits_are_atomic():
    book = writing.create("Island", outline=["Dawn"])
    before = json.dumps(book)
    for edit in (dict(chapter=0), dict(chapter="unknown"), dict(chapter=1, lines=[{}]),
                 dict(chapter=1, question="Why?", lines=prose(20), final=True), dict(chapter=1, replace=True)):
        with pytest.raises(ValueError):
            writing.update(book, **edit)
        assert json.dumps(book) == before


def test_templates_accept_fractional_minutes_and_any_number_of_short_chapters():
    book = writing.create("Moments", "novel", minutes=0.25, outline=["Scene"] * 40)
    for n in range(1, 41):
        writing.update(book, chapter=n, lines=prose(1))
    writing.update(book, final=True)
    assert writing.progress(book)["complete"] and book["minutes"] == 0.25
