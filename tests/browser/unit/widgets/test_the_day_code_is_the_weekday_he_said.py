"""The door checks a day against what HE said, never the model against itself (node 4.766).

Measured (Tester, C2, real model, ES and EN): «el jueves 15 de enero» / «Thursday January 15», and the 15th is a
Friday. A day field's weekday code is the check's second source only when it carries the weekday he said. But the
model computed both halves, and when it wrote the bare date the refusal handed back that date's own code
(«2027-01-15 is fri: write `fri 2027-01-15`»). The model copied it on every run, and the stored day was one of his two
words, chosen by the door. With only the fact and no value (closed #664), the model recounted by itself and stored
another Thursday.

Class: the door checks the model against itself, not against what he said. Owner: the `day` type (`field_types`).
1. The declared form (`DAY_FORM`, carried by DAYS) says where the code comes from: the weekday HE said, else from DAYS.
2. The refusal of an UNCODED date gives that form and rule, and the week around the date in DAYS' form (the rows he
   picks his weekday from): no stated fact, no value to copy. Measured against form + rule alone, and kept.
3. The `day_mismatch` help keeps its facts (the code's day in the written date's week), adds the same week, and ends
   with the rule: correct the half he did not say; if he said both, ask him which.
4. `T` between the date and the hour is the ISO separator of a coded day (`wed 2026-12-09T18:00`); the code is
   still checked.

Varied: every action field a manifest types `day` or `notice` (read from the declarations); a bare date, a date with
its hour, the ISO form; the measured pair (a Thursday that is a Friday) and a year-end date; a coded day whose code
and date disagree; a coded day with `T`. Disarms seen red: the date's code back in the uncoded refusal; the rule out of the mismatch help;
the source of the code out of `DAY_FORM`; the week out of the refusal; `T` not read.
"""
from __future__ import annotations

import pytest

from widgets import contract, field_types, runtime

_DATED = ("2027-01-15", "2027-01-15 12:00", "2027-01-15T12:00", "2026-12-31")


def _typed_fields() -> list[tuple[str, str, str]]:
    out = []
    for wid in [w.get("id") for w in runtime.catalog() if w.get("id")]:
        for act in (runtime.get(wid) or {}).get("actions") or {}:
            out += [(wid, act, f) for f, k in field_types.declared(wid, act).items()
                    if k in (field_types.DAY, field_types.NOTICE)]
    return out


def test_the_declared_form_says_the_code_is_the_weekday_he_said():
    assert "the weekday HE said" in field_types.DAY_FORM
    assert field_types.DAY_FORM in field_types.days(0), "DAYS carries the form to every model that fills a day"


@pytest.mark.parametrize("value", _DATED)
def test_an_uncoded_date_is_answered_with_the_form_and_its_rule_only(value):
    fields, checked = _typed_fields(), 0
    for wid, act, field in fields:
        got = field_types.model_form(wid, act, {field: value})
        assert got and got["error"] == contract.DAY_FORM, (wid, act, field, got)
        code = field_types._weekday_of(value[:10])
        assert field_types.DAY_FORM in got["detail"], ("the form and its rule", got["detail"])
        assert _week_of(value[:10]) in got["detail"], ("the week around the date, in DAYS' form", got["detail"])
        assert f"`{code} {value[:10]}" not in got["detail"] and f"is {code}" not in got["detail"], \
            ("a stated fact or a value to copy", wid, act, field, got["detail"])
        checked += 1
    assert fields and checked == len(fields), f"{checked} of {len(fields)} typed fields were read"


def _week_of(date: str) -> str:
    """The seven DAYS rows around `date`, three each side — written here, not read from the code."""
    import datetime as dt
    d = dt.date.fromisoformat(date)
    days = (d + dt.timedelta(days=i) for i in range(-3, 4))
    return "; the week around it: " + "; ".join(f"{field_types.WEEKDAYS[x.weekday()]} {x}" for x in days)


def test_a_coded_day_that_disagrees_gets_the_facts_the_week_and_the_rule():
    help_ = field_types._day_help("thu", "2027-01-15")
    assert "2027-01-15 is fri" in help_ and "thu in that week is 2027-01-14" in help_, help_
    assert "; the week around it: tue 2027-01-12; wed 2027-01-13; thu 2027-01-14; fri 2027-01-15; sat 2027-01-16; " \
           "sun 2027-01-17; mon 2027-01-18" in help_, help_
    assert "correct the half he did NOT say; if he said both, ask him which" in help_, help_


def test_the_week_is_not_added_to_words():
    wid, act, field = _typed_fields()[0]
    assert "the week around it" not in field_types.model_form(wid, act, {field: "next thursday"})["detail"]


@pytest.mark.parametrize("value, parts", [
    ("wed 2026-12-09T18:00", ("wed", "2026-12-09", " 18:00")),
    ("WED 2026-12-09t18:00", ("wed", "2026-12-09", " 18:00")),
    ("wed 2026-12-09 18:00", ("wed", "2026-12-09", " 18:00"))])
def test_t_between_the_date_and_the_hour_is_the_iso_separator_and_the_code_is_still_checked(value, parts):
    assert field_types.coded_day(value) == parts
    wid, act, field = _typed_fields()[0]
    assert field_types.model_form(wid, act, {field: value}) is None, "coded: the model's door takes it"
    assert field_types.day_mismatch(wid, act, {field: "thu" + value[3:]}), \
        "a wrong code with `T` is still a mismatch"
    assert field_types.coded_day("2026-12-09T18:00") is None, "no code, no coded day"
