"""V2-961 P4b — a ride is trimmed and its figures and segment times follow.

The replayed ride (a pause, an auto-pause, a lap, a segment crossed; options «on») is saved through the actions the
phone uses, then cut in TIME (seconds off its start, then off its end). Its figures are the save's own arithmetic run again on
the cut timeline: the distance is the recorder's running distance between the cuts, riding time leaves the pauses
out, the laps add up to it; a segment the cut leaves out loses its time; the rides list and `rides_rev` follow. The
original track is kept once (a second trim never overwrites it) and goes with the ride. A ride saved before the
timeline was kept says it cannot be trimmed; its track as GPX is the full track.
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET

import pytest

from tests.browser.unit.cycling import replay
from widgets.cycling import ride_page as RP, tracks
from widgets.cycling.engine import ts_ms


@pytest.fixture
def ride(monkeypatch, cyc):
    import time as _time
    now = [replay.T0]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    replay.play(cyc, now, options="on")
    db = cyc._load()
    s = next(x for x in db["sessions"] if x.get("timeline"))
    return s["id"]


def _sess(cyc, rid):
    return next(x for x in cyc._load()["sessions"] if x["id"] == rid)


def _km_at(tps, t):
    before = [p["distance_km"] for p in tps if p.get("source") == "gps" and ts_ms(p["ts"]) <= t]
    return before[-1] if before else 0.0


def test_a_trim_cuts_in_time_and_the_saves_arithmetic_runs_again(cyc, ride):
    full, before, rev = tracks.load(ride), _sess(cyc, ride), cyc.view_data()["rides_rev"]
    att = next(a for a in cyc._load()["attempts"] if a["session_id"] == ride)
    t0, mark = RP.t0_ms(full), before["timeline"]["laps"][0]
    from_s = (ts_ms(att["started_at"]) - t0) / 1000 + 10                # cut the start after the segment begins
    assert t0 + from_s * 1000 < mark                                     # ...before the lap mark
    r = cyc.apply_action("trim_ride", {"ride": str(ride), "cut_start_s": from_s})
    assert r["ok"] and r["segments_passed"] == 0, r
    s = _sess(cyc, ride)
    assert s["distance_km"] == round(before["distance_km"] - _km_at(full, t0 + from_s * 1000), 3)
    assert s["duration_sec"] < before["duration_sec"] and sum(x["duration_sec"] for x in s["laps"]) == s["duration_sec"]
    assert [x["n"] for x in s["laps"]] == [1, 2] and s["timeline_orig"] == before["timeline"]
    assert not [a for a in cyc._load()["attempts"] if a["session_id"] == ride]          # disarmed: the old time stays
    assert cyc._load()["segments"][0]["attempts"] == 1
    v = cyc.view_data()
    assert v["rides_rev"] != rev and next(x for x in v["rides"] if x["id"] == ride)["distance_km"] == s["distance_km"]
    kept = tracks.load(ride)
    assert kept and all(ts_ms(p["ts"]) >= t0 + from_s * 1000 for p in kept) and kept[0]["distance_km"] < 0.05

    last = ts_ms(kept[-1]["ts"])                                         # seconds count back from the CUT ride's last point
    r2 = cyc.apply_action("trim_ride", {"ride": str(ride), "cut_end_s": (last - mark) / 1000 + 30})   # the end, before the mark
    assert r2["ok"], r2
    s2 = _sess(cyc, ride)
    assert s2["duration_sec"] < s["duration_sec"] and s2["timeline"]["ended_ms"] < mark and "laps" not in s2
    with open(tracks.orig_path(ride), encoding="utf-8") as f:
        assert len(f.read().splitlines()) == len(full)                            # the original, kept once
    assert s2["timeline_orig"] == before["timeline"]
    assert cyc.apply_action("delete_ride", {"ride": str(ride)})["ok"]
    assert not os.path.exists(tracks.orig_path(ride))                             # it goes with the ride


def test_what_cannot_be_trimmed_says_why(cyc, ride):
    assert cyc.apply_action("trim_ride", {"ride": "1", "cut_start_s": 30})["error"] == "saved_before_trim"
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "cut_start_s": 0})["error"] == "nothing_to_cut"
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "cut_start_s": 400, "cut_end_s": 480})["error"] == "too_short"
    assert not cyc.apply_action("trim_ride", {"ride": str(ride), "cut_start_s": "soon"})["ok"]
    assert not os.path.exists(tracks.orig_path(ride))                             # a refused trim keeps nothing


def test_the_gpx_is_the_full_track(cyc, ride):
    r = cyc.apply_action("ride_gpx", {"ride": str(ride)})
    ns = {"g": "http://www.topografix.com/GPX/1/1"}
    pts = ET.fromstring(r["gpx"]).findall(".//g:trkpt", ns)
    assert r["ok"] and len(pts) == len([p for p in tracks.load(ride) if p.get("lat") is not None]) > 100
    assert pts[0].find("g:time", ns).text == tracks.load(ride)[0]["ts"]
