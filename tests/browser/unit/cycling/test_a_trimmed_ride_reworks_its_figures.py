"""V2-961 P4b — a ride is trimmed and its figures and segment times follow.

The replayed ride (a pause, an auto-pause, a lap, a segment crossed; options «on») is saved through the actions the
phone uses, then cut in TIME (the stretch to keep, on its clock). Its figures are the save's own arithmetic run again on
the cut timeline: the distance is the recorder's running distance between the cuts, riding time leaves the pauses
out, the laps add up to it; a segment the cut leaves out loses its time; the rides list and `rides_rev` follow. The
original track is kept once (a second trim never overwrites it) and goes with the ride; `restore_ride` gives back the
ride exactly as it was saved (figures, laps, segment times, track), and a second restore has nothing to do. A ride saved before the
timeline was kept says it cannot be trimmed; its track as GPX is the full track.
"""
from __future__ import annotations

import hashlib
import json
import os
import xml.etree.ElementTree as ET

import pytest

from tests.browser.unit.cycling import replay
from widgets.cycling import recorder as R, ride_page as RP, tracks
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


def test_a_trim_cuts_in_time_and_the_saves_arithmetic_runs_again(cyc, ride):
    full, before, rev = tracks.load(ride), _sess(cyc, ride), cyc.view_data()["rides_rev"]
    att = next(a for a in cyc._load()["attempts"] if a["session_id"] == ride)
    t0, mark = before["timeline"]["started_ms"], before["timeline"]["laps"][0]   # seconds count on the ride's clock
    assert next(x for x in cyc.view_data()["rides"] if x["id"] == ride)["clock_sec"] == (before["timeline"]["ended_ms"] - t0) / 1000
    from_s = (ts_ms(att["started_at"]) - t0) / 1000 + 10                # cut the start after the segment begins
    assert t0 + from_s * 1000 < mark                                     # ...before the lap mark
    r = cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": from_s})
    assert r["ok"] and r["segments_passed"] == 0, r
    s = _sess(cyc, ride)
    assert s["distance_km"] == round(before["distance_km"] - R.km_at(full, t0 + from_s * 1000), 3)
    assert s["duration_sec"] < before["duration_sec"] and sum(x["duration_sec"] for x in s["laps"]) == s["duration_sec"]
    assert [x["n"] for x in s["laps"]] == [1, 2] and s["timeline_orig"] == before["timeline"]
    assert not [a for a in cyc._load()["attempts"] if a["session_id"] == ride]          # disarmed: the old time stays
    assert cyc._load()["segments"][0]["attempts"] == 1
    v = cyc.view_data()
    assert v["rides_rev"] != rev and next(x for x in v["rides"] if x["id"] == ride)["distance_km"] == s["distance_km"]
    kept = tracks.load(ride)
    assert kept and all(ts_ms(p["ts"]) >= t0 + from_s * 1000 for p in kept) and kept[0]["distance_km"] < 0.05

    end = s["timeline"]["ended_ms"]                                      # negative: back from the CUT ride's end
    r2 = cyc.apply_action("trim_ride", {"ride": str(ride), "to_s": -((end - mark) / 1000 + 30)})   # the end, before the mark
    assert r2["ok"], r2
    s2 = _sess(cyc, ride)
    assert s2["duration_sec"] < s["duration_sec"] and s2["timeline"]["ended_ms"] < mark and "laps" not in s2
    with open(tracks.orig_path(ride), encoding="utf-8") as f:
        assert len(f.read().splitlines()) == len(full)                            # the original, kept once
    assert s2["timeline_orig"] == before["timeline"]
    assert cyc.apply_action("delete_ride", {"ride": str(ride)})["ok"]
    assert not os.path.exists(tracks.orig_path(ride))                             # it goes with the ride


def _as_saved(cyc, rid):
    """What the save left of the ride — the replay golden's own keys — plus its segment times and its track."""
    s, db, pts = _sess(cyc, rid), cyc._load(), tracks.load(rid)
    keep = ("started_at", "ended_at", "duration_sec", "distance_km", "avg_speed_kmh", "max_speed_kmh", "avg_hr",
            "max_hr", "elevation_gain_m", "start_lat", "start_lng", "laps", "timeline")
    return ({k: s.get(k) for k in keep}, hashlib.sha1(json.dumps(pts, sort_keys=True).encode()).hexdigest(),
            sorted([a["segment_id"], a["time_sec"], bool(a.get("is_pr"))] for a in db["attempts"] if a["session_id"] == rid),
            [(g["id"], g.get("attempts"), g.get("pr_time_sec")) for g in db["segments"]])


def test_a_restore_gives_back_the_ride_as_it_was_saved(cyc, ride):
    saved = _as_saved(cyc, ride)
    assert cyc.apply_action("restore_ride", {"ride": str(ride)})["error"] == "nothing_to_restore"   # never trimmed
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": 200})["ok"]
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "to_s": -120})["ok"]
    assert _as_saved(cyc, ride) != saved and RP.detail(cyc._load(), _sess(cyc, ride))["restorable"]
    rev = cyc.view_data()["rides_rev"]
    r = cyc.apply_action("restore_ride", {"ride": str(ride)})
    assert r["ok"] and r["segments_passed"] == 1, r
    assert _as_saved(cyc, ride) == saved                                          # disarmed: the cut track stays
    assert cyc.view_data()["rides_rev"] != rev and "timeline_orig" not in _sess(cyc, ride)
    assert not os.path.exists(tracks.orig_path(ride)) and not RP.detail(cyc._load(), _sess(cyc, ride))["restorable"]
    assert cyc.apply_action("restore_ride", {"ride": str(ride)})["error"] == "nothing_to_restore"   # twice: harmless
    assert _as_saved(cyc, ride) == saved


def test_every_way_a_cut_is_said_is_a_copy_on_the_clock(cyc, ride):
    """«only minutes 3 to 13» keeps 180–780 on the clock, pauses included; the same end said back from the end is the
    same cut."""
    tl = _sess(cyc, ride)["timeline"]
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": 180, "to_s": 780})["ok"]
    got = _sess(cyc, ride)["timeline"]
    assert (got["started_ms"], got["ended_ms"]) == (tl["started_ms"] + 180_000, tl["started_ms"] + 780_000)
    assert cyc.apply_action("restore_ride", {"ride": str(ride)})["ok"]
    clock = next(x for x in cyc.view_data()["rides"] if x["id"] == ride)["clock_sec"]
    assert f"ride {ride} " in cyc.read_query("which ride") and f"clock_sec {clock}" in cyc.read_query("")   # read as said
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": 180, "to_s": 780 - clock})["ok"]
    assert _sess(cyc, ride)["timeline"]["ended_ms"] == got["ended_ms"]


def test_what_cannot_be_trimmed_says_why(cyc, ride):
    assert cyc.apply_action("trim_ride", {"ride": "1", "from_s": 30})["error"] == "saved_before_trim"
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": 0})["error"] == "nothing_to_cut"
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": 400, "to_s": 430})["error"] == "too_short"
    for bad in ({"from_s": "soon"}, {"trim": "the last three minutes"}):            # a refusal says how it is given
        r = cyc.apply_action("trim_ride", {"ride": str(ride), **bad})
        assert not r["ok"] and "to_s -180" in r["how"], r
    assert not os.path.exists(tracks.orig_path(ride))                             # a refused trim keeps nothing


def test_the_gpx_is_the_full_track(cyc, ride):
    r = cyc.apply_action("ride_gpx", {"ride": str(ride)})
    ns = {"g": "http://www.topografix.com/GPX/1/1"}
    pts = ET.fromstring(r["gpx"]).findall(".//g:trkpt", ns)
    assert r["ok"] and len(pts) == len([p for p in tracks.load(ride) if p.get("lat") is not None]) > 100
    assert pts[0].find("g:time", ns).text == tracks.load(ride)[0]["ts"]
