"""V2-961 P4b — a ride is trimmed and its figures and segment times follow.

The replayed ride (a pause, an auto-pause, a lap, a segment crossed; options «on») is saved through the actions the
phone uses, then cut in TIME (the stretch to keep, on its clock). Its figures are the save's own arithmetic run again on
the cut timeline: the distance is the recorder's running distance between the cuts, riding time leaves the pauses
out, the laps add up to it; a segment the cut leaves out loses its time; the rides list and `saved_rev` follow. The
original track is kept once (a second trim never overwrites it) and goes with the ride; `restore_ride` gives back the
ride exactly as it was saved (figures, laps, segment times, track), and a second restore has nothing to do. A bound not
inside the ride is refused, never clamped in silence (#705: «the first 3 minutes» once cut 181 s); its track as GPX is
the full track.
"""
from __future__ import annotations

import hashlib
import json
import os
import xml.etree.ElementTree as ET

import pytest

from widgets import confirm_gate as gate

from tests.browser.unit.cycling import replay
from widgets.cycling import recorder as R, ride_edit as RE, ride_page as RP, tracks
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
    full, before, rev = tracks.load(ride), _sess(cyc, ride), cyc.view_data()["saved_rev"]
    att = next(a for a in cyc._load()["attempts"] if a["session_id"] == ride)
    tl, mark = before["timeline"], before["timeline"]["laps"][0]          # seconds count in RIDING time
    from_s = R.elapsed_s(tl, ts_ms(att["started_at"])) + 10              # cut the start after the segment begins
    cut_at = RE.at(tl, from_s, "start")
    assert R.elapsed_s(tl, cut_at) == from_s and cut_at < mark           # ...before the lap mark
    r = cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": from_s})
    assert r["ok"] and r["segments_passed"] == 0, r
    s = _sess(cyc, ride)
    assert (r["was"], r["length"]) == (RE.hms(before["duration_sec"]), RE.hms(s["duration_sec"]))   # the length said is the one left
    assert s["distance_km"] == round(before["distance_km"] - R.km_at(full, cut_at), 3)
    assert s["duration_sec"] < before["duration_sec"] and sum(x["duration_sec"] for x in s["laps"]) == s["duration_sec"]
    assert [x["n"] for x in s["laps"]] == [1, 2] and s["timeline_orig"] == before["timeline"]
    assert not [a for a in cyc._load()["attempts"] if a["session_id"] == ride]          # disarmed: the old time stays
    assert cyc._load()["segments"][0]["attempts"] == 1
    v = cyc.view_data()
    assert v["saved_rev"] != rev and next(x for x in v["rides"] if x["id"] == ride)["distance_km"] == s["distance_km"]
    kept = tracks.load(ride)
    assert kept and all(ts_ms(p["ts"]) >= cut_at for p in kept) and kept[0]["distance_km"] < 0.05

    tl1 = s["timeline"]                                                  # negative: back from the CUT ride's end
    back = R.elapsed_s(tl1, tl1["ended_ms"]) - R.elapsed_s(tl1, mark) + 30
    r2 = cyc.apply_action("trim_ride", {"ride": str(ride), "to_s": -back})   # the end, before the mark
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
    rev = cyc.view_data()["saved_rev"]
    r = cyc.apply_action("restore_ride", {"ride": str(ride)})
    assert r["ok"] and r["segments_passed"] == 1, r
    assert _as_saved(cyc, ride) == saved                                          # disarmed: the cut track stays
    assert cyc.view_data()["saved_rev"] != rev and "timeline_orig" not in _sess(cyc, ride)
    assert not os.path.exists(tracks.orig_path(ride)) and not RP.detail(cyc._load(), _sess(cyc, ride))["restorable"]
    assert cyc.apply_action("restore_ride", {"ride": str(ride)})["error"] == "nothing_to_restore"   # twice: harmless
    assert _as_saved(cyc, ride) == saved
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": 200})["ok"]
    os.remove(tracks.orig_path(ride))                                             # its kept track is gone
    assert not RP.detail(cyc._load(), _sess(cyc, ride))["restorable"] and "restore_ride" not in cyc.read_query("")


def test_a_stretch_across_a_pause_keeps_that_much_riding_and_is_said_before_the_yes(cyc, ride):
    """One clock, riding time: «minutes 5 to 10» across the one-minute pause keeps 300 s of RIDING, said back from the
    end it is the same cut, and the question names the stretch and the length the page shows."""
    tl = _sess(cyc, ride)["timeline"]
    total = _sess(cyc, ride)["duration_sec"]
    pause = next(p for p in tl["pauses"] if len(p) == 2)                # the manual pause, inside the stretch
    assert R.elapsed_s(tl, pause[0]) < 600 and R.elapsed_s(tl, pause[1]) > 300
    assert f"ride {ride} " in cyc.read_query("which ride") and f"clock (duration_sec) {total}" in cyc.read_query("")
    assert f"in {RE.hms(_sess(cyc, ride)["moving_sec"])} moving" in cyc.prompt_digest()   # its time is its moving time, to the second
    q = gate.own_question("cycling", "trim_ride", {"ride": str(ride), "from_s": 300, "to_s": 600})
    assert q and "5:00–10:00" in q and f"{total // 60}:{total % 60:02d}" in q, q     # disarmed (no values): a hole
    r = cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": 300, "to_s": 600})
    assert r["ok"] and r["kept"] == "5:00–10:00" and (r["was"], r["length"]) == (RE.hms(total), "5:00"), r   # what it kept, and the length left
    got = _sess(cyc, ride)
    assert got["duration_sec"] == 300 and got["timeline"]["ended_ms"] - got["timeline"]["started_ms"] > 300_000
    assert cyc.apply_action("restore_ride", {"ride": str(ride)})["ok"]
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": 300, "to_s": 600 - total})["ok"]
    assert _sess(cyc, ride)["timeline"] == got["timeline"]


def test_a_mark_on_the_scrubber_and_the_same_seconds_by_voice_are_one_cut(cyc, ride):
    """The series' `t` is the cut's clock: two rows' `t` sent as the stretch keep exactly those rows' instants."""
    det = RP.detail(cyc._load(), _sess(cyc, ride))
    T, rows = det["cols"].index("t"), det["series"]
    i, j = len(rows) // 4, 3 * len(rows) // 4
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": rows[i][T], "to_s": rows[j][T]})["ok"]
    after = RP.detail(cyc._load(), _sess(cyc, ride))["series"]
    lat, lng = det["cols"].index("lat"), det["cols"].index("lng")
    assert (after[0][lat], after[0][lng]) == (rows[i][lat], rows[i][lng])       # disarmed (wall clock): another row
    assert (after[-1][lat], after[-1][lng]) == (rows[j][lat], rows[j][lng])


def test_what_cannot_be_trimmed_says_why(cyc, ride):
    length = _sess(cyc, ride)["duration_sec"]
    for bad in ({"from_s": length + 5}, {"to_s": -length}, {"to_s": length * 2}):   # a bound not inside the ride
        r = cyc.apply_action("trim_ride", {"ride": str(ride), **bad})
        assert r["error"] == "outside_ride" and r["length"] == RE.hms(length), r
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": 0})["error"] == "nothing_to_cut"
    assert cyc.apply_action("trim_ride", {"ride": str(ride), "from_s": 400, "to_s": 430})["error"] == "too_short"
    for bad in ({"from_s": "soon"}, {"trim": "the last three minutes"}):            # a refusal says how it is given
        r = cyc.apply_action("trim_ride", {"ride": str(ride), **bad})
        assert not r["ok"] and "counts back from its end" in r["how"], r
    assert not os.path.exists(tracks.orig_path(ride))                             # a refused trim keeps nothing


def test_the_gpx_is_the_full_track(cyc, ride):
    r = cyc.apply_action("ride_gpx", {"ride": str(ride)})
    ns = {"g": "http://www.topografix.com/GPX/1/1"}
    pts = ET.fromstring(r["gpx"]).findall(".//g:trkpt", ns)
    assert r["ok"] and len(pts) == len([p for p in tracks.load(ride) if p.get("lat") is not None]) > 100
    assert pts[0].find("g:time", ns).text == tracks.load(ride)[0]["ts"]
