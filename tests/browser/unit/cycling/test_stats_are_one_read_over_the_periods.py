"""V2-961 P6 — the Stats screen is ONE read, `stats` (widgets/cycling/stats.py), over the four periods (week, month,
year, all), each against the period before. Every total is `totals.totals` — the home's «this week» and the rides
list's months read the same function — and the rest only splits or orders the same rides: by bike kind, time in
heart-rate zone (`zones_of`, never across a hole longer than `GAP_THRESHOLD_SEC`), records over riding time, the
segments whose PR a ride of the period holds (`segments.ranking`), weeks ridden in a row. The answer is kept per
`saved_rev` and a ride's track is read once per saved version of it. The voice reads the same figures
(`read_query`), and `show` opens Stats on a period.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from widgets.cycling import engine as E
from widgets.cycling import stats as ST
from widgets.cycling import totals as TT
from widgets.cycling import tracks as T

NOW = datetime(2026, 12, 9, 18, 0).astimezone()          # a Wednesday


def _ride(i, when, km, sec, climb, bike=None, avg=None):
    return {"id": i, "status": "done", "started_at": E.iso(when.timestamp() * 1000), "distance_km": km, "name": f"R{i}",
            "duration_sec": sec, "elevation_gain_m": climb, "bike_id": bike,
            "avg_speed_kmh": avg if avg is not None else E.avg_kmh(km, sec)}   # as a save writes it (no stop here)


def _hr(when, beats, every=5):
    t0 = when.timestamp() * 1000
    return [{"ts": E.iso(t0 + k * every * 1000), "lat": 41.4, "lng": 2.1, "heart_rate": b} for k, b in enumerate(beats)]


@pytest.fixture
def rides(cyc):
    db = cyc._load()
    mon = NOW.replace(hour=8) - timedelta(days=2)
    db["bikes"] = [{"id": 1, "name": "Road", "kind": "pedal"}, {"id": 2, "name": "Volt", "kind": "electric"}]
    db["sessions"] = [
        _ride(1, mon, 42.0, 5400, 610, bike=1),                       # this week
        _ride(2, NOW - timedelta(hours=3), 18.5, 2000, 120, bike=2),  # this week
        _ride(3, mon - timedelta(days=3), 30.0, 3000, 300, bike=1),   # last week, this month
        _ride(4, NOW.replace(month=11, day=4), 55.5, 7200, 900),       # last month, no bike
        _ride(5, NOW.replace(year=2025, month=7, day=1), 61.0, 9000, 1200, bike=1),   # last year
        _ride(6, NOW.replace(year=2024, month=3, day=3), 12.0, 1800, 50, bike=1),
        {**_ride(7, NOW - timedelta(hours=1), 9.0, 600, 10), "status": "active"},      # being recorded: not a total
    ]
    db["segments"] = [{"id": 1, "name": "Coll"}, {"id": 2, "name": "Pont"}]
    db["attempts"] = [{"id": 1, "segment_id": 1, "session_id": 3, "time_sec": 300, "started_at": "x"},
                      {"id": 2, "segment_id": 1, "session_id": 2, "time_sec": 280, "started_at": "y"},   # PR this week
                      {"id": 3, "segment_id": 2, "session_id": 5, "time_sec": 90, "started_at": "z"},    # PR last year
                      {"id": 4, "segment_id": 2, "session_id": 1, "time_sec": 95, "started_at": "w"}]
    cyc._save(db)
    T.append(1, _hr(mon, [120] * 13))                                         # 60 s in Z2
    T.append(2, _hr(NOW - timedelta(hours=3), [160] * 7) + _hr(NOW - timedelta(hours=2), [160, 160]))   # 30 s + 5 s in Z4
    return cyc


@pytest.mark.parametrize("period", TT.PERIODS)
def test_every_total_and_the_period_before_are_the_one_function(rides, period):
    db = rides._load()
    st, t = ST.stats(db, period, "r1", now=NOW), TT.totals(db, period, now=NOW)
    assert {k: st[k] for k in t} == t
    assert round(sum(k["km"] for k in st["kinds"]), 2) == st["km"]           # the split adds up to the total


def test_the_periods_hold_their_rides_and_the_one_before(rides):
    db = rides._load()
    w, m, y, a = (ST.stats(db, p, "r1", now=NOW) for p in TT.PERIODS)
    assert (w["km"], w["rides"], w["previous"]["km"]) == (60.5, 2, 30.0)
    assert (m["km"], m["previous"]["km"], len(m["bars"])) == (90.5, 55.5, 31)
    assert (y["km"], y["previous"]["km"], len(y["bars"])) == (146.0, 61.0, 12)
    assert (a["km"], a["previous"], a["start"], a["bars"]) == (219.0, None, "2024-03-03", [12.0, 61.0, 146.0])
    assert {k["kind"]: k["km"] for k in w["kinds"]} == {"pedal": 42.0, "electric": 18.5}


def test_zones_records_prs_and_weeks_in_a_row(rides):
    db = rides._load()
    w = ST.stats(db, "week", "r1", now=NOW)
    assert {z["zone"]: z["sec"] for z in w["zones"] if z["sec"]} == {"z2": 60, "z4": 35}    # the hour's hole not counted
    r = w["records"]
    assert (r["longest_km"]["ride"], r["most_climb_m"]["ride"]) == (1, 1)
    assert (r["fastest_avg_kmh"]["ride"], r["fastest_avg_kmh"]["value"]) == (2, 33.3)    # the ride's own (moving time)
    assert [p["segment"] for p in w["prs"]] == [1]
    assert [p["segment"] for p in ST.stats(db, "year", "r1", now=NOW)["prs"]] == [1]
    assert w["streak"] == {"weeks": 2, "best": 2}
    assert ST.stats(db, "week", "r1", now=NOW + timedelta(days=21))["streak"] == {"weeks": 0, "best": 2}


def test_a_period_is_read_once_per_saved_rev_and_a_track_once_per_ride(rides, monkeypatch):
    db, loads = rides._load(), []
    real = T.load
    monkeypatch.setattr(T, "load", lambda i: loads.append(i) or real(i))
    ST._MEMO.clear(); ST._ZONES.clear()
    a = ST.stats(db, "all", "r1", now=NOW)
    assert ST.stats(db, "all", "r1", now=NOW) is a and len(loads) == 6           # read again: nothing recomputed
    ST.stats(db, "all", "r2", now=NOW)                                             # the saved things moved
    assert len(loads) == 6                                                         # no ride's own figures did


def test_the_voice_reads_the_figures_the_screen_shows(rides, monkeypatch):
    """The voice says the screen's totals FIRST, before rows that only name a ride, and reads no track for them (the
    zones are the screen's: a read to rename a ride never pays every ride's track)."""
    loads = []
    monkeypatch.setattr(T, "load", lambda i: loads.append(i) or [])
    ST._MEMO.clear(); ST._ZONES.clear()
    said = rides.read_query("how much did I ride")
    assert loads == [] and said.index("Totals") < said.index("Saved rides")
    assert "never the sum of these rows" in said
    m, y = ST.stats(rides._load(), "month", "r"), ST.stats(rides._load(), "year", "r")
    assert f"this month (from {m['start']}): {m['km']} km, {m['time_sec'] // 60} min riding" in said
    assert f"the year before: {y['previous']['km']} km" in said
    assert "weeks ridden in a row" in said


def test_show_opens_stats_on_a_period(rides):
    r = rides.apply_action("show", {"view": "stats", "part": "year"})
    assert (r["ok"], r["view"], r["part"]) == (True, "stats", "year")
    assert rides._load()["ui"]["part"] == "year" and "stats" in rides.views()
    got = rides.apply_action("stats", {"period": "month"})
    assert got["ok"] and got["period"] == "month" and got["start"].endswith("-01")


def test_a_part_show_takes_is_one_its_screen_declares(rides):
    """`show`'s `part` is a value set (`types`): what the screens declare as their parts, and nothing else — a period
    said another way («all_time») is refused naming the values. And a part is one of ITS view's (`told.PARTS`, read
    against each screen's JS): a part of another view is refused naming that view's parts, never its default in silence."""
    import json
    import re
    from pathlib import Path
    from widgets import field_types
    from widgets.cycling.told import PARTS
    js = Path(__file__).resolve().parents[4] / "widgets" / "cycling" / "js"
    def listed(f, name):
        return tuple(re.findall(r'"(\w+)"', re.search(name + r" = \[([^\]]*)\]", (js / f).read_text()).group(1)))
    declared = {"stats": listed("stats.js", "PERIODS"), "segments": listed("segments_list.js", "PARTS"),
                "segment": listed("segment_page.js", "PARTS"), "ride": listed("ride_page.js", "PARTS"),
                "setup": listed("setup.js", "PARTS"), "recording": tuple(re.findall(r'^  \["(\w+)"', (js / "live.js").read_text(), re.M))}
    assert {v: tuple(p) for v, p in PARTS.items()} == declared
    man = json.loads((js.parent / "manifest.json").read_text())
    # a live page is its own view (one address per page), never a part `show` declares
    assert set(man["actions"]["show"]["types"]["part"]) == {p for v, ps in declared.items() if v != "recording" for p in ps}
    assert set(declared["recording"]) <= set(man["actions"]["show"]["types"]["view"])
    assert field_types.unknown_value("cycling", "show", {"view": "stats", "part": "all_time"})[0] == "part"
    assert field_types.unknown_value("cycling", "show", {"view": "stats", "part": "all"}) is None
    r = rides.apply_action("show", {"view": "stats", "part": "ghost"})               # a part of another view
    assert (r["ok"], r["error"], r["parts"]) == (False, "unknown_part", ["week", "month", "year", "all"])
    assert rides.apply_action("show", {"view": "setup", "part": "zones"})["part"] == "zones"
    assert not rides.apply_action("show", {"view": "menu", "part": "year"})["ok"]    # a screen with no parts
