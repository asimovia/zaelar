"""V2-961 P1b — what a period adds up to is ONE function, `totals(db, period)` (widgets/cycling/totals.py): the home's
«this week» reads it from `view_data()["week"]`, and the stats screen will read the other periods from it.

A week is Monday to Sunday in local time; only saved rides count; the span before it comes with it, so the card says
the change without a second read; one bar per weekday. The kind-of-bike rule of a segment's row is in
test_rides_are_compared_on_the_same_kind_of_bike.py. Also here: the age the zones were worked out from is said by
the engine (`zone.defaults.age`), so the card shows ONE number wherever it shows his age (the field was empty while
the line said «Age 30»: the default was decided twice, once per reader).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from widgets.cycling import engine as E
from widgets.cycling.totals import totals

NOW = datetime(2026, 12, 9, 18, 0).astimezone()          # a Wednesday


def _ride(i, when: datetime, km, status="done", sec=3600, climb=100):
    return {"id": i, "status": status, "started_at": E.iso(when.timestamp() * 1000), "distance_km": km,
            "duration_sec": sec, "elevation_gain_m": climb}


def test_this_week_adds_its_saved_rides_and_says_the_week_before():
    monday = NOW.replace(hour=0) - timedelta(days=2)
    db = {"sessions": [
        _ride(1, monday + timedelta(hours=8), 20.5),                 # Monday
        _ride(2, NOW - timedelta(hours=2), 30.25, climb=250.4),      # Wednesday
        _ride(3, NOW - timedelta(hours=1), 99, status="active"),     # being recorded: not a total yet
        _ride(4, monday - timedelta(hours=1), 40),                   # Sunday before: last week
        _ride(5, monday - timedelta(days=8), 70),                    # two weeks ago: neither
    ]}
    w = totals(db, "week", now=NOW)
    assert (w["period"], w["start"]) == ("week", monday.date().isoformat())
    assert (w["km"], w["time_sec"], w["climb_m"], w["rides"]) == (50.75, 7200, 350, 2)
    assert w["previous"] == {"km": 40.0, "time_sec": 3600, "climb_m": 100, "rides": 1}
    assert w["bars"] == [20.5, 0.0, 30.25, 0.0, 0.0, 0.0, 0.0]


def test_a_month_and_a_year_are_the_same_function_and_an_unknown_period_is_the_week():
    db = {"sessions": [_ride(1, NOW - timedelta(days=3), 10), _ride(2, NOW.replace(month=11, day=20), 5),
                       _ride(3, NOW.replace(year=2025, month=6), 7)]}
    m, y = totals(db, "month", now=NOW), totals(db, "year", now=NOW)
    assert (m["km"], m["previous"]["km"], m["start"]) == (10.0, 5.0, "2026-12-01") and len(m["bars"]) == 31
    assert (y["km"], y["previous"]["km"], y["start"]) == (15.0, 7.0, "2026-01-01")
    assert totals(db, "fortnight", now=NOW)["period"] == "week"


def test_the_home_reads_the_week_and_each_segments_pr_and_last_time(cyc):
    db = cyc._load()
    now_iso = E.iso(datetime.now().astimezone().timestamp() * 1000)
    db["sessions"] = [{**_ride(1, datetime.now().astimezone() - timedelta(minutes=5), 12.0), "started_at": now_iso}]
    db["segments"] = [{"id": 1, "name": "Climb", "distance_m": 900, "pr_time_sec": 100, "attempts": 2}]
    db["attempts"] = [{"id": 1, "segment_id": 1, "time_sec": 100, "started_at": "2026-11-01T08:00:00.000Z"},
                      {"id": 2, "segment_id": 1, "time_sec": 112, "started_at": "2026-11-08T08:00:00.000Z"}]
    cyc._save(db)
    v = cyc.view_data()
    assert v["week"]["rides"] == 1 and v["week"]["km"] == 12.0
    row = v["segments"][0]
    assert (row["pr_time_sec"], row["last_time_sec"], row["last_delta_sec"]) == (100, 112, 12)   # the latest, not the best


def test_the_zones_say_the_age_they_were_worked_out_from(cyc):
    z = cyc.zones(cyc._load())
    assert z["age"] is None and z["defaults"]["age"] == 30 and z["defaults"]["hr_max"] == 190
    assert E.default_hr_zones(45)["age"] == 45 and E.default_hr_zones(45)["hr_max"] == 175
    assert E.default_hr_zones(0)["age"] == 30              # disarm: a nonsense age is the default, said once


def test_what_the_voice_hears_from_set_zone_is_unchanged(cyc):
    """The age the zones came from is a field of `defaults` only: `set_zone` still answers the STORED age (None when he
    never said it), and a preset named like that field is not a zone."""
    from widgets.cycling import actions as A
    assert A.a_set_zone("set_zone", {"zone": "z3"}) == {"ok": True, "zone": [133, 152], "age": None, "hr_max": 190}
    assert A.a_set_zone("set_zone", {"age": 45}) == {"ok": True, "zone": [133, 152], "age": 45, "hr_max": 175}
    assert A.a_set_zone("set_zone", {"zone": "age"})["ok"] is False
