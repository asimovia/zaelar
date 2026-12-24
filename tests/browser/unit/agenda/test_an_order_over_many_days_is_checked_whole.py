"""V2-980-T10 — an order over many days is checked whole before anything is touched, and undone part by part.

Four gaps the review of the one-row change found (asimovia/zaelar#1002):
  · the undo of a cleared window that fails half way leaves the entry whole, so a second undo creates in Google again
    what the first already put back;
  · several rows cut «from a day» answered «nothing changed» after the others had already been cut;
  · `whole` was read four ways, and `whole: "false"` with a day removed our own whole series;
  · one day inside a plain stretch («remove Tuesday from my holidays») was answered «it is not on that day».
Every Google call goes to the fake provider of the one-row test."""
from __future__ import annotations

import pytest

from tests.browser.unit.agenda.test_a_google_series_is_one_appointment import (  # noqa: F401 — fixtures
    DAYS, M, WK, _inst, _pull, _rows, _stored, ag, google)

SERIES = {"title": "Piano", "date": WK[0], "startTime": "15:00", "endTime": "16:00", "meetingId": "own1",
          "repeat": {"freq": "weekly", "interval": 1, "days": [3], "until": WK[-1]}}


def _creates(google, title):
    return [c for c in google.calls if c[0] == "create" and c[1].get("summary") == title]


def test_a_window_undo_that_fails_half_way_never_puts_the_same_thing_back_twice(ag, google):
    from widgets import store
    dentist = {"title": "Dentista", "date": WK[0], "startTime": "10:00", "endTime": "11:00", "meetingId": "den",
               "source": "google", "googleId": "den1", "googleCalendarId": "cal"}
    _stored(ag, [dict(SERIES), dentist])
    assert ag.apply_action("clear_range", {"from": WK[0], "to": WK[0]}).get("ok") is not False
    db = ag.load_db()
    db["meetings"][0]["repeat"]["freq"] = "daily"              # the series changed since: its skip cannot come back
    store.save("agenda", db)
    first = ag.apply_action("restore_meeting", {"title": ""})
    assert first.get("ok") is False, first
    assert len(_creates(google, "Dentista")) == 1, "the dentist is back once"
    ag.apply_action("restore_meeting", {"title": ""})
    assert len(_creates(google, "Dentista")) == 1, "a second undo never creates it again"


def test_several_rows_cut_from_a_day_are_all_checked_before_any_is_cut(ag, google):
    google.rule = ["RRULE:FREQ=DAILY;COUNT=16", "RDATE;VALUE=DATE:20270301"]
    ours = {**SERIES, "googleSeriesId": "ownS", "googleCalendarId": "cal"}     # our series, in Google too
    _stored(ag, [ours], _pull([_inst(M, d) for d in DAYS]))
    ids = [m["meetingId"] for m in _rows(ag)]
    r = ag.apply_action("cancel_meeting", {"meetingIds": ids, "from": DAYS[10]})
    assert r.get("ok") is False and "No he cambiado nada" in str(r), r
    own = next(m for m in _rows(ag) if m["title"] == "Piano")
    assert own["repeat"]["until"] == WK[-1], "our own series was not cut either"
    assert not [c for c in google.calls if c[0] in ("set_rule", "patch")], google.calls


def test_whole_false_with_a_day_takes_that_day_of_our_own_series_only(ag, google):
    _stored(ag, [dict(SERIES)])
    r = ag.apply_action("cancel_meeting", {"meetingId": "own1", "date": WK[2], "whole": "false"})
    assert r.get("ok") is not False, r
    (own,) = _rows(ag)
    assert own["repeat"].get("skip") == [WK[2]], own


def test_whole_is_read_in_one_place():
    from widgets.agenda import reach
    assert [reach.whole(p) for p in ({"whole": "false"}, {"whole": False}, {"whole": "sí"}, {"all": True}, {})] == \
        [False, False, True, True, False]


def test_one_day_inside_a_plain_stretch_is_said_as_it_is_and_nothing_goes(ag, google):
    _stored(ag, [{"title": "Vacaciones", "date": DAYS[0], "endDate": DAYS[-1], "allDay": True, "meetingId": "hol"}])
    r = ag.apply_action("cancel_meeting", {"meetingId": "hol", "date": DAYS[3]})
    assert r.get("ok") is False, r
    said = str(r.get("error") or r.get("detail") or "")
    assert "no cae" not in said and "is not on that day" not in said, said
    assert DAYS[0] in said and DAYS[-1] in said and "whole" in said and "endDate" in said, said
    assert len(_rows(ag)) == 1 and google.calls == []


# ── a trip named by one of its days, in either shape (V2-980-T10, the Lisbon trip) ─────────────────────────────────
def _trip(ag, shape):
    if shape == "row":
        _stored(ag, [{"title": "Viaje", "date": DAYS[0], "endDate": DAYS[4], "allDay": True, "meetingId": "trip"}])
    else:
        _stored(ag, pulled=_pull([_inst(M, d, "Viaje") for d in DAYS[:5]]))
    (row,) = _rows(ag)
    return row["meetingId"]


@pytest.mark.parametrize("shape", ["row", "fold"])
def test_a_trip_named_by_its_first_day_is_one_question_in_either_shape_and_goes_whole_on_yes(ag, google, shape):
    tid = _trip(ag, shape)
    r = ag.apply_action("cancel_meeting", {"meetingId": tid, "date": DAYS[0]})
    assert r.get("ok") is False and "stretch_is_one" in str(r), r
    assert "whole" in str(r) and google.calls == [] and len(_rows(ag)) == 1, (r, google.calls)
    assert ag.apply_action("cancel_meeting", {"meetingId": tid, "date": DAYS[0], "whole": True}).get("ok") is not False
    assert _rows(ag) == [], "the whole trip goes on the yes"
    assert google.calls == ([("delete", M)] if shape == "fold" else []), google.calls


def test_only_one_day_of_a_folded_trip_is_said_as_such_and_takes_that_day(ag, google):
    tid = _trip(ag, "fold")
    r = ag.apply_action("cancel_meeting", {"meetingId": tid, "date": DAYS[0], "whole": False})
    assert r.get("ok") is not False, r
    assert google.calls == [("delete", f"{M}_{DAYS[0].replace('-', '')}")], google.calls
    (left,) = _rows(ag)
    assert [d["date"] for d in left["googleDays"]] == DAYS[1:5]


@pytest.mark.parametrize("shape", ["row", "fold"])
@pytest.mark.parametrize("day", [2, 4], ids=["inside", "last"])
def test_any_day_of_a_trip_is_the_same_question_and_whole_true_then_takes_all_of_it(ag, google, shape, day):
    tid = _trip(ag, shape)
    r = ag.apply_action("cancel_meeting", {"meetingId": tid, "date": DAYS[day]})
    assert r.get("ok") is False and "stretch_is_one" in str(r), r
    assert google.calls == [] and len(_rows(ag)) == 1
    done = ag.apply_action("cancel_meeting", {"meetingId": tid, "date": DAYS[day], "whole": True})
    assert done.get("ok") is not False, done                  # what our own answer told it to send: never a dead end
    assert _rows(ag) == [], "the whole trip goes"
    assert google.calls == ([("delete", M)] if shape == "fold" else []), google.calls


def test_a_trip_row_is_on_every_one_of_its_days():
    from widgets.agenda import series
    trip = {"title": "Viaje", "date": DAYS[0], "endDate": DAYS[4], "allDay": True}
    assert [series.on(trip, d) for d in DAYS[:6]] == [True] * 5 + [False]


def test_the_door_never_fills_an_absent_whole_so_a_day_of_a_trip_is_never_taken_in_silence(ag):
    from widgets import field_types
    from widgets.agenda import reach
    for sent in ({}, {"whole": None}, {"whole": ""}):
        got = field_types.coerce("agenda", "cancel_meeting", {"meetingId": "trip", "date": DAYS[2], **sent})
        assert "whole" not in got and not reach.only_the_day(got), (sent, got)
    got = field_types.coerce("agenda", "cancel_meeting", {"meetingId": "trip", "date": DAYS[2], "whole": "false"})
    assert got["whole"] is False and reach.only_the_day(got)


@pytest.mark.parametrize("shape", ["row", "fold"])
def test_a_trip_is_said_as_one_event_never_as_every_day(ag, shape):
    """A stretch read by the model as «every day, from … to …» sounded like a series: it asked «the whole series, or
    only the 28th?» about one appointment. It is said as ONE event, in both languages and both shapes."""
    from widgets.agenda import recur
    _trip(ag, shape)
    (m,) = _rows(ag)
    es, en = recur.said(m, "es"), recur.said(m, "en")
    assert "un solo evento" in es and "todos los días" not in es and DAYS[0] in es and DAYS[4] in es, es
    assert "one single event" in en and "every day" not in en, en
