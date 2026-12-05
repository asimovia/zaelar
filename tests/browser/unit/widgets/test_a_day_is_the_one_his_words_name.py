"""A field declared `day` holds the day his words name; a date the model computed that disagrees is refused, not stored.

Measured (INI-083 fire test, H7): «apúntame X el jueves» stored the meeting on Wednesday. The model turned the weekday
into a date and the agenda stored any YYYY-MM-DD as it came, while the words, which the day reader resolves right,
were optional. The class: a date a model computed is stored without being checked against what he said. A manifest now
declares its day fields once (`types: {field: "day"}`); the one door (`field_types.coerce`) resolves his words with the
one day reader (`widgets/days.py`), and the contract refuses a date that disagrees with them (`day_mismatch`), naming
both, so the caller calls again. Nothing in it names the agenda: a widget the user made gets the same by declaring.

Disarm: `field_types.day_mismatch` → None and the refusals go red (the wrong date would be stored).
"""
from __future__ import annotations

import datetime as dt

import pytest

from widgets import contract, field_types, runtime


def _coming(weekday: int) -> str:
    """The day a bare weekday names: today when today is it (no hour said), else the next one."""
    today = dt.date.today()
    return (today + dt.timedelta(days=(weekday - today.weekday()) % 7)).isoformat()


def _off_by_one(iso: str) -> str:
    return (dt.date.fromisoformat(iso) - dt.timedelta(days=1)).isoformat()


#: (his words, weekday they name) — the measured case, another weekday, and English.
SAID = [("el jueves", 3), ("martes", 1), ("on Thursday", 3), ("Friday", 4)]


@pytest.mark.parametrize("words,weekday", SAID)
def test_a_date_that_is_not_the_day_he_said_is_refused_naming_both(words, weekday):
    wrong = _off_by_one(_coming(weekday))
    got = contract.guard("agenda", "add_meeting", {"title": "Dentista", "date": f"{words} {wrong}", "startTime": "10:00"})
    assert got and got["error"] == contract.DAY_MISMATCH and got["field"] == "date", got
    assert _coming(weekday) in got["detail"] and wrong in got["detail"], got


@pytest.mark.parametrize("words,weekday", SAID)
def test_his_words_alone_or_with_the_same_date_are_stored_as_that_date(words, weekday):
    day = _coming(weekday)
    for value in (words, f"{words} {day}"):
        assert contract.guard("agenda", "add_meeting", {"title": "Dentista", "date": value}) is None
        assert field_types.coerce("agenda", "add_meeting", {"date": value})["date"] == day
    assert field_types.coerce("agenda", "add_task", {"when": f"{words} 17:30"})["when"] == f"{day} 17:30"


def test_a_bare_date_with_no_words_is_taken_as_it_came():
    assert field_types.coerce("agenda", "add_meeting", {"date": "2031-01-02"})["date"] == "2031-01-02"
    assert contract.guard("agenda", "add_meeting", {"title": "x", "date": "2031-01-02"}) is None


def test_a_widget_the_user_made_gets_the_same_by_declaring_its_day_field(monkeypatch):
    real = runtime.get
    spec = {"id": "zzchores", "actions": {"add": {"payload": {"what": "text", "due": "the day"}, "types": {"due": "day"}}}}
    monkeypatch.setattr(runtime, "get", lambda wid: spec if wid == "zzchores" else real(wid))
    thu = _coming(3)
    assert field_types.coerce("zzchores", "add", {"due": "thursday"})["due"] == thu
    got = contract.guard("zzchores", "add", {"what": "bins", "due": f"jueves {_off_by_one(thu)}"})
    assert got and got["error"] == contract.DAY_MISMATCH and got["field"] == "due", got


def test_the_days_the_prompt_lists_start_today():
    from nucleo.conversation_host import memory_read
    first = memory_read._days().split(";")[0]
    assert first.startswith("today ") and dt.date.today().isoformat() in first, first
