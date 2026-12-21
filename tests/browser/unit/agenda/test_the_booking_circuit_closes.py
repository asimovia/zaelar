"""The booking circuit closes: find → book it → move → cancel → put it back (demo passes 108-109, C2-C4, 2026-10-05).

C2 «find me a free 45 minutes tomorrow afternoon… after my last meeting» and C3 «ok book it»: the slot that was
found lived only in the spoken reply, so when the reply went wrong the booking invented 11:45 — beside a 15:00 the
card knew about. The card now KEEPS the slot it found and «book it» with no hour takes it; a booking over another
appointment says so; «the afternoon» is a window, not 08:00; and a cancellation — one appointment, one day of a
series, or the end of a series — goes to a trash that `restore_meeting` brings back as it was.
"""
from __future__ import annotations
from tests.browser.unit.agenda.door import said  # noqa: E402

import pytest


@pytest.fixture
def ag(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data as _d
    for t, s, e in (("Weekly review", "09:00", "09:30"), ("Product meeting", "11:00", "12:00"),
                    ("Architecture", "15:00", "16:00")):
        _d.apply_action("add_meeting", {"title": t, "date": "2026-10-06", "startTime": s, "endTime": e})
    return _d


def _rows(ag, title):
    from widgets import store
    return [m for m in store.load("agenda", {}).get("meetings", []) if m["title"] == title]


def test_the_afternoon_is_a_window(ag):
    got = ag.apply_action("find_free", {"date": "2026-10-06", "duration_min": 45, "from": "afternoon"})
    assert got["window"][0] == "12:00", got
    assert ag.apply_action("find_free", {"date": "2026-10-06", "from": "tarde"})["window"][0] == "12:00"
    assert ag.apply_action("find_free", {"date": "2026-10-06", "from": "00:00"})["window"][0] == "00:00", \
        "midnight is a time, not «no time»"


def test_the_part_of_day_under_another_key_is_the_window(ag):
    """Pass 111, C2: the model sent `{"period": "afternoon", "duration": 45}` and the window was the whole day."""
    got = ag.apply_action("find_free", {"date": "2026-10-06", "period": "afternoon", "duration": 45})
    assert got["window"][0] == "12:00", got


def test_after_last_false_is_false(ag):
    got = ag.apply_action("find_free", {"date": "2026-10-06", "duration_min": 45, "from": "12:00", "after_last": "false"})
    assert got["free"][0]["first_fit"] == "12:00-12:45", got


def test_book_it_takes_the_slot_that_was_found(ag):
    got = ag.apply_action("find_free", {"date": "2026-10-06", "duration_min": 45, "from": "12:00", "after_last": True})
    assert got["free"][0]["first_fit"] == "16:00-16:45", got
    r = ag.apply_action("add_meeting", {"title": "Catch up with Rowan"})
    assert r.get("ok") is not False, r
    row = _rows(ag, "Catch up with Rowan")[0]
    assert (row["date"], row["startTime"], row["endTime"]) == ("2026-10-06", "16:00", "16:45"), row


def test_an_hour_he_says_beats_the_slot_found(ag):
    ag.apply_action("find_free", {"date": "2026-10-06", "duration_min": 45, "from": "12:00", "after_last": True})
    ag.apply_action("add_meeting", {"title": "Call", "date": "2026-10-06", "startTime": "18:00"})
    assert _rows(ag, "Call")[0]["startTime"] == "18:00"


def test_a_stale_slot_is_not_taken(ag, monkeypatch):
    ag.apply_action("find_free", {"date": "2026-10-06", "duration_min": 45, "from": "12:00", "after_last": True})
    db = ag.load_db()
    db["proposed"]["at"] -= 3600
    from widgets import store
    store.save("agenda", db)
    r = ag.apply_action("add_meeting", {"title": "Later thing"})
    assert not _rows(ag, "Later thing") or _rows(ag, "Later thing")[0].get("startTime") != "16:00", r


def test_a_booking_over_another_appointment_says_so(ag):
    r = ag.apply_action("add_meeting", {"title": "Dentist", "date": "2026-10-06", "startTime": "11:30",
                                        "endTime": "12:15"})
    assert [c["title"] for c in r.get("clashes") or []] == ["Product meeting"], r


def test_a_cancelled_appointment_comes_back(ag):
    said("cancel_meeting", {"title": "Architecture", "date": "2026-10-06"})
    assert not _rows(ag, "Architecture")
    r = ag.apply_action("restore_meeting", {})
    assert r.get("ok") is not False, r
    row = _rows(ag, "Architecture")[0]
    assert (row["date"], row["startTime"], row["endTime"]) == ("2026-10-06", "15:00", "16:00")
    assert ag.apply_action("restore_meeting", {}).get("ok") is False, "the trash is empty now"


def test_a_skipped_day_of_a_series_comes_back(ag):
    ag.apply_action("add_meeting", {"title": "Flute", "date": "2026-10-08", "startTime": "18:00", "repeat": "weekly"})
    said("cancel_meeting", {"title": "Flute", "date": "2026-10-15"})
    assert "2026-10-15" in _rows(ag, "Flute")[0]["repeat"].get("skip", [])
    ag.apply_action("restore_meeting", {"title": "flute"})
    assert "2026-10-15" not in (_rows(ag, "Flute")[0]["repeat"].get("skip") or [])


def test_a_series_cut_short_comes_back(ag):
    ag.apply_action("add_meeting", {"title": "Piano", "date": "2026-10-07", "startTime": "17:00", "repeat": "weekly",
                                    "until": "2027-06-30"})
    said("cancel_meeting", {"title": "Piano", "from": "2027-01-01"})
    assert _rows(ag, "Piano")[0]["repeat"]["until"] == "2026-12-31"
    ag.apply_action("restore_meeting", {})
    assert _rows(ag, "Piano")[0]["repeat"]["until"] == "2027-06-30"


def test_the_manifest_declares_the_restore():
    import json
    from pathlib import Path
    import widgets.agenda as pkg
    acts = json.loads((Path(pkg.__file__).parent / "manifest.json").read_text("utf-8"))["actions"]
    assert "restore_meeting" in acts and acts["restore_meeting"].get("confirm") is False


def test_a_stretch_asked_by_its_length_searches_the_stretch(ag):
    """Pass 115, R3: «five days in her vacation where i'm free» came as find_free {date: first day, duration_min:
    7200, note: «… (20 dic 2026 – 4 ene 2027)»} — no `until`, the stretch in words — and ONE day was searched."""
    ag.apply_action("add_meeting", {"title": "Vacation", "date": "2026-12-20", "endDate": "2027-01-04", "allDay": True})
    got = ag.apply_action("find_free", {"date": "2026-12-20", "duration_min": "7200", "note": "cinco días seguidos"})
    assert (got.get("from"), got.get("until")) == ("2026-12-20", "2027-01-04"), got
    got = ag.apply_action("find_free", {"date": "2026-11-02", "duration_min": 4320})
    assert (got.get("from"), got.get("until")) == ("2026-11-02", "2026-11-04"), "three days asked, three searched"


@pytest.mark.parametrize("bounds", [{"from": "15:00", "to": "16:00"}, {"until": "2026-10-09"}])
def test_a_search_without_a_single_fit_retires_the_previous_proposal(ag, bounds):
    day = {"date": "2026-10-06"}
    assert ag.apply_action("find_free", day)["free"]
    assert ag.load_db().get("proposed")
    assert ag.apply_action("find_free", {**day, **bounds})["ok"]
    assert not ag.load_db().get("proposed")


def _series(mid):
    return {"meetingId": mid, "title": "Choir", "date": "2027-01-04",
            "repeat": {"freq": "weekly", "skip": ["2027-01-11", "2027-01-18"], "until": "2027-03-01"}}


@pytest.mark.parametrize("kind", ["skip", "cut"])
def test_series_undo_follows_the_original_id(monkeypatch, kind):
    from widgets.agenda import data, meeting_trash
    patched = []
    monkeypatch.setattr(data.gcal, "patch_google", lambda row: patched.append(row["meetingId"]))
    other, target = _series("first"), _series("second")
    db = {"meetings": [other, target]}
    meeting_trash.put(db, kind, [target], day="2027-01-11", until_before="2027-05-01")
    target["title"] = "New name"
    result = meeting_trash.restore(db, {})
    assert result["ok"] and result["restored"] == 1
    assert other == _series("first") and patched == ["second"]
    assert meeting_trash.head(db) is None
    if kind == "skip":
        assert target["repeat"]["skip"] == ["2027-01-18"]
    else:
        assert target["repeat"]["until"] == "2027-05-01"


@pytest.mark.parametrize("case", ["missing", "no_id", "duplicate", "changed_end", "already_restored", "moved",
                                   "frequency", "missing_end", "moved_cut"])
def test_a_stale_series_undo_keeps_the_whole_entry(monkeypatch, case):
    import copy
    from widgets.agenda import data, meeting_trash
    patched = []
    monkeypatch.setattr(data.gcal, "patch_google", lambda row: patched.append(row["meetingId"]))
    first, second = _series("first"), _series("second")
    db = {"meetings": [first, second]}
    if case in ("changed_end", "frequency", "missing_end", "moved_cut"):
        meeting_trash.put(db, "cut", [second], until_before="2027-05-01")
        if case == "changed_end":
            second["repeat"]["until"] = "2027-02-01"
        if case == "frequency":
            second["repeat"]["freq"] = "daily"
        if case == "missing_end":
            db["meetingTrash"][-1].pop("until_before")
        if case == "moved_cut":
            second["date"] = "2027-01-05"
    else:
        if case == "no_id":
            second.pop("meetingId")
        meeting_trash.put(db, "skip", [first, second], day="2027-01-11")
        if case == "missing":
            db["meetings"].pop()
        if case == "duplicate":
            db["meetings"].append(copy.deepcopy(second))
        if case == "already_restored":
            second["repeat"]["skip"] = []
        if case == "moved":
            second["date"] = "2027-01-05"
    before = copy.deepcopy(db)
    assert meeting_trash.restore(db, {})["ok"] is False
    assert db == before and not patched


def test_an_unchanged_end_does_not_cover_the_real_cut(monkeypatch):
    from widgets.agenda import data, meeting_trash
    monkeypatch.setattr(data.gcal, "patch_google", lambda row: True)
    row = _series("only")
    db = {"meetings": [row]}
    meeting_trash.put(db, "cut", [row], until_before="")
    meeting_trash.put(db, "cut", [row], until_before=row["repeat"]["until"])
    assert meeting_trash.restore(db, {})["ok"]
    assert "until" not in row["repeat"] and not meeting_trash.head(db)


@pytest.mark.parametrize("title", ["Studio review", "Revisión de estudio"])
def test_a_choice_of_slots_needs_the_selected_time_and_moves_by_identity(ag, title):
    day = "2026-10-06"
    before = ag.load_db()["meetings"]
    found = ag.apply_action("find_free", {"date": day, "duration_min": 45, "from": "12:00"})
    assert [s["first_fit"] for s in found["free"]] == ["12:00-12:45", "16:00-16:45"]
    assert not found["booked"] and ag.load_db()["meetings"] == before
    assert ag.apply_action("add_meeting", {"title": title})["ok"] is False
    assert ag.load_db()["meetings"] == before
    booked = ag.apply_action("add_meeting", {"title": title, "date": day, "startTime": "16:00", "endTime": "16:45"})
    assert booked.get("ok") is not False and not ag.load_db().get("proposed")
    mid = booked["id"]
    assert booked["stored"]["meetingId"] == mid
    moved = ag.apply_action("move_meeting", {"meetingId": mid, "newTime": "16:30"})
    assert moved.get("ok") is not False
    row, = _rows(ag, title)
    assert (row["meetingId"], row["date"], row["startTime"], row["endTime"]) == (mid, day, "16:30", "17:15")


def test_a_slot_taken_since_the_search_is_not_a_free_choice(ag):
    day = "2026-10-06"
    ag.apply_action("find_free", {"date": day, "duration_min": 45, "after_last": True})
    from widgets import store
    db = ag.load_db()
    db["meetings"].append({"title": "Overlap", "date": day, "startTime": "16:20", "endTime": "16:30"})
    store.save("agenda", db)
    assert ag.apply_action("add_meeting", {"title": "Training"})["ok"] is False
    assert not _rows(ag, "Training")
    assert ag.apply_action("add_meeting", {"title": "Holiday", "date": day, "allDay": True}).get("ok") is not False
    assert _rows(ag, "Holiday")[0]["allDay"]


@pytest.mark.parametrize("hour", ["8:00", "08h00", "08:15", "08:35"])
def test_a_booking_inside_an_offer_retires_it_even_with_another_clock_format(ag, hour):
    day = "2026-10-06"
    ag.apply_action("find_free", {"date": day, "from": "08:00", "to": "09:00", "duration_min": 30})
    ag.apply_action("add_meeting", {"title": "Practice", "date": day, "startTime": hour, "endTime": "08:50"})
    assert _rows(ag, "Practice") and not ag.load_db().get("proposed")
    ag.apply_action("add_meeting", {"title": "Holiday", "date": day})
    assert _rows(ag, "Holiday")[0]["allDay"]


def test_a_dated_all_day_entry_never_selects_among_available_hours(ag):
    day = "2026-10-06"
    assert len(ag.apply_action("find_free", {"date": day})["free"]) > 1
    ag.apply_action("add_meeting", {"title": "Fair", "date": day})
    assert _rows(ag, "Fair")[0]["allDay"]
