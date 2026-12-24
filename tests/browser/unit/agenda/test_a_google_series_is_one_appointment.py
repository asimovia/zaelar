"""V2-980-T1 — an appointment over several days is ONE thing: stored, shown, removed and synced as one.

Measured (cloud, 2026-12-23): «quítalas de todos los días en que estén puestas» over ONE daily all-day event born in
Google became a question with sixteen dates, asked twice, and nothing removed: the sync stored each instance as a loose
row. The fold (`connectors/calendar/series_fold`) makes the series one row; `widgets/agenda/gseries` removes it as one.
Every Google call goes to a fake provider; `service.merge` is the real one."""
from __future__ import annotations

import datetime as _dt

import pytest

from connectors.calendar import google_calendar as gc
from connectors.calendar import service
from widgets.agenda import gcal

M = "mst16"                                                       # the master of the audited shape
DAYS = [(_dt.date(2027, 1, 4) + _dt.timedelta(days=i)).isoformat() for i in range(16)]


def _inst(master, day, title="Ausencia", orig=None, timed=None):
    """One instance as Google lists it: its id is the master's and the day the RULE gave it, even once moved."""
    nxt = (_dt.date.fromisoformat(day) + _dt.timedelta(days=1)).isoformat()
    ev = {"id": f"{master}_{(orig or day).replace('-', '')}", "summary": title, "recurringEventId": master, "updated": "u1"}
    if timed:
        ev.update(start={"dateTime": f"{day}T{timed}:00+01:00"}, end={"dateTime": f"{day}T{timed[:2]}:59:00+01:00"},
                  originalStartTime={"dateTime": f"{orig or day}T{timed}:00+01:00"})
    else:
        ev.update(start={"date": day}, end={"date": nxt}, originalStartTime={"date": orig or day})
    return ev


def _pull(events=(), deleted=()):
    return {"ok": True, "calendars": [{"id": "cal", "primary": True}],
            "pulled": [("cal", {"events": list(events), "deleted": list(deleted), "next_sync_token": "t"})]}


class _Google:
    """The provider as the agenda calls it: what it was asked, and the master's rule."""
    def __init__(self, rule=("RRULE:FREQ=DAILY;COUNT=16",)):
        self.calls, self.rule, self.patched = [], list(rule), []

    def connected(self, *a, **k):
        return True

    def delete_event(self, m, session=None):
        self.calls.append(("delete", m["googleId"]))
        return {"ok": True}

    def series_rule(self, m):
        self.calls.append(("rule", m["googleId"]))
        return {"ok": True, "recurrence": list(self.rule)}

    def set_series_rule(self, m, rec):
        self.calls.append(("set_rule", list(rec)))
        self.rule = list(rec)
        return {"ok": True}

    def create_event(self, m, cal=""):
        body = gc.meeting_to_event(m)
        self.calls.append(("create", body))
        ev = {"id": "new1", "summary": body["summary"], "start": body["start"], "end": body["end"], "updated": "u9"}
        return {"ok": True, "meeting": gc.event_to_meeting(ev, cal or "cal")}

    def patch_event(self, m, changes):
        body = gc.meeting_to_event(changes)
        self.calls.append(("patch", body))
        self.patched.append(m.get("googleId"))
        return {"ok": True, "meeting": {"googleUpdated": "u2"}}

    def set_series_time(self, m, start, end):
        self.calls.append(("series_time", m["googleId"], start, end))
        return {"ok": True}

    patched: list = []


@pytest.fixture
def ag(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data
    return data


@pytest.fixture
def google(monkeypatch):
    g = _Google()
    monkeypatch.setattr(gcal, "svc", lambda: g)
    return g


def _stored(ag, rows=None, pulled=None):
    """`rows` stored, then one sync pass (`merge`) folds what Google brought; the rows as they now are."""
    from widgets import store
    db = {"meetings": rows or []}
    service.merge(db, pulled or _pull())
    for i, m in enumerate(db["meetings"]):
        m.setdefault("meetingId", f"id{i}")
    store.save("agenda", db)
    return db["meetings"]


def _rows(ag):
    from widgets import store
    return store.load("agenda", {}).get("meetings", [])


# ── the fold ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_sixteen_instances_of_one_master_are_one_stretch():
    db = {"meetings": []}
    res = service.merge(db, _pull([_inst(M, d) for d in DAYS]))
    (row,) = db["meetings"]
    assert (row["googleId"], row["date"], row.get("endDate"), len(row["googleDays"])) == (M, DAYS[0], DAYS[-1], 16)
    assert row["googleDays"][3] == {"date": DAYS[3], "googleId": f"{M}_{DAYS[3].replace('-', '')}", "googleUpdated": "u1"}
    assert res["new_keys"] == [("cal", M)], "a new series is ONE new row"


def test_rows_stored_loose_before_fold_keeping_the_first_id_and_the_notice():
    loose = [{**gc.event_to_meeting(_inst(M, d), "cal"), "meetingId": f"old{i}"} for i, d in enumerate(DAYS)]
    loose[5].update(reminder_id="77", remindAt=f"{DAYS[5]} 09:00")
    db = {"meetings": loose}
    service.merge(db, _pull())
    (row,) = db["meetings"]
    assert (row["meetingId"], row["reminder_id"], row["remindFor"], len(row["googleDays"])) == ("old0", "77", DAYS[5], 16)
    service.merge(db, _pull())                                         # and a second pass changes nothing
    assert len(db["meetings"]) == 1 and db["meetings"][0]["reminder_id"] == "77"


def test_a_day_deleted_in_google_leaves_the_list_and_a_moved_day_is_its_own_row():
    db = {"meetings": []}
    service.merge(db, _pull([_inst(M, d) for d in DAYS]))
    db["meetings"][0]["meetingId"] = "abs"
    moved = _inst(M, "2027-02-01", orig=DAYS[2])
    service.merge(db, _pull([moved], deleted=[f"{M}_{DAYS[1].replace('-', '')}"]))
    fold = next(m for m in db["meetings"] if m.get("googleDays"))
    alone = next(m for m in db["meetings"] if not m.get("googleDays"))
    assert DAYS[1] not in [d["date"] for d in fold["googleDays"]] and DAYS[2] not in [d["date"] for d in fold["googleDays"]]
    assert not fold.get("endDate"), "with a hole it is no stretch any more"
    assert (alone["date"], alone["googleSeriesId"], alone.get("fromSeriesId")) == ("2027-02-01", M, "abs")


def test_two_series_with_one_title_and_two_loose_ones_are_never_joined():
    db = {"meetings": []}
    loose = [{"id": f"l{i}", "summary": "Ausencia", "start": {"date": d}, "end": {"date": d}, "updated": "u"}
             for i, d in enumerate(DAYS[:2])]
    service.merge(db, _pull([_inst("A", d) for d in DAYS[:3]] + [_inst("B", d) for d in DAYS[5:8]] + loose))
    assert sorted(m["googleId"] for m in db["meetings"]) == ["A", "B", "l0", "l1"]


def test_a_weekly_series_is_one_row_drawn_on_its_days_never_as_a_bar(ag):
    weeks = [(_dt.date(2027, 1, 5) + _dt.timedelta(days=7 * i)).isoformat() for i in range(6)]
    (row,) = _stored(ag, pulled=_pull([_inst("W", d, "Coro", timed="19:00") for d in weeks]))
    assert not row.get("endDate") and len(row["googleDays"]) == 6
    from widgets.agenda import recur
    drawn = [m for m in recur.expand([row], "2027-01-01", "2027-03-01", bars=True)]
    assert [m["date"] for m in drawn] == weeks and not any(m.get("endDate") for m in drawn)


# ── removing it ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_whole_stretch_is_one_question_one_call_one_trash_entry_and_comes_back_once(ag, google):
    (row,) = _stored(ag, pulled=_pull([_inst(M, d) for d in DAYS]))
    from widgets.agenda import confirm
    item = confirm.confirm_values("cancel_meeting", {"meetingId": row["meetingId"]})["item"]
    assert item.count("Ausencia") == 1 and " – " in item and "19" in item, item       # named ONCE, first and last
    r = ag.apply_action("cancel_meeting", {"meetingId": row["meetingId"]})           # no scope: a stretch goes whole
    assert r.get("ok") is not False, r
    assert google.calls == [("delete", M)] and _rows(ag) == []
    assert len(ag.load_db()["meetingTrash"]) == 1
    db = ag.load_db()
    service.merge(db, _pull(deleted=[f"{M}_{d.replace('-', '')}" for d in DAYS]))  # Google's read of the deletion
    assert db["meetings"] == []
    from widgets import store
    store.save("agenda", db)
    assert ag.apply_action("restore_meeting", {"title": "Ausencia"}).get("ok") is not False
    (create,) = [c for c in google.calls if c[0] == "create"]
    assert create[1]["start"] == {"date": DAYS[0]} and create[1]["end"] == {"date": "2027-01-20"}, create
    assert "recurrence" not in create[1], "a stretch comes back as ONE event with its real end"
    db = ag.load_db()
    service.merge(db, _pull([{"id": "new1", "summary": "Ausencia", "start": {"date": DAYS[0]},
                              "end": {"date": "2027-01-20"}, "updated": "u9"}]))
    assert len(db["meetings"]) == 1 and db["meetings"][0]["endDate"] == DAYS[-1], db["meetings"]


def test_one_day_takes_that_day_only(ag, google):
    (row,) = _stored(ag, pulled=_pull([_inst(M, d) for d in DAYS]))
    asked = ag.apply_action("cancel_meeting", {"meetingId": row["meetingId"], "date": DAYS[4]})
    assert asked.get("ok") is False and "stretch_is_one" in str(asked) and google.calls == [], asked   # V2-980-T10
    r = ag.apply_action("cancel_meeting", {"meetingId": row["meetingId"], "date": DAYS[4], "whole": False})
    assert r.get("ok") is not False, r
    assert google.calls == [("delete", f"{M}_{DAYS[4].replace('-', '')}")]
    (left,) = _rows(ag)
    assert [d["date"] for d in left["googleDays"]] == DAYS[:4] + DAYS[5:] and not left.get("endDate")


def test_from_a_day_cuts_the_rule_and_the_undo_puts_it_back(ag, google):
    (row,) = _stored(ag, pulled=_pull([_inst(M, d) for d in DAYS]))
    r = ag.apply_action("cancel_meeting", {"meetingId": row["meetingId"], "from": DAYS[10]})
    assert r.get("ok") is not False, r
    assert ("set_rule", ["RRULE:FREQ=DAILY;UNTIL=20270113"]) in google.calls, google.calls
    (left,) = _rows(ag)
    assert [d["date"] for d in left["googleDays"]] == DAYS[:10] and left["endDate"] == DAYS[9]
    assert ag.apply_action("restore_meeting", {"title": "Ausencia"}).get("ok") is not False
    assert google.calls[-1] == ("set_rule", ["RRULE:FREQ=DAILY;COUNT=16"])
    assert [d["date"] for d in _rows(ag)[0]["googleDays"]] == DAYS


def test_a_cut_that_would_leave_an_added_day_behind_is_said_and_changes_nothing(ag, google):
    google.rule = ["RRULE:FREQ=DAILY;COUNT=16", "RDATE;VALUE=DATE:20270301"]
    (row,) = _stored(ag, pulled=_pull([_inst(M, d) for d in DAYS]))
    r = ag.apply_action("cancel_meeting", {"meetingId": row["meetingId"], "from": DAYS[10]})
    assert r.get("ok") is False and "No he cambiado nada" in str(r), r
    assert not [c for c in google.calls if c[0] == "set_rule"] and len(_rows(ag)[0]["googleDays"]) == 16


def test_a_true_series_without_a_scope_is_a_question_and_its_whole_comes_back_with_its_rule(ag, google):
    google.rule = ["RRULE:FREQ=WEEKLY;BYDAY=TU;COUNT=6"]
    weeks = [(_dt.date(2027, 1, 5) + _dt.timedelta(days=7 * i)).isoformat() for i in range(6)]
    (row,) = _stored(ag, pulled=_pull([_inst("W", d, "Coro", timed="19:00") for d in weeks]))
    r = ag.apply_action("cancel_meeting", {"meetingId": row["meetingId"]})
    assert r.get("code") == "series_needs_scope" or "series_needs_scope" in str(r), r   # V2-769: never all of it
    assert google.calls == []
    assert ag.apply_action("cancel_meeting", {"meetingId": row["meetingId"], "whole": True}).get("ok") is not False
    assert google.calls == [("rule", "W"), ("delete", "W")]
    assert ag.apply_action("restore_meeting", {"title": "Coro"}).get("ok") is not False
    (create,) = [c for c in google.calls if c[0] == "create"]
    assert create[1]["recurrence"] == ["RRULE:FREQ=WEEKLY;BYDAY=TU;COUNT=6"], create
    db = ag.load_db()                                     # the master stored, then Google's instances of it: one row
    service.merge(db, _pull([_inst("new1", d, "Coro", timed="19:00") for d in weeks]))
    assert len(db["meetings"]) == 1 and len(db["meetings"][0]["googleDays"]) == 6, db["meetings"]


# ── the two shapes read in the code, red before (V2-980 finding 3) ───────────────────────────────────────────────
def test_one_day_of_a_series_born_in_google_deletes_that_instance_in_google(google):
    gcal.delete_google({"source": "google", "googleId": f"{M}_20270105", "googleSeriesId": M, "googleCalendarId": "cal"})
    assert google.calls == [("delete", f"{M}_20270105")], "THE BUG: the master went, and every day with it"


def test_our_own_series_still_deletes_its_master(google):
    gcal.delete_google({"googleId": "x", "googleSeriesId": "ours", "googleCalendarId": "cal",
                        "repeat": {"freq": "weekly", "days": [1]}})
    assert google.calls == [("delete", "ours")]


@pytest.mark.parametrize("row, end", [
    ({"allDay": True, "date": "2026-12-20", "lastDay": "2027-01-04"}, {"date": "2027-01-05"}),   # stored before
    ({"allDay": True, "date": "2026-12-20", "endDate": "2027-01-04"}, {"date": "2027-01-05"}),
    ({"date": "2026-12-18", "startTime": "18:00", "endDate": "2026-12-20", "endTime": "20:00"}, "2026-12-20T20:00")])
def test_a_stretch_goes_up_with_its_real_end(row, end):
    body = gc.meeting_to_event({"title": "Viaje", **row})
    assert body["end"] == end if isinstance(end, dict) else body["end"]["dateTime"].startswith(end), body


def test_renaming_an_imported_trip_keeps_its_end_in_google(ag, google):
    trip = gc.event_to_meeting({"id": "trip", "summary": "Viaje", "start": {"date": "2027-02-04"},
                                "end": {"date": "2027-02-07"}, "updated": "u"}, "cal")
    assert trip["endDate"] == "2027-02-06" and "lastDay" not in trip, "only endDate is written"
    (row,) = _stored(ag, [trip])
    assert ag.apply_action("update_meeting", {"meetingId": row["meetingId"], "newTitle": "Viaje a la costa"}).get("ok") is not False
    (patch,) = [c for c in google.calls if c[0] == "patch"]
    assert patch[1]["end"] == {"date": "2027-02-07"}, patch


def test_a_fold_patches_its_master_never_its_first_to_last():
    body = gc.meeting_to_event({"title": "Ausencia", "allDay": True, "date": DAYS[0], "endDate": DAYS[-1],
                                "googleDays": [{"date": DAYS[0], "googleId": "x"}]})
    assert "start" not in body and "end" not in body, "sixteen one-day instances would each become sixteen days"


# ── a stretch dictated ──────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("key", ["until", "endDate"])
def test_a_dictated_stay_is_one_row_and_one_google_event(ag, google, key):
    r = ag.apply_action("add_meeting", {"title": "Fuera", "date": "2027-03-20", key: "2027-04-04", "allDay": True})
    assert r.get("ok") is not False, r
    (row,) = _rows(ag)
    assert row.get("endDate") == "2027-04-04" and not row.get("repeat"), row
    (create,) = [c for c in google.calls if c[0] == "create"]
    assert create[1]["end"] == {"date": "2027-04-05"} and "recurrence" not in create[1], create
    bars = [m for m in ag.view_data()["meetings"] if m["title"] == "Fuera"]
    assert [(m["date"], m.get("endDate")) for m in bars] == [("2027-03-20", "2027-04-04")], "drawn as ONE bar"


def test_a_daily_series_stored_before_reads_as_a_stretch_and_goes_whole(ag, google):
    old = {"meetingId": "o1", "title": "Fuera", "date": "2027-03-20", "allDay": True,
           "repeat": {"freq": "daily", "interval": 1, "until": "2027-03-25"}}
    from widgets import store
    store.save("agenda", {"meetings": [old]})
    bars = [m for m in ag.view_data()["meetings"] if m["title"] == "Fuera"]
    assert [(m["date"], m.get("endDate")) for m in bars] == [("2027-03-20", "2027-03-25")]
    assert store.load("agenda", {})["meetings"][0]["repeat"]["freq"] == "daily", "read as one, rewritten only if edited"
    assert ag.apply_action("cancel_meeting", {"meetingId": "o1"}).get("ok") is not False
    assert _rows(ag) == []
    skipped = {**old, "repeat": {**old["repeat"], "skip": ["2027-03-22"]}}          # with a hole it is a series
    db = store.load("agenda", {})
    db["meetings"] = [skipped]
    store.save("agenda", db)
    assert "series_needs_scope" in str(ag.apply_action("cancel_meeting", {"meetingId": "o1"}))


# ── every order asks `reach` which days of each row it touches (Architect's probe, ef8189e3e) ───────────────────────
WK = [(_dt.date(2027, 1, 7) + _dt.timedelta(days=7 * i)).isoformat() for i in range(6)]


def _class_and_dentist(ag, google):
    """A weekly class born in Google (six Thursdays at 17:00) and a dentist of our own on its first Thursday."""
    google.rule = ["RRULE:FREQ=WEEKLY;COUNT=6"]
    _stored(ag, [{"title": "Dentista", "date": WK[0], "startTime": "10:00", "endTime": "11:00"}],
            _pull([_inst("wk", d, "Ingles", timed="17:00") for d in WK]))
    rows = _rows(ag)
    return next(m for m in rows if m["title"] == "Ingles"), next(m for m in rows if m["title"] == "Dentista")


def _days_of(ag, title):
    return [[d["date"] for d in m.get("googleDays") or []] or [m["date"]] for m in _rows(ag) if m["title"] == title]


def test_two_rows_and_a_true_series_without_a_scope_remove_nothing(ag, google):
    s, d = _class_and_dentist(ag, google)
    r = ag.apply_action("cancel_meeting", {"meetingIds": [s["meetingId"], d["meetingId"]]})
    assert r.get("code") == "series_needs_scope" or "series_needs_scope" in str(r), r
    assert google.calls == [] and len(_rows(ag)) == 2, "one series with no day stops the whole call"


def test_two_rows_with_a_day_take_that_day_of_the_series_and_the_other(ag, google):
    s, d = _class_and_dentist(ag, google)
    r = ag.apply_action("cancel_meeting", {"meetingIds": [s["meetingId"], d["meetingId"]], "date": WK[0]})
    assert r.get("ok") is not False, r
    assert google.calls == [("delete", f"wk_{WK[0].replace('-', '')}")], google.calls
    assert _days_of(ag, "Ingles") == [WK[1:]] and _days_of(ag, "Dentista") == []


def test_clearing_a_day_takes_the_instance_in_google_and_one_trash_entry_brings_all_back(ag, google):
    _class_and_dentist(ag, google)
    r = ag.apply_action("clear_range", {"from": WK[0], "to": WK[0]})
    assert r.get("ok") is not False, r
    assert google.calls == [("delete", f"wk_{WK[0].replace('-', '')}")], google.calls
    assert _days_of(ag, "Ingles") == [WK[1:]] and _days_of(ag, "Dentista") == []
    assert len(ag.load_db()["meetingTrash"]) == 1
    assert ag.apply_action("restore_meeting", {"title": ""}).get("ok") is not False
    assert sorted(m["title"] for m in _rows(ag)) == ["Dentista", "Ingles", "Ingles"], "the dentist and that Thursday"


@pytest.mark.parametrize("span,calls", [(DAYS, [("delete", M)]),
                                        (DAYS[:3], [("delete", f"{M}_{d.replace('-', '')}") for d in DAYS[:3]])])
def test_clearing_a_window_over_the_stretch_is_one_delete_when_it_holds_all_of_it(ag, google, span, calls):
    _stored(ag, pulled=_pull([_inst(M, d) for d in DAYS]))
    r = ag.apply_action("clear_range", {"from": span[0], "to": span[-1]})
    assert r.get("ok") is not False, r
    assert google.calls == calls, google.calls
    assert _days_of(ag, "Ausencia") == ([] if span == DAYS else [DAYS[3:]])
    assert len(ag.load_db()["meetingTrash"]) == 1


def test_moving_one_day_moves_that_instance_and_it_becomes_its_own_row(ag, google):
    s, _ = _class_and_dentist(ag, google)
    r = ag.apply_action("move_meeting", {"meetingId": s["meetingId"], "date": WK[1], "newTime": "19:00"})
    assert r.get("ok") is not False, r
    assert google.patched == [f"wk_{WK[1].replace('-', '')}"], google.calls
    one = next(m for m in _rows(ag) if m["title"] == "Ingles" and not m.get("googleDays"))
    fold = next(m for m in _rows(ag) if m.get("googleDays"))
    assert (one["date"], one["startTime"], one["fromSeriesId"]) == (WK[1], "19:00", fold["meetingId"])
    assert WK[1] not in [d["date"] for d in fold["googleDays"]] and fold["startTime"] == "17:00"
    db = ag.load_db()                                    # Google's next read of the moved instance: still one row
    moved = _inst("wk", WK[1], "Ingles", timed="19:00", orig=WK[1])
    moved["originalStartTime"] = {"dateTime": f"{WK[1]}T17:00:00+01:00"}
    service.merge(db, _pull([moved]))
    assert len([m for m in db["meetings"] if m["title"] == "Ingles"]) == 2


def test_moving_the_whole_series_to_another_hour_is_its_master(ag, google):
    s, _ = _class_and_dentist(ag, google)
    r = ag.apply_action("move_meeting", {"meetingId": s["meetingId"], "newTime": "19:00"})
    assert r.get("ok") is not False, r
    assert google.calls == [("series_time", "wk", "19:00", "19:59")] or google.calls[0][:3] == ("series_time", "wk", "19:00")
    assert google.patched == [] and next(m for m in _rows(ag) if m["title"] == "Ingles")["startTime"] == "19:00"


@pytest.mark.parametrize("payload", [{"newDate": "2027-01-08"}, {"repeat": "daily"}])
def test_what_google_has_to_change_is_refused_and_changes_nothing(ag, google, payload):
    s, _ = _class_and_dentist(ag, google)
    before = _rows(ag)
    r = ag.apply_action("move_meeting" if "newDate" in payload else "update_meeting",
                        {"meetingId": s["meetingId"], **payload})
    from widgets.say import say
    key = "fold_days_are_googles" if "newDate" in payload else "fold_rule_is_googles"
    assert r.get("ok") is False and r.get("error") == say("agenda", key, "", title=s["title"]), r   # his language
    assert google.calls == [] and _rows(ag) == before


def test_an_invitation_to_one_day_of_a_google_series_is_that_instance_and_the_next_one_is_a_day_of_it(ag, google):
    s, _ = _class_and_dentist(ag, google)
    from widgets.agenda import invite
    db = ag.load_db()
    assert invite.find_meeting(db, {"meetingId": s["meetingId"], "date": WK[2]})["googleId"] == f"wk_{WK[2].replace('-', '')}"
    assert invite.find_meeting(db, {"meetingId": s["meetingId"]})["googleId"] == "wk", "the series, named whole"
    db["meetings"] = [m for m in db["meetings"] if m.get("googleDays")]
    nxt = invite.find_meeting(db, {})
    assert (nxt["date"], nxt["googleId"]) == (WK[0], f"wk_{WK[0].replace('-', '')}"), "the next day, never the master"
