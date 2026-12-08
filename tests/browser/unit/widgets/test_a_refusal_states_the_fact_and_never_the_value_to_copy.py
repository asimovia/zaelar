"""A refusal of a day a model wrote states the fact and the form, never a value to copy (node 4.766).

Measured (Tester, after #663, real model, 0 of 8 in ES and EN): «el jueves 15 de enero» / «Thursday January 15», and
the 15th is a Friday. The model wrote the bare date; the refusal answered «2027-01-15 is fri: write `fri 2027-01-15`»,
and the model copied `fri` every time. The check had become a copy: the day stored was one of his two words, chosen by
the door, and nothing squared it with the other.

Class: a refusal that hands back the resolved value turns the check into a copy. Its owner is
`field_types.model_form`, for every field typed `day` or `notice`. The detail states the fact (that date's weekday) and
the form; the model squares it with what he said (the 14th, or a short question when his weekday and date disagree).

Varied: every action field any manifest types `day` or `notice` (read from the declarations, not listed here); a
bare date, a date with its hour, the ISO form; ES and EN dates of the measured pair; words. Disarm seen red: the copy
string back in the detail.
"""
from __future__ import annotations

import pytest

from widgets import field_types, runtime

_DATED = ("2027-01-15", "2027-01-15 12:00", "2027-01-15T12:00", "2026-12-31")


def _typed_fields() -> list[tuple[str, str, str]]:
    out = []
    for wid in [w.get("id") for w in runtime.catalog() if w.get("id")]:
        for act in (runtime.get(wid) or {}).get("actions") or {}:
            out += [(wid, act, f) for f, k in field_types.declared(wid, act).items()
                    if k in (field_types.DAY, field_types.NOTICE)]
    return out


def test_there_are_typed_fields_to_read():
    assert len(_typed_fields()) >= 4, "the declarations moved: this test reads nothing"


@pytest.mark.parametrize("value", _DATED)
def test_a_dated_refusal_states_the_weekday_and_hands_back_nothing_to_copy(value):
    checked = 0
    for wid, act, field in _typed_fields():
        got = field_types.model_form(wid, act, {field: value})
        if not got:
            continue                               # another rule of this act decides first (a required slot)
        date = value[:10]
        code = field_types._weekday_of(date)
        assert f"{date} is a `{code}`" in got["detail"], (wid, act, field, got["detail"])
        assert f"{code} {date}" not in got["detail"], ("a value to copy", wid, act, field, got["detail"])
        assert "<code> YYYY-MM-DD" in got["detail"], "the form is named"
        checked += 1
    fields = _typed_fields()
    assert fields and checked == len(fields), f"{checked} of {len(fields)} typed fields were read: one was skipped"


def test_words_are_refused_with_the_form_and_no_day():
    checked = 0
    for wid, act, field in _typed_fields():
        got = field_types.model_form(wid, act, {field: "el jueves"})
        if got:
            assert "is not a day" in got["detail"] and "<code> YYYY-MM-DD" in got["detail"], got["detail"]
            checked += 1
    fields = _typed_fields()
    assert fields and checked == len(fields), f"{checked} of {len(fields)} typed fields were read: one was skipped"
