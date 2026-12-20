"""An agenda write's end state is what THIS call left true — never a row that was already there (2026-11-08).

The circuit renders an action's `done_when` from the call's payload BEFORE the op runs, takes its baselines, and
reads it against the product after. `add_meeting {title: Dentist}` (no date) rendered to «a row titled Dentist
exists», which last month's Dentist already satisfied: the write could fail and read «met». The same hole was in
`move_meeting` without `newDate` (a row with that title at that hour on ANY day), and `cancel_meeting`,
`update_meeting`, `set_reminder` and `add_task` declared no end state at all.

The class: a row of `meetings` cannot tell a new write from an old one (meetings have no id). The card now records
each meeting write that lands (`widgets/agenda/writes.py`, the `writes` collection) and every end state pairs the
real outcome with `writes … expect: added` — an entry that did not exist when the request was born. Each test reads
the rendered end state BEFORE the op (must not be met) and AFTER it (must be met).
"""
from __future__ import annotations
from tests.browser.unit.agenda.door import mid, said  # noqa: E402

import datetime as _dt

import pytest

AHEAD = (_dt.date.today() + _dt.timedelta(days=20)).isoformat()
PAST = (_dt.date.today() - _dt.timedelta(days=20)).isoformat()


@pytest.fixture
def ag(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data as _d
    from widgets.agenda import gcal
    monkeypatch.setattr(gcal, "svc", lambda: None)          # no calendar connected: nothing leaves this machine
    return _d


def _born(action, payload):
    """The end state rendered from the call the door hands over: an edit names its row by `meetingId` (V2-965)."""
    from nucleo.circuit import spec
    if action != "add_meeting" and "title" in payload and action.endswith(("_meeting", "reminder")):
        payload = {"meetingId": mid(payload["title"]), **{k: v for k, v in payload.items() if k != "title"}}
    dw = spec.render("agenda", action, payload)
    assert dw, f"agenda:{action} declares no renderable end state for {payload}"
    return dw


def _met(dw):
    from nucleo.circuit import verify
    return verify.check(dw)


def test_an_add_without_a_date_is_not_met_by_last_months_row(ag):
    ag.apply_action("add_meeting", {"title": "Dentist", "date": PAST, "startTime": "10:00"})
    dw = _born("add_meeting", {"title": "Dentist", "startTime": "11:00"})
    assert _met(dw) is False, "the older Dentist met the end state of a write that has not run"
    ag.apply_action("add_meeting", {"title": "Dentist", "startTime": "11:00"})
    assert _met(dw) is True


def test_an_add_whose_write_was_refused_stays_unmet(ag):
    ag.apply_action("add_meeting", {"title": "Piano lesson", "date": PAST, "startTime": "10:00"})
    dw = _born("add_meeting", {"title": "Piano lesson"})
    ag.apply_action("add_meeting", {"title": "Piano lesson", "date": "not a date at all", "repeat": "nonsense"})
    ag.apply_action("add_meeting", {"title": ""})          # refused: no title
    assert _met(dw) is not True


def test_a_move_without_a_new_day_needs_THIS_move(ag):
    ag.apply_action("add_meeting", {"title": "Yoga", "date": AHEAD, "startTime": "18:00"})
    dw = _born("move_meeting", {"title": "Yoga", "newTime": "18:00"})
    assert _met(dw) is False, "a Yoga already at 18:00 met the end state of a move that has not run"
    # A move to where the row already is moves nothing (2.1725): refused `no_change`, and its end state stays unmet —
    # never «Done.» over a row that was already there.
    assert said("move_meeting", {"title": "Yoga", "newTime": "18:00"}).get("error") == "no_change"
    assert _met(dw) is False
    said("move_meeting", {"title": "Yoga", "newTime": "18:30"})
    dw2 = _born("move_meeting", {"title": "Yoga", "newTime": "18:00"})
    assert _met(dw2) is False
    said("move_meeting", {"title": "Yoga", "newTime": "18:00"})
    assert _met(dw2) is True, "THIS move ran and its end state is met"


def test_a_cancel_is_met_when_the_occurrence_is_gone_and_only_then(ag):
    ag.apply_action("add_meeting", {"title": "Haircut", "date": AHEAD, "startTime": "12:00"})
    dw = _born("cancel_meeting", {"title": "Haircut"})
    assert _met(dw) is False
    said("cancel_meeting", {"title": "Haircut"})
    assert _met(dw) is True


def test_a_cancel_of_one_day_of_a_series_reads_that_day(ag):
    ag.apply_action("add_meeting", {"title": "Flute", "date": AHEAD, "startTime": "17:00", "repeat": "weekly"})
    from widgets import store
    first = store.load("agenda", {})["meetings"][0]["date"]
    dw = _born("cancel_meeting", {"title": "Flute", "date": first})
    assert _met(dw) is False
    said("cancel_meeting", {"title": "Flute", "date": first})
    assert _met(dw) is True, "one day of the series went and the rest stays: that is the end state"


def test_an_edit_is_met_by_THIS_edit(ag):
    ag.apply_action("add_meeting", {"title": "Lunch with Ana", "date": AHEAD, "startTime": "14:00"})
    dw = _born("update_meeting", {"title": "Lunch with Ana", "newTitle": "Lunch with Ana and Luis"})
    assert _met(dw) is False
    said("update_meeting", {"title": "Lunch with Ana", "newTitle": "Lunch with Ana and Luis"})
    assert _met(dw) is True


def test_a_notice_is_not_met_by_the_default_notice_every_row_carries(ag):
    ag.apply_action("add_meeting", {"title": "Accountant", "date": AHEAD, "startTime": "16:00"})
    from widgets import store
    assert store.load("agenda", {})["meetings"][0].get("remindAt"), "precondition: the default notice is set"
    dw = _born("set_reminder", {"title": "Accountant", "at": "15:00"})
    assert _met(dw) is False, "the default notice met the end state of a set_reminder that has not run"
    said("set_reminder", {"title": "Accountant", "at": "15:00"})
    assert _met(dw) is True


def test_a_task_is_met_by_a_NEW_task_not_by_the_one_already_done(ag):
    ag.apply_action("add_task", {"title": "Buy bread"})
    dw = _born("add_task", {"title": "Buy bread"})
    assert _met(dw) is False, "yesterday's «Buy bread» met the end state of an add that has not run"
    ag.apply_action("add_task", {"title": "Buy bread"})
    assert _met(dw) is True


def test_a_task_the_card_turns_into_an_appointment_is_still_met(ag):
    """A dated task that asks for a notice is written as an agenda item (V2-781 T515): the end state is met there."""
    payload = {"title": "Renew passport", "date": AHEAD, "remind": f"{AHEAD} 09:00"}
    dw = _born("add_task", payload)
    assert _met(dw) is False
    ag.apply_action("add_task", payload)
    assert _met(dw) is True


def test_the_id_the_call_named_meets_the_end_state(ag):
    """The card may rewrite a title before it stores it (V2-781); the end state no longer reads words at all: the
    call names its row by `meetingId` (V2-965), and the record keeps that id as `askedId`."""
    ag.apply_action("add_meeting", {"title": "Piano", "date": AHEAD, "startTime": "17:00"})
    named = {"meetingId": mid("Piano"), "newTime": "18:30"}
    dw = _born("move_meeting", named)
    ag.apply_action("move_meeting", named)
    from widgets import store
    log = store.load("agenda", {}).get("writes") or []
    assert log and log[-1]["askedId"] == named["meetingId"] and log[-1]["title"] == "Piano", log
    writes_clause = [c for c in dw.get("all", [dw]) if c.get("collection") == "writes"]
    from nucleo.circuit import verify
    assert writes_clause and verify.check({"all": writes_clause}) is True


def test_the_record_is_bounded(ag):
    from widgets.agenda import writes
    db = {}
    for i in range(writes.KEEP + 15):
        writes.note(db, "add_meeting", {"title": f"t{i}"})
    assert len(db["writes"]) == writes.KEEP and db["writes"][-1]["title"] == f"t{writes.KEEP + 14}"
    assert len({e["id"] for e in db["writes"]}) == writes.KEEP


@pytest.mark.parametrize("difference", [{"repeat": "yearly"}, {"startTime": "11:00"}, {"repeat": "monthly"}])
def test_an_add_requires_the_properties_that_were_ordered(ag, difference):
    actual = {"title": "Inspection", "date": AHEAD, "startTime": "10:00"}
    asked = _born("add_meeting", {**actual, **difference})
    expected = _born("add_meeting", actual)
    ag.apply_action("add_meeting", actual)
    assert _met(expected) is True
    assert _met(asked) is False


def test_a_series_owes_its_first_occurrence_and_its_whole_rule(ag):
    first = _dt.date.fromisoformat(AHEAD) + _dt.timedelta(days=1)
    day = first.weekday()
    actual = {"title": "Training", "date": AHEAD + "T11:00", "repeat": "weekly", "days": [day],
              "interval": 2, "until": (first + _dt.timedelta(days=60)).isoformat()}
    expected = _born("add_meeting", actual)
    others = [_born("add_meeting", {**actual, **change}) for change in
              ({"interval": 1}, {"days": [day, (day + 1) % 7]}, {"until": ""})]
    ag.apply_action("add_meeting", actual)
    assert ag.load_db()["meetings"][0]["date"] == first.isoformat()
    assert _met(expected) is True
    assert all(_met(dw) is False for dw in others)


def test_an_old_matching_meeting_and_a_new_write_elsewhere_cannot_combine(ag):
    actual = {"title": "Training", "date": AHEAD, "time": "11:00"}
    ag.apply_action("add_meeting", actual)
    expected = _born("add_meeting", actual)
    ag.apply_action("add_meeting", {**actual, "time": "14:00"})
    assert len(ag.load_db()["writes"]) == 2
    assert _met(expected) is False


@pytest.mark.parametrize("change", [{"endTime": "12:00"}, {"duration": 120}])
def test_an_existing_twin_cannot_attest_a_longer_slot(ag, change):
    actual = {"title": "Training", "date": AHEAD, "startTime": "10:00"}
    ag.apply_action("add_meeting", actual)
    expected = _born("add_meeting", {**actual, **change})
    ag.apply_action("add_meeting", {**actual, **change})
    assert ag.load_db()["meetings"][0]["endTime"] == "11:00"
    assert _met(expected) is False


def test_a_suggestion_cannot_replace_an_explicit_instant(ag):
    import time
    slot = {"date": AHEAD, "startTime": "09:00", "endTime": "09:45", "at": time.time()}
    ag.store.save("agenda", {**ag.load_db(), "proposed": slot})
    actual = {"title": "Practice", "date": AHEAD + "T11:00"}
    expected = _born("add_meeting", actual)
    ag.apply_action("add_meeting", actual)
    assert ag.load_db()["meetings"][0]["startTime"] == "11:00"
    assert _met(expected) is True
    suggested = {"title": "Training"}
    expected = _born("add_meeting", suggested)
    assert ag.load_db()["proposed"] == slot
    ag.apply_action("add_meeting", suggested)
    assert "proposed" not in ag.load_db()
    assert _met(expected) is True


def test_a_suggested_end_yields_to_an_explicit_duration(ag):
    import time
    slot = {"date": AHEAD, "startTime": "09:00", "endTime": "09:45", "at": time.time()}
    ag.store.save("agenda", {**ag.load_db(), "proposed": slot})
    actual = {"title": "Training", "duration": 30}
    expected = _born("add_meeting", actual)
    original = _born("add_meeting", {"title": "Training"})
    ag.apply_action("add_meeting", actual)
    assert ag.load_db()["meetings"][0]["endTime"] == "09:30"
    assert _met(expected) is True
    assert _met(original) is False


def test_a_long_duration_keeps_every_digit(ag):
    actual = {"title": "Shift", "date": AHEAD, "startTime": "01:00", "duration": 1080}
    expected = _born("add_meeting", actual)
    ag.apply_action("add_meeting", actual)
    assert ag.load_db()["meetings"][0]["endTime"] == "19:00"
    assert _met(expected) is True


@pytest.mark.parametrize("flag", ["allDay", "all_day"])
def test_an_explicit_all_day_request_is_stronger_than_an_omitted_hour(ag, flag):
    actual = {"title": "Training", "date": AHEAD}
    ag.apply_action("add_meeting", {**actual, "startTime": "10:00"})
    explicit = {**actual, flag: True}
    required = _born("add_meeting", explicit)
    unspecified = _born("add_meeting", actual)
    ag.apply_action("add_meeting", explicit)
    assert _met(unspecified) is True
    assert _met(required) is False
    distinct = {**explicit, "title": "Closure"}
    expected = _born("add_meeting", distinct)
    ag.apply_action("add_meeting", distinct)
    assert _met(expected) is True
