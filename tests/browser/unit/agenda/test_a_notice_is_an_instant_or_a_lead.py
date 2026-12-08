"""A notice is an instant, an hour on its item's day or a lead before it; anything else is refused (node 4.765).

Measured on the Tester's sandbox runs of #658: the model asked for a meeting's notice as `remind: "60"`, `"30"` or
`"1h"`, the measured way it says a lead. `remind` had no type, so nothing at the model's door read it, and the
agenda's `asked_instant` could read neither a day nor an hour out of it and fell back to the item's own start: the
notice rang AT the appointment, and the act said it had done what was asked.

Class: a value a declared field cannot read is resolved to a fallback in silence instead of being refused.

Now `remind` (add_meeting) and `at` (set_reminder) are typed `notice` in the manifest (`field_types`):
an instant in the day form (`<code> YYYY-MM-DD[ HH:MM]`), an hour (`HH:MM`) on the item's own day (the owner knows
the day, and it is the form people say) or a lead (`30`, `30m`, `1h`, `1d`). The model's door
refuses any other value silently (`day_form`, the form in the detail), and `asked_instant` no longer falls back to
the item's hour for a value it cannot read.

Varied: ES and EN items (by data, the titles), add_meeting and set_reminder, a lead in minutes and in hours, an
instant, an hour on the item's day. Disarms seen red: the lead parse out of `asked_instant`; `notice` out of
`uncoded_day`; the fallback to the item's start restored; the hour form out of `_in_form`; the ISO form out of
`_in_form`; the item's day read without `_date` (an impossible day raises).
"""
from __future__ import annotations

import asyncio
import datetime as dt

import pytest

from widgets import contract, server_api, store
from widgets.agenda import data as agenda
from widgets.agenda import reminders

_CODES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_DAY = dt.date.today() + dt.timedelta(days=3)
_AT = f"{_CODES[_DAY.weekday()]} {_DAY}"
TITLES = {"es": "w_Dentista", "en": "w_Dentist"}


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)


def _call(act: str, payload: dict) -> dict:
    return asyncio.run(server_api.brain_action("agenda", act, payload))


def _rings() -> list[str]:
    return [m.get("remindAt") for m in agenda.load_db()["meetings"]]


@pytest.mark.parametrize("lang", list(TITLES))
@pytest.mark.parametrize("lead,before", [("30", "09:30"), ("1h", "09:00")])
def test_a_lead_rings_that_long_before_the_item(lang, lead, before):
    got = _call("add_meeting", {"title": TITLES[lang], "when": f"{_AT} 10:00", "remind": lead})
    assert not got.get("error") and not got.get("notice_error"), got
    assert _rings() == [f"{_DAY} {before}"], "a lead rings before the item, never at its hour"


@pytest.mark.parametrize("lang", list(TITLES))
def test_set_reminder_takes_a_lead_too(lang):
    _call("add_meeting", {"title": TITLES[lang], "when": f"{_AT} 10:00"})
    got = _call("set_reminder", {"title": TITLES[lang], "at": "1h"})
    assert not got.get("error"), got
    assert _rings() == [f"{_DAY} 09:00"]


@pytest.mark.parametrize("lang", list(TITLES))
def test_an_hour_rings_on_the_items_own_day(lang):
    """«avísame a las 9» of Thursday's meeting: Thursday 09:00, on the first call."""
    got = _call("add_meeting", {"title": TITLES[lang], "when": f"{_AT} 10:00", "remind": "09:00"})
    assert not got.get("error") and not got.get("notice_error"), got
    assert _rings() == [f"{_DAY} 09:00"]
    got = _call("set_reminder", {"title": TITLES[lang], "at": "8:30"})
    assert not got.get("error"), got
    assert _rings() == [f"{_DAY} 08:30"]


@pytest.mark.parametrize("lang", list(TITLES))
def test_the_iso_instant_rings_there(lang):
    """Measured: the model wrote `"2026-12-11T12:00"` for a notice. It is an instant by format: it rings there."""
    got = _call("add_meeting", {"title": TITLES[lang], "when": f"{_AT} 10:00", "remind": f"{_DAY}T08:15"})
    assert not got.get("error") and not got.get("notice_error"), got
    assert _rings() == [f"{_DAY} 08:15"]


@pytest.mark.parametrize("raw", ["30", f"{_DAY}T08:15", "09:00"])
def test_an_item_on_a_day_that_does_not_exist_has_no_notice_and_nothing_raises(raw):
    """A day well shaped but impossible (`2026-13-45`) is no day: no instant, said as `notice_error`, never a raise."""
    assert reminders.asked_instant(raw, "2026-13-45", "10:00") == ""
    assert reminders.ring_as_asked({"title": TITLES["en"], "date": "2026-13-45", "startTime": "10:00"}, raw)


def test_an_impossible_day_by_hand_is_no_instant():
    assert reminders.asked_instant("2026-13-45 09:00", str(_DAY), "10:00") == ""
    assert reminders.asked_instant("2026-13-45T09:00", str(_DAY), "10:00") == ""


def test_an_instant_in_the_day_form_still_rings_there():
    _call("add_meeting", {"title": TITLES["en"], "when": f"{_AT} 10:00", "remind": f"{_AT} 08:15"})
    assert _rings() == [f"{_DAY} 08:15"]


@pytest.mark.parametrize("act,payload", [
    ("add_meeting", {"title": TITLES["es"], "when": f"{_AT} 10:00", "remind": "sesenta"}),
    ("add_meeting", {"title": TITLES["en"], "when": f"{_AT} 10:00", "remind": "sixty"}),
    ("set_reminder", {"title": TITLES["en"], "at": "soonish"}),
    ("add_meeting", {"title": TITLES["en"], "when": f"{_AT} 10:00", "remind": "25:00"}),
    ("add_meeting", {"title": TITLES["es"], "when": f"{_AT} 10:00", "remind": "2026-13-45T09:00"}),
])
def test_a_value_neither_form_reads_is_refused_silently_and_nothing_runs(act, payload):
    got = _call(act, payload)
    assert got.get("error") == contract.DAY_FORM, got
    assert "message" not in got, "the caller calls again; nothing is said to him"
    assert "lead" in got.get("detail", ""), "the detail names the forms the field takes"
    assert agenda.load_db().get("meetings", []) == [], "refused before the act runs"


def test_a_value_the_agenda_cannot_read_is_not_its_items_hour():
    """The funnel's own reader (the screen's path, which the model's door does not cover): no fallback."""
    assert reminders.asked_instant("soonish", str(_DAY), "10:00") == ""
