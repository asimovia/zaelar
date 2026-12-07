"""A row's name identifies it in ANY script, and rows that only look like the name are told apart from homonyms.

INI-083 #565, Advisor X1 and X2. X1: homonyms (every row IS what was named; their hints tell them apart) and look-alikes
(rows that share a word; none is it) both came back `ambiguous`, so the model read «which one of these» over rows that
were not his, and he got a «which one?» about rows he never named. They are two reasons now, as data: `ambiguous` →
`which_one`, `not_a_row` → `not_a_row`. X2: `refs._norm` kept only `[a-z0-9ñ ]`, so a Cyrillic, Greek, CJK or Arabic
label normalised to nothing and its row could only be reached by number. Names are now read in any script (casefold,
no diacritics, letters and digits of every alphabet).

Disarm: `_norm` back to `[^a-z0-9ñ ]` → the non-Latin names go red; `NOT_A_ROW` back to "ambiguous" → the look-alike
tests go red.
"""
from __future__ import annotations

import pytest

from widgets import refs


def _rows(*labels):
    return [{"id": f"r{n}", "label": label, "hint": f"h{n}"} for n, label in enumerate(labels)]


@pytest.mark.parametrize("name", ["Иван Петров", "Ελένη Παπαδοπούλου", "王小明", "محمد علي", "Señora Muñoz"])
def test_a_name_in_any_script_is_its_row(name):
    rows = _rows(name, "Dentist", "Gym")
    got = refs.match(name.upper() if name.isascii() else name, rows)
    assert got.ok and got.payload["id"] == "r0", (name, got.needs, got.candidates)


def test_two_rows_with_that_name_are_homonyms_and_ask_which_one():
    got = refs.match("Dentist", _rows("Dentist", "Dentist", "Gym"))
    assert not got.ok and got.needs == "ambiguous" and len(got.rows) == 2
    assert refs.REASON.get(got.needs, "which_one") == "which_one"


@pytest.mark.parametrize("said", ["dentist appointment Thursday", "cita del dentista", "Петров встреча"])
def test_rows_that_only_look_like_it_are_not_a_row(said):
    got = refs.match(said, _rows("Dentist", "Иван Петров", "Gym", "cita"))
    assert not got.ok and got.needs == refs.NOT_A_ROW and got.rows, (said, got.needs)
    assert refs.REASON[got.needs] == "not_a_row"


def test_nothing_alike_is_no_match():
    got = refs.match("Ξένος", _rows("Dentist", "Gym"))
    assert not got.ok and got.needs == "no_match" and refs.REASON[got.needs] == "no_match"
