"""A day a MODEL writes is in the coded form; a picker's bare date still saves (INI-083 H7b, the Advisor's design).

Tester 08 (`830b630`): 10/10 calls wrote a bare date, 0/10 the coded form, and the model believed the 6th was a
Saturday — so the calendar check (`day_mismatch`) never ran. Now a declared `day` field has ONE form for a model,
`<code> YYYY-MM-DD`: at the doors a model writes through (`server_api.brain_action`, `contract.would_refuse`) a bare
date or a word is refused by FORMAT (`day_form`), silently, with the date's real weekday so the model writes it right.
The funnel every caller shares (`_dispatch`) never reads it: the agenda screen's button sends `{date: ds}` and saves.
A coded day that disagrees is refused with the real weekday of the date AND the dates of the code (today's if it is
today, and the next), and which of the two his words govern. The DAYS list reaches both models (manager, worker).
"""
from __future__ import annotations

import asyncio
import datetime as _dt
import time

import pytest

from widgets import contract, field_types, server_api

#: a bare date and words in two languages: none of them is the coded form a model must write
UNFORMED = ["2026-12-12", "2026-12-12 09:00", "mañana", "el sábado", "tomorrow", "Saturday"]


@pytest.fixture
def ag(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data as d
    return d


@pytest.mark.parametrize("value", UNFORMED)
@pytest.mark.parametrize("action, field", [("add_meeting", "date"), ("move_meeting", "newDate"),
                                           ("add_reminder", "date"), ("add_task", "date")])
def test_a_model_writing_a_day_in_another_form_is_refused_by_format(ag, action, field, value):
    named = {"meetingId": "w_Dentista"} if action == "move_meeting" else {"title": "w_Dentista"}   # a row by its id
    got = field_types.model_form("agenda", action, {**named, field: value, "startTime": "10:00"})
    assert got and got["error"] == contract.DAY_FORM and got["field"] == field, got
    assert "<code> YYYY-MM-DD" in got["detail"] and "message" not in got, "silent: the model calls again"
    assert (contract.would_refuse("agenda", action, {**named, field: value}) or {}).get("error") \
        == contract.DAY_FORM, "refused before anyone is asked"


def test_a_bare_date_is_answered_with_the_form_and_its_rule_never_a_fact_or_a_value(ag):
    """Node 4.766: the code is the check's second source only when it is the weekday HE said. A refusal that resolves
    it («2026-12-06 is sun: write `sun 2026-12-06`») turns the check into a copy — measured: «Thursday January 15», a
    Friday, stored as `fri` on every run. The fact comes only by `day_mismatch`, once both halves are committed."""
    got = field_types.model_form("agenda", "add_meeting", {"title": "w_Dentista", "date": "2026-12-06"})
    assert field_types.DAY_FORM in got["detail"] and "the weekday HE said" in got["detail"], got
    assert "is sun" not in got["detail"] and "`sun 2026-12-06" not in got["detail"], ("a stated fact or a value to copy", got["detail"])
    assert "; sun 2026-12-06;" in got["detail"], ("the week around the date, in DAYS' form", got["detail"])


def test_through_the_brains_door_nothing_is_stored(ag):
    res = asyncio.run(server_api.brain_action("agenda", "add_meeting",
                                              {"title": "w_Dentista", "date": "2026-12-12", "startTime": "10:00"}))
    assert res.get("error") == contract.DAY_FORM, res
    assert not [m for m in ag.load_db().get("meetings", []) if m.get("title") == "w_Dentista"]


def test_the_coded_form_passes_the_brains_door_and_is_stored(ag):
    res = asyncio.run(server_api.brain_action("agenda", "add_meeting",
                                              {"title": "w_Dentista", "date": "sat 2026-12-12", "startTime": "10:00"}))
    assert res.get("ok") is not False, res
    assert [m["date"] for m in ag.load_db()["meetings"] if m.get("title") == "w_Dentista"] == ["2026-12-12"]


def test_the_screens_button_with_a_bare_date_still_saves(ag):
    """`detail.js`: `ctx.action("add_meeting", {title, date: at.date, startTime, endTime})` — the funnel, no model."""
    res = asyncio.run(server_api._dispatch("agenda", "add_meeting", {"title": "w_Piano", "date": "2026-12-12",
                                                                     "startTime": "17:00", "endTime": "18:00"}))
    assert res.get("ok") is not False, res
    assert [m["date"] for m in ag.load_db()["meetings"] if m.get("title") == "w_Piano"] == ["2026-12-12"]


@pytest.mark.parametrize("code, date, real, dates", [
    ("sat", "2026-12-06", "sun", "sat in that week is 2026-12-05"),
    ("thu", "2026-12-09", "wed", "thu in that week is 2026-12-10"),
    ("mon", "2026-12-15", "tue", "mon in that week is 2026-12-14"),
    ("thu", "2027-01-15", "fri", "thu in that week is 2027-01-14")])     # the code's day next to HIS date, never today's
def test_a_coded_day_that_disagrees_says_the_real_weekday_the_codes_dates_and_what_to_change(ag, code, date, real,
                                                                                            dates):
    got = contract.guard("agenda", "add_meeting", {"title": "w_x", "date": f"{code} {date}"})
    assert got and got["error"] == contract.DAY_MISMATCH, got
    d = got["detail"]
    assert f"{date} is {real}" in d and dates in d, d
    assert "correct the half he did NOT say; if he said both, ask him which" in d, d     # node 4.766
    assert "call again" not in d, ("no order over the help's own rule", d)


def test_the_days_list_and_its_form_reach_the_manager_and_the_worker_once():
    """INI-083 #651 (Advisor, option C): the form travels WITH the list (`field_types.days`), so the manager's first
    dated call already carries it — before, only the worker's line said it, and the manager's first call was refused."""
    from nucleo.conversation_host import memory_read
    from nucleo.workers.prompts import context
    today = f"today {field_types.WEEKDAYS[time.localtime().tm_wday]} {time.strftime('%Y-%m-%d')}"
    for block in (memory_read._days(), context._today_block()):
        assert block.count(field_types.DAY_FORM) == 1 and f"{field_types.DAY_FORM}: {today}" in block, block


#: the clock on an ordinary day and across a year's end, set where the agenda's neighbours set it: the agenda's own
#: (`past._clock`, the one every «has it passed?» of the card reads) and the process's (`time.time`, the scheduler's).
#: The instant he names is the next day at noon, so the case holds whatever day the suite runs.
CLOCKS = [_dt.datetime(2026, 12, 10, 9, 0), _dt.datetime(2027, 6, 14, 18, 30), _dt.datetime(2026, 12, 31, 22, 0)]


def _at(monkeypatch, now: _dt.datetime) -> None:
    from widgets.agenda import past
    monkeypatch.setattr(past, "_clock", lambda: now)
    monkeypatch.setattr(time, "time", lambda: now.timestamp())


#: a reminder's moment as a model writes it: `at` is its declared `when` (`contract._ALIASES`), checked as a day
@pytest.mark.parametrize("now", CLOCKS, ids=lambda n: f"{n:%Y-%m-%d}")
@pytest.mark.parametrize("key", ["when", "at"])
def test_a_reminder_with_a_coded_instant_rings_then_through_the_real_door(ag, monkeypatch, key, now):
    _at(monkeypatch, now)
    day = now.date() + _dt.timedelta(days=1)
    res = asyncio.run(server_api.brain_action("agenda", "add_reminder", {
        "title": "w_Recoger el coche", key: f"{field_types.WEEKDAYS[day.weekday()]} {day:%Y-%m-%d} 12:00"}))
    assert res.get("ok") is not False and res.get("verdict") == "met", res
    assert res.get("display") == f"{day:%Y-%m-%d} 12:00", res        # it rings at the instant he said, nothing asked


def test_disarm_a_notice_that_reads_its_own_clock_finds_the_day_gone(ag, monkeypatch):
    """The notice's bound asks the agenda's clock, never the wall's: a clock of its own (here, a year on) sees the
    instant that the agenda's clock still has ahead as a day already gone."""
    from types import SimpleNamespace

    from widgets.agenda import notice
    now = CLOCKS[0]
    _at(monkeypatch, now)
    monkeypatch.setattr(notice, "past", SimpleNamespace(_clock=lambda: now + _dt.timedelta(days=365)))
    day = now.date() + _dt.timedelta(days=1)
    res = asyncio.run(server_api.brain_action("agenda", "add_reminder", {
        "title": "w_Recoger el coche", "when": f"{field_types.WEEKDAYS[day.weekday()]} {day:%Y-%m-%d} 12:00"}))
    assert res.get("verdict") == "cannot" and res.get("error") == "that day is already gone", res


@pytest.mark.parametrize("key", ["when", "at"])
def test_a_reminder_instant_in_another_form_is_refused_silently_never_asked_of_him(ag, key):
    """Tester, EN «Remind me to pick up the car on Friday at noon»: `{text, at: "2026-12-11T12:00"}` reached the owner,
    which asked HIM «When should I remind you?» — he had said it. The door refuses the form, silently, and the model
    calls again."""
    res = asyncio.run(server_api.brain_action("agenda", "add_reminder",
                                              {"title": "w_Recoger el coche", key: "2026-12-11T12:00"}))
    assert res.get("error") == contract.DAY_FORM and "message" not in res, res


def test_disarm_the_form_read_at_the_funnel_breaks_the_screens_button(ag, monkeypatch):
    real = contract.guard
    monkeypatch.setattr(contract, "guard", lambda w, a, p: real(w, a, p) or field_types.model_form(w, a, p))
    res = asyncio.run(server_api._dispatch("agenda", "add_meeting", {"title": "w_Piano", "date": "2026-12-12",
                                                                     "startTime": "17:00"}))
    assert res.get("error") == contract.DAY_FORM, "the class test cannot see the form read where every caller passes"


def test_disarm_a_door_that_does_not_read_the_form_stores_a_bare_date(ag, monkeypatch):
    monkeypatch.setattr(field_types, "model_form", lambda *a, **k: None)
    res = asyncio.run(server_api.brain_action("agenda", "add_meeting",
                                              {"title": "w_Dentista", "date": "2026-12-12", "startTime": "10:00"}))
    assert res.get("error") != contract.DAY_FORM
