"""A notice relative to its item stays a lead, never a date the model computes (node 4.767).

Measured (Tester, C1 c1b, real model, EN): «the physio on Friday at noon, remind me the day before at 8 pm». The
notice is relative to its item, but the only way to say «at 8 pm» was a dated instant. So the model computed the
date of «the day before», wrote a consistent `wed <date> 20:00`, and the notice rang on Wednesday for a Friday item,
while the reply said «the day before».

Class: a notice relative to its item becomes a date the model computes. Owner: the `notice` lead (`field_types.lead_at`,
read by the agenda's `asked_instant`). The lead takes an optional hour: `1d 20:00` is the day before the item, at
20:00, read by format, never by words. A dated instant stays for an absolute date he said.

Varied: ES and EN items (by data, the titles), add_meeting and set_reminder, `1d 20:00` and `2h` (a lead without its
hour), an all-day item, an hour out of range refused. Disarms seen red: the hour of a lead ignored; the lead with its
hour out of the door's forms.
"""
from __future__ import annotations

import asyncio
import datetime as dt

import pytest

from widgets import contract, server_api, store
from widgets.agenda import data as agenda
from widgets.agenda import reminders

_CODES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_DAY = dt.date.today() + dt.timedelta(days=4)
_EVE = _DAY - dt.timedelta(days=1)
_AT = f"{_CODES[_DAY.weekday()]} {_DAY}"
TITLES = {"es": "w_Fisio", "en": "w_Physio"}


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)


def _call(act: str, payload: dict) -> dict:
    return asyncio.run(server_api.brain_action("agenda", act, payload))


def _rings() -> list[str]:
    return [m.get("remindAt") for m in agenda.load_db()["meetings"]]


@pytest.mark.parametrize("lang", list(TITLES))
def test_the_day_before_at_an_hour_is_a_lead_with_its_hour(lang):
    got = _call("add_meeting", {"title": TITLES[lang], "when": f"{_AT} 12:00", "remind": "1d 20:00"})
    assert not got.get("error") and not got.get("notice_error"), got
    assert _rings() == [f"{_EVE} 20:00"], "the day before the item, at the hour he said"


@pytest.mark.parametrize("lang", list(TITLES))
def test_set_reminder_takes_the_lead_with_its_hour_and_a_bare_lead(lang):
    _call("add_meeting", {"title": TITLES[lang], "when": f"{_AT} 12:00"})
    assert not _call("set_reminder", {"title": TITLES[lang], "at": "1d 20:00"}).get("error")
    assert _rings() == [f"{_EVE} 20:00"]
    assert not _call("set_reminder", {"title": TITLES[lang], "at": "2h"}).get("error")
    assert _rings() == [f"{_DAY} 10:00"], "two hours before"


def test_an_all_day_item_takes_it_too():
    assert reminders.asked_instant("1d 20:00", str(_DAY), "") == f"{_EVE} 20:00"


# the hour goes only with whole days: with minutes or hours it could ring AFTER its item (`30 20:00` on a 10:00 item,
# `1h 22:00` on a 21:00 one), so it is no lead (Advisor R1 on #665)
@pytest.mark.parametrize("raw", ["1d 25:00", "1d 8pm", "1d evening", "30 20:00", "1h 22:00", "90m 09:00", "1.5d 20:00", "0d 20:00"])
def test_a_lead_with_a_hour_out_of_its_form_is_refused(raw):
    got = _call("add_meeting", {"title": TITLES["en"], "when": f"{_AT} 12:00", "remind": raw})
    assert got.get("error") == contract.DAY_FORM and "message" not in got, got
    assert agenda.load_db().get("meetings", []) == []


@pytest.mark.parametrize("raw", ["1d 20:00", "2d 9:00", "1D 08:30"])
def test_the_hour_goes_with_whole_days(raw):
    from widgets import field_types
    assert field_types.lead_at(raw) is not None, raw
    assert field_types.lead_at(raw.split()[0]) is not None, "a bare lead of any unit stays as it was"
    assert all(field_types.lead_at(f"{u} 20:00") is None for u in ("30", "1h", "45m")), "minutes or hours take no hour"
