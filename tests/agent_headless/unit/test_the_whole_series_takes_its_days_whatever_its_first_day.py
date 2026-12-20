"""«Get rid of the piano completely, the whole series» leaves no day of it behind (agenda-everyday-edits EN, 2026-10-14).

Sandbox 20261014-121305-en: a day was detached from the series (`fromSeries` = the series' first day), then an
undated move shifted the series' first day, the link broke, and the whole-series cancel deleted the series and left
the detached Wednesday standing — answered «Done.». A detached day of the one series the call names is that
series' day whatever its first day became; and if a day of it is still in the calendar after «the whole series»,
the action says so instead of succeeding.

Store isolated by the root conftest; the scheduler and Google replaced by recorders (the same fixture as
`test_the_everyday_agenda_edits.py`).
"""
from __future__ import annotations
from tests.browser.unit.agenda.door import said  # noqa: E402

import datetime as dt

from tests.agent_headless.unit.test_the_everyday_agenda_edits import _isolated, _next  # noqa: F401
from widgets.agenda import data as agenda, series_days

TUE = _next(1)


def _piano_with_a_moved_day_and_a_moved_series():
    agenda.apply_action("add_meeting", {"title": "Abril's piano lesson", "date": TUE.isoformat(),
                                        "startTime": "17:00", "endTime": "18:00", "repeat": "weekly",
                                        "until": (TUE + dt.timedelta(weeks=12)).isoformat()})
    wed = (TUE + dt.timedelta(days=1)).isoformat()
    said("move_meeting", {"title": "Abril's piano lesson", "date": TUE.isoformat(), "newDate": wed})
    # The undated re-send used to move the SERIES and break the link; since a reference by title takes the row the
    # conversation is on (e7079a73) it lands on the detached day instead, so the broken link is set up directly.
    # The series' first day goes to the THURSDAY: on the detached Wednesday at the same hour it would be the same
    # appointment by `sweep.dup_key` (title, day, hour), and `with_copies` would take the day as a copy, never as a day
    # of the series — the link this file is about would not be what removes it.
    from widgets import store
    from widgets.agenda import sweep
    db = agenda.load_db()
    ser0 = next(m for m in db["meetings"] if isinstance(m.get("repeat"), dict))
    ser0["date"] = (TUE + dt.timedelta(days=2)).isoformat()
    store.save("agenda", db)
    rows = agenda.load_db()["meetings"]
    ser = next(m for m in rows if isinstance(m.get("repeat"), dict))
    one = next(m for m in rows if m.get("fromSeries"))
    assert one["fromSeries"] != ser["date"], "the scene needs the broken link it reproduces"
    assert sweep.dup_key(one) != sweep.dup_key(ser), "the detached day must not be a copy of the series' row"


def _piano_rows():
    return [m for m in agenda.load_db()["meetings"] if "piano" in m["title"].lower()]


def test_the_whole_series_takes_a_day_whose_first_day_link_went_stale():
    _piano_with_a_moved_day_and_a_moved_series()
    res = said("cancel_meeting", {"title": "Abril's piano lesson", "whole": True})
    assert res.get("ok") is not False, res
    assert not _piano_rows()


def test_a_day_left_behind_is_a_failure_he_hears(monkeypatch):
    """The claim is checked against the calendar: a link the matcher misses still cannot pass as «done»."""
    _piano_with_a_moved_day_and_a_moved_series()
    monkeypatch.setattr(series_days, "series_of", lambda row, series: None)
    res = said("cancel_meeting", {"title": "Abril's piano lesson", "whole": True})
    assert res.get("ok") is False and res.get("error") == "series_left_behind", res
    assert "piano" in res["message"].lower() and res["message"] != "series_left_behind"


def test_another_appointment_with_a_different_title_is_never_a_day_of_the_series():
    _piano_with_a_moved_day_and_a_moved_series()
    agenda.apply_action("add_meeting", {"title": "Dentist", "date": TUE.isoformat(), "startTime": "10:00"})
    said("cancel_meeting", {"title": "Abril's piano lesson", "whole": True})
    assert [m["title"] for m in agenda.load_db()["meetings"]] == ["Dentist"]


def _two_series():
    from widgets.agenda import edit
    first = {"meetingId": "one", "date": TUE.isoformat(), "title": "Choir", "startTime": "10:00",
             "repeat": {"freq": "weekly"}}
    other = {**first, "meetingId": "two", "title": "Reading", "startTime": "12:00", "repeat": {"freq": "weekly"}}
    db = {"meetings": [first, other]}
    for parent in (first, other):
        moved = edit.detach(db, parent, TUE.isoformat())
        moved.update(meetingId="day-" + parent["meetingId"], date=(TUE + dt.timedelta(days=2)).isoformat())
        db["meetings"].append(moved)
    return db


def test_a_whole_series_does_not_take_another_series_moved_day():
    from widgets.agenda import sweep
    db = _two_series()
    result, _ = sweep.cancel_meeting(db, {"meetingId": "one", "whole": True})
    assert result["ok"] and not result.get("left")
    assert [m["meetingId"] for m in db["meetings"]] == ["two", "day-two"]


def test_a_cut_does_not_take_a_day_of_another_series_with_the_same_start():
    from widgets.agenda import sweep
    db = _two_series()
    sweep.cancel_meeting(db, {"meetingId": "one", "from": (TUE + dt.timedelta(days=1)).isoformat()})
    assert [m["meetingId"] for m in db["meetings"]] == ["one", "two", "day-two"]


def test_a_series_can_move_and_change_names_without_changing_its_days():
    from widgets.agenda import sweep
    db = _two_series()
    db["meetings"][0].update(title="Reading", date=(TUE + dt.timedelta(days=1)).isoformat())
    result, _ = sweep.cancel_meeting(db, {"meetingId": "one", "whole": True})
    assert not result.get("left")
    assert [m["meetingId"] for m in db["meetings"]] == ["two", "day-two"]


def test_a_legacy_day_of_unknown_parent_never_authorizes_deletion():
    from widgets.agenda import sweep
    db = _two_series()
    db["meetings"][2].pop("fromSeriesId", None)
    db["meetings"][1]["title"] = "Choir"
    result, _ = sweep.cancel_meeting(db, {"meetingId": "one", "whole": True})
    assert result["ok"] is False
    assert len(db["meetings"]) == 4


def test_coincident_days_of_different_series_are_not_duplicate_rows():
    from widgets.agenda import sweep
    db = _two_series()
    a, b = db["meetings"][2:]
    b.update(title=a["title"], startTime=a["startTime"])
    assert sweep.with_copies(db, [a]) == [a]


def test_coincident_series_do_not_share_children():
    from widgets.agenda import sweep
    db = _two_series()
    db["meetings"][1].update(title="Choir", startTime="10:00", repeat={"freq": "monthly"})
    sweep.cancel_meeting(db, {"meetingId": "one", "whole": True})
    assert [m["meetingId"] for m in db["meetings"]] == ["two", "day-two"]


def test_a_moved_day_that_became_its_own_series_is_independent():
    from widgets.agenda import sweep
    db = _two_series()
    db["meetings"][2]["repeat"] = {"freq": "daily"}
    result, _ = sweep.cancel_meeting(db, {"meetingId": "one", "whole": True})
    assert not result.get("left")
    assert [m["meetingId"] for m in db["meetings"]] == ["two", "day-one", "day-two"]


def test_a_legacy_day_can_have_a_new_title():
    from widgets.agenda import sweep
    db = _two_series()
    db["meetings"][2].pop("fromSeriesId", None)
    db["meetings"][2]["title"] = "Practice"
    result, _ = sweep.cancel_meeting(db, {"meetingId": "one", "whole": True})
    assert not result["ok"] and len(db["meetings"]) == 4
