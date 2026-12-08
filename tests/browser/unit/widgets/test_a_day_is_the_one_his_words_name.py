"""A field declared `day` carries the weekday code with its date, and the door checks with the calendar that they agree.

Measured (INI-083 fire test, H7): «apúntame X el jueves» stored the meeting on Wednesday: the model turned the weekday
into a date and the agenda stored any YYYY-MM-DD as it came. The class: a date a model computed is stored without being
checked against the day he named. A manifest now declares its day fields once (`types: {field: "day"}`); the value is
the DAYS block's own form, `thu 2026-12-10`; the one door (`field_types`, `contract`) checks with the calendar that the
code is that date's weekday and refuses it otherwise (`day_mismatch`, nothing said: the model calls again). It reads no
words, so it holds in every language. A bare date or other words reach the owner as they came, and the owner resolves
them with their hour (the agenda's rule 0c, V2-886). A widget the user made gets the same by declaring.

Disarm: `field_types.day_mismatch` → None and the refusals go red (the wrong date would be stored).
"""
from __future__ import annotations

import datetime as dt
import time

import pytest

from widgets import contract, field_types, runtime

THU = "2026-12-10"   # a Thursday


@pytest.mark.parametrize("value,real", [(f"wed {THU}", "thu"), (f"Tue {THU}", "thu"), ("thu 2026-12-09", "wed"),
                                        ("fri 2026-12-10 17:00", "thu")])
def test_a_weekday_that_is_not_its_dates_is_refused_and_nothing_is_said(value, real):
    got = contract.guard("agenda", "add_meeting", {"title": "Dentista", "date": value})
    assert got and got["error"] == contract.DAY_MISMATCH and got["field"] == "date", got
    assert "message" not in got and f"is a {real}" in got["detail"], got


@pytest.mark.parametrize("action,field", [("add_meeting", "date"), ("move_meeting", "newDate"),
                                          ("cancel_meeting", "date"), ("add_task", "when")])
def test_every_agenda_day_field_is_checked(action, field):
    got = contract.guard("agenda", action, {"title": "x", field: "mon 2026-12-10"})
    assert got and got["error"] == contract.DAY_MISMATCH and got["field"] == field, (action, got)


def test_a_weekday_and_date_that_agree_reach_the_owner_as_the_bare_date():
    assert contract.guard("agenda", "add_meeting", {"title": "x", "date": f"THU {THU}"}) is None
    assert field_types.coerce("agenda", "add_meeting", {"date": f"thu {THU}"})["date"] == THU
    assert field_types.coerce("agenda", "add_task", {"when": f"thu {THU} 9:30"})["when"] == f"{THU} 09:30"


@pytest.mark.parametrize("value", [THU, "jueves", "Donnerstag", "tomorrow"])
def test_a_bare_date_or_words_reach_the_owner_as_they_came(value):
    assert contract.guard("agenda", "add_meeting", {"title": "x", "date": value}) is None
    assert field_types.coerce("agenda", "add_meeting", {"date": value})["date"] == value


def test_the_owner_resolves_a_weekday_with_its_hour(tmp_path, monkeypatch):
    """Rule 0c (V2-886) stays the agenda's: «miércoles» with an hour already past, said on a Wednesday, is next week's."""
    from widgets import store
    from widgets.agenda import data as agenda
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    wed = time.struct_time((2026, 12, 9, 11, 58, 0, 2, 343, 0))
    real = time.localtime
    monkeypatch.setattr(time, "localtime", lambda *a: wed if not a else real(*a))
    pl = field_types.coerce("agenda", "add_meeting", {"title": "Fútbol", "date": "miércoles", "startTime": "09:00"})
    assert agenda.apply_action("add_meeting", pl).get("ok") is not False
    got = [m for m in agenda.load_db()["meetings"] if m.get("title") == "Fútbol"]
    assert got and got[0]["date"] == "2026-12-16", got


def test_a_widget_the_user_made_gets_the_same_by_declaring_its_day_field(monkeypatch):
    real = runtime.get
    spec = {"id": "zzchores", "actions": {"add": {"payload": {"what": "text", "due": "the day"}, "types": {"due": "day"}}}}
    monkeypatch.setattr(runtime, "get", lambda wid: spec if wid == "zzchores" else real(wid))
    assert field_types.coerce("zzchores", "add", {"due": f"thu {THU}"})["due"] == THU
    got = contract.guard("zzchores", "add", {"what": "bins", "due": "wed 2026-12-10"})
    assert got and got["error"] == contract.DAY_MISMATCH and got["field"] == "due", got


def test_the_days_the_prompt_lists_start_today_in_the_form_a_day_field_takes():
    from nucleo.conversation_host import memory_read
    first = memory_read._days().split(f"{field_types.DAY_FORM}: ", 1)[1].split(";")[0]
    today = dt.date.today()
    assert first == f"today {field_types.WEEKDAYS[today.weekday()]} {today.isoformat()}", first
