"""V2-961 §12.10 (L0b) — a ride is saved from where he starts moving to where he stops.

A stretch is still when in every minute of it he ends under 30 m from where that minute began (NET distance, never the
path: GPS drift walks, it does not travel). The still ends — still stretches that touch the start or the end — are cut
when they are a minute or more, by whole minutes, at every save and by `trim_ride {ride, still: true}`. The cut IS a
trim: the original track and timeline are kept once and `restore_ride` gives them back. A ride saved with no timeline
gets one (pauses not known, and it says so) and is restored byte for byte. Inner stops are never this rule's.

The fixture is invented and shaped like a measured ride: 20 min riding, then three still stretches of 333 s, 153 s and
320 s, each within 30 m, joined by drift — a radius of 30 m from the last point finds 12 s of it, one of 50 m finds
325 s; the rule finds the whole tail. Its points carry what a real track carries (accuracy, speed, distance, altitude,
heart rate, source).
"""
from __future__ import annotations

import json
import math
import os
import random

from tests.browser.unit.cycling.conftest import ride_samples
from widgets.cycling import engine as E, recorder as R, ride_edit as RE, tracks

T0 = 1_800_000_000_000
_M = 111_320.0


def _pt(t, x, y, v, hr=95, acc=12.0, km=0.0):
    """A trackpoint `x` m east and `y` m north of a made-up origin."""
    return {"ts": E.iso(t), "lat": round(41.40 + y / _M, 7), "lng": round(2.10 + x / (_M * math.cos(math.radians(41.40))), 7),
            "speed_kmh": v, "accuracy_m": acc, "distance_km": round(km, 3), "altitude_m": 100, "heart_rate": hr,
            "source": "gps"}


def _ride(t, out, secs, y0=0.0, every=5):
    """Riding due north at 6 m/s; returns where it ends."""
    for i in range(0, secs, every):
        out.append(_pt(t + i * 1000, 0, y0 + 6 * i, 21.6, 140, 5, (y0 + 6 * i) / 1000))
    return t + secs * 1000, y0 + 6 * secs


def _tail_ride():
    """20 min riding, then the standing tail (1 s apart): A 333 s, drift 30 s, B 153 s, drift 30 s, C 320 s."""
    rnd, out = random.Random(7), []
    t, y = _ride(T0, out, 1200)
    km = y / 1000

    def stand(t, cx, secs):
        for _ in range(secs):
            out.append(_pt(t, cx + rnd.uniform(-2, 2), y + rnd.uniform(-2, 2), round(rnd.uniform(0, 2), 1), km=km))
            t += 1000
        return t

    def drift(t, a, b, secs):
        for i in range(secs):
            out.append(_pt(t, a + (b - a) * (i + 1) / secs, y, 1.0, acc=15, km=km))
            t += 1000
        return t

    t = stand(t, 0, 333)
    t = drift(t, 0, 24, 30)
    t = stand(t, 24, 153)
    t = drift(t, 24, 48, 30)
    t = stand(t, 48, 320)
    end = E.ts_ms(out[-1]["ts"])
    out[-1].update(_pt(end, 53, y, 0.0, km=km))                       # the last fix
    spike = next(p for p in out if E.ts_ms(p["ts"]) == end - 13000)    # a fix thrown 31 m off, 13 s before it
    spike.update(_pt(end - 13000, 22, y, 0.0, acc=25, km=km))
    off = next(p for p in out if E.ts_ms(p["ts"]) == end - 326000)     # and one 55 m off, in the drift before C
    off.update(_pt(end - 326000, -2, y, 1.0, acc=25, km=km))
    return out


def _radius(tps, r_m):
    """What a radius from the last point would call the standing end (the rule this replaces)."""
    last, first = tps[-1], E.ts_ms(tps[-1]["ts"])
    for p in reversed(tps):
        if E.haversine_km(p["lat"], p["lng"], last["lat"], last["lng"]) * 1000 >= r_m:
            break
        first = E.ts_ms(p["ts"])
    return (E.ts_ms(last["ts"]) - first) / 1000


def _saved(cyc, tps, timeline=True, rid=1, laps=None):
    """A saved ride in the store's own format, its track beside it."""
    a, b = E.ts_ms(tps[0]["ts"]), E.ts_ms(tps[-1]["ts"])
    db = cyc._load()
    s = {"id": rid, "status": "done", "name": "Coast", "started_at": E.iso(a), "ended_at": E.iso(b),
         "duration_sec": round((b - a) / 1000), "distance_km": tps[-1]["distance_km"], "avg_speed_kmh": 20.0,
         "max_speed_kmh": 21.6, "start_lat": tps[0]["lat"], "start_lng": tps[0]["lng"], "bike_id": None}
    if laps:
        s["laps"] = laps
    if timeline:
        s["timeline"] = {"started_ms": int(a), "ended_ms": int(b), "pauses": [], "laps": [],
                         "distance_km": tps[-1]["distance_km"], "max_speed": 21.6}
    db["sessions"] = [x for x in db.get("sessions") or [] if x["id"] != rid] + [s]
    db["next_id"]["session"] = max(db["next_id"].get("session") or 1, rid + 1)
    cyc._save(db)
    tracks.rewrite(rid, tps)
    return s


def _row(cyc, rid=1):
    return next(x for x in cyc._load()["sessions"] if x["id"] == rid)


def test_the_tail_drifts_past_any_radius_and_the_rule_finds_all_of_it(cyc):
    tps = _tail_ride()
    assert (_radius(tps, 30), _radius(tps, 50)) == (12, 325)          # a radius from one point is not the rule
    end = E.ts_ms(tps[-1]["ts"])
    assert R.still_ends(tps) == (None, end - 14 * 60_000)              # 14 whole minutes of the 866 s tail
    for p in tps:
        p.pop("speed_kmh")                                             # an imported track with no speed: the same cut
    assert R.still_ends(tps) == (None, end - 14 * 60_000)


def test_a_saved_ride_is_cut_by_the_same_door_and_given_back(cyc):
    tps = _tail_ride()
    before = _saved(cyc, tps)
    from widgets.cycling import told                       # the question before the yes says the same stretch
    got = told.confirm_values("trim_ride", {"ride": "1", "still": True})
    assert (got["kept"], got["length"], "had" in got) == ("0:00–20:25", "34:25", False), got
    r = cyc.apply_action("trim_ride", {"ride": "1", "still": True})
    assert r["ok"] and r["still_cut"] == {"start": "0:00", "end": "14:00"} and r["undo"] == "restore_ride", r
    s = _row(cyc)
    assert s["duration_sec"] == before["duration_sec"] - 840 and s["timeline_orig"] == before["timeline"]
    assert E.ts_ms(tracks.load(1)[-1]["ts"]) <= s["timeline"]["ended_ms"]
    assert cyc.apply_action("restore_ride", {"ride": "1"})["ok"]
    assert _row(cyc)["duration_sec"] == before["duration_sec"] and len(tracks.load(1)) == len(tps)


def test_a_garage_hop_then_a_stop_is_cut_at_the_start(cyc):
    out = []
    for i in range(90):                                     # 20 m across the garage in 20 s, then standing
        out.append(_pt(T0 + i * 1000, min(i, 20), 0, 3.6 if i < 20 else 0.0, km=min(i, 20) / 1000))
    _ride(T0 + 90_000, out, 600, y0=0)
    _saved(cyc, out)
    r = cyc.apply_action("trim_ride", {"ride": "1", "still": True})
    assert r["ok"] and r["still_cut"]["start"] == "1:00" and r["still_cut"]["end"] == "0:00", r


def test_an_inner_stop_is_not_this_rules_and_a_ride_with_no_still_end_is_not_marked(cyc):
    out = []
    t, y = _ride(T0, out, 600)
    for i in range(0, 120, 5):                              # a two-minute stop in the middle
        out.append(_pt(t + i * 1000, 0, y, 0.0, km=y / 1000))
    _ride(t + 120_000, out, 600, y0=y)
    _saved(cyc, out)
    r = cyc.apply_action("trim_ride", {"ride": "1", "still": True})
    assert r == {"ok": False, "error": "nothing_to_cut"}, r
    assert "timeline_orig" not in _row(cyc) and not os.path.exists(tracks.orig_path(1))
    standing = [_pt(T0 + i * 5000, i % 3, 0, 0.0) for i in range(60)]      # five minutes that never moved
    assert R.still_ends(standing) is None                                  # nothing is cut from it


def test_a_ride_with_no_timeline_gets_one_is_cut_and_is_restored_byte_for_byte(cyc):
    tps = _tail_ride()
    _saved(cyc, tps, timeline=False, laps=[{"n": 1, "duration_sec": 600}, {"n": 2, "duration_sec": 1466}])
    with open(tracks.path(1), "rb") as f:
        track_before = f.read()
    db = cyc._load()
    next(x for x in db["sessions"] if x["id"] == 1)["duration_sec"] = 1800    # it HAD pauses: 30 min of riding
    cyc._save(db)
    row_before = json.dumps(_row(cyc), sort_keys=True)
    from widgets.cycling import told                        # #707 R4: its riding time becomes its clock, and grows
    q = told.confirm_values("trim_ride", {"ride": "1", "still": True})
    assert (q["had"], q["will"]) == ("30:00", "20:25") and "30:00" in q["after"] and "20:25" in q["after"], q
    r = cyc.apply_action("trim_ride", {"ride": "1", "still": True})
    assert r["ok"] and r["still_cut"]["end"] == "14:00" and "pauses were kept" in r["pauses_unknown"], r
    assert (r["was"], r["length"]) == ("30:00", "20:25"), r
    assert _row(cyc)["timeline"]["made"] is True
    assert cyc.apply_action("restore_ride", {"ride": "1"})["ok"]
    after, before = _row(cyc), json.loads(row_before)
    mine = ("moving_sec", "avg_speed_kmh")                 # worked out again by today's counting, never the kept ones
    assert {k: v for k, v in after.items() if k not in mine} == {k: v for k, v in before.items() if k not in mine}
    assert after["moving_sec"] == E.jround(E.moving_time(tracks.load(1))) and after["avg_speed_kmh"] > 0
    with open(tracks.path(1), "rb") as f:
        assert f.read() == track_before


def test_a_segment_inside_the_ride_keeps_its_time(cyc):
    tps = _tail_ride()
    _saved(cyc, tps)
    a, b = tps[20], tps[80]                                 # a stretch of the riding part
    db = cyc._load()
    db["segments"] = [{"id": 1, "name": "Coast road", "start_lat": a["lat"], "start_lng": a["lng"], "end_lat": b["lat"],
                       "end_lng": b["lng"], "distance_m": 1800, "attempts": 0, "pr_time_sec": None}]
    db["next_id"]["segment"] = 2
    cyc._save(db)
    from widgets.cycling import segments as SG
    db = cyc._load()
    SG.process_session_segments(db, 1, tracks.load)
    cyc._save(db)
    before = [x["time_sec"] for x in cyc._load()["attempts"]]
    assert cyc.apply_action("trim_ride", {"ride": "1", "still": True})["ok"]
    assert [x["time_sec"] for x in cyc._load()["attempts"]] == before and before


def test_every_save_cuts_its_still_ends_by_itself(cyc, monkeypatch):
    import time as _time
    now = [float(T0)]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
    cur = cyc._load()["current"]
    ride, lat, seq = ride_samples(cur["warmup_until_ms"] + 1000, 300)
    stand = [{"seq": seq + 1 + i, "kind": "location", "t": cur["warmup_until_ms"] + 301_000 + i * 1000,
              "lat": lat + (i % 3) * 0.00001, "lon": 2.10, "accuracy_m": 8.0, "speed_mps": 0.0} for i in range(400)]
    for piece in (ride, stand):
        for i in range(0, len(piece), R.BATCH_MAX):
            assert cyc.apply_action("samples", {"owner": "phone", "samples": piece[i:i + R.BATCH_MAX]})["ok"]
    now[0] = cur["warmup_until_ms"] + 702_000
    r = cyc.apply_action("stop", {"owner": "phone"})
    assert r["ok"] and r["still_cut"]["undo"] == "restore_ride", r
    s = _row(cyc, r["ride"])
    assert R.still_ends(tracks.load(r["ride"])) is None                     # what is left has no still end
    assert s["timeline_orig"]["ended_ms"] - s["timeline"]["ended_ms"] >= 360_000
    assert 300 <= s["duration_sec"] < 300 + 60                             # by whole minutes: under one kept


def test_every_save_writes_its_timeline_from_the_owner_and_from_another_screen(cyc, monkeypatch):
    """«A saved ride with no timeline»: the one save path writes it whoever saves — the phone that records, another
    screen after the silence, the voice. A ride without one was saved by a build before the timeline was kept."""
    import time as _time
    now = [float(T0)]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    for who in ("phone", "desktop", ""):
        assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
        cur = cyc._load()["current"]
        batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, 120)
        assert cyc.apply_action("samples", {"owner": "phone", "samples": batch})["ok"]
        now[0] = cur["warmup_until_ms"] + 3600_000                          # an hour of silence, then the save
        r = cyc.apply_action("stop", {"owner": who})
        assert r["ok"] and _row(cyc, r["ride"]).get("timeline"), who
        now[0] += 60_000


def test_one_unreadable_sample_is_skipped_and_counted(cyc, monkeypatch):
    """N1 of #706: the engine never fails a batch for one sample it cannot read; it says how many it skipped."""
    import time as _time
    now = [float(T0)]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
    cur = cyc._load()["current"]
    batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, 30)
    bad = [{"kind": "location", "t": "soon"}, "noise", {"t": 5}, {"kind": "location", "t": float("nan")}]
    r = cyc.apply_action("samples", {"owner": "phone", "samples": batch[:10] + bad + batch[10:]})
    assert r["ok"] and r["skipped"] == 4 and r["taken"] == len(batch), r


def test_the_save_never_depends_on_the_cut(cyc, monkeypatch):
    """#707 R2: the ride is saved FIRST and its still ends cut after; a cut that fails leaves a saved, uncut ride and
    says so. A short track whose minutes counted from each end disagree never raises."""
    import time as _time
    now = [float(T0)]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    short = [_pt(T0 + i * 1000, 0, 6 * min(i, 10), 1.0) for i in range(0, 125, 5)]  # 10 s moving, then standing
    assert R.still_ends(short, T0, T0 + 125_000) is None      # the marks from each end disagree: nothing is cut
    assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
    cur = cyc._load()["current"]
    batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, 200)
    assert cyc.apply_action("samples", {"owner": "phone", "samples": batch})["ok"]
    now[0] = cur["warmup_until_ms"] + 600_000

    def boom(*a, **k):
        raise RuntimeError("a cut that fails")
    monkeypatch.setattr(R, "still_ends", boom)
    r = cyc.apply_action("stop", {"owner": "phone"})
    assert r["ok"] and r["still_cut"]["error"] == "not_cut", r
    s = _row(cyc, r["ride"])
    assert s["status"] == "done" and s["timeline"] and "timeline_orig" not in s and cyc._load()["current"] is None


def test_a_silent_end_is_read_over_the_clock(cyc):
    """#707 R1: a phone that does not move sends no position, so a clean stop of ten minutes before the save leaves no
    points, and «start pressed in the garage» is minutes with no fix. The rule reads the ride's clock: the first fix
    stands for the time before it, the last fix for the time after it."""
    out = []
    _, y = _ride(T0 + 180_000, out, 1200)                    # 3 silent minutes, 20 min riding, then 10 silent minutes
    end = E.ts_ms(out[-1]["ts"]) + 600_000
    assert R.still_ends(out) is None or R.still_ends(out) == (None, None)   # the track alone sees nothing
    assert R.still_ends(out, T0, end) == (T0 + 180_000, end - 600_000)
    s = _saved(cyc, out)
    db = cyc._load()
    row = next(x for x in db["sessions"] if x["id"] == 1)
    row["timeline"].update(started_ms=T0, ended_ms=end)
    cyc._save(db)
    r = cyc.apply_action("trim_ride", {"ride": "1", "still": True})
    assert r["ok"] and r["still_cut"] == {"start": "3:00", "end": "10:00"}, r


def test_a_minute_ridden_out_and_back_is_riding_and_one_spike_is_not(cyc):
    """#707 R3: never cut riding. A minute moved when he ends it 30 m away, or when two fixes in a row inside it are
    30 m or more from where it began (150 m out and back in the last minute); one 80 m spike alone does not count."""
    out = []
    t, y = _ride(T0, out, 600)
    base = y - 30                                            # where the last riding fix is
    for i in range(2, 61, 2):                                # the last minute: 150 m out and back, net 0
        out.append(_pt(t - 5000 + i * 1000, 0, base + 150 - abs(150 - 5 * i), 18.0, km=base / 1000))
    assert R.still_ends(out) in (None, (None, None)), R.still_ends(out)
    tail = _tail_ride()
    end = E.ts_ms(tail[-1]["ts"])
    spike = next(p for p in tail if E.ts_ms(p["ts"]) == end - 200_000)
    spike.update(_pt(end - 200_000, 128, E.haversine_km(41.40, 2.10, spike["lat"], 2.10) * 1000, 0.0, acc=40))
    assert R.still_ends(tail) == (None, end - 14 * 60_000)


def test_a_still_cut_is_refused_dry_before_any_question(cyc):
    """#707 N1, N2, N5: `still` with a stretch is refused (one or the other); a still cut with nothing to cut is said
    before he is asked; a ride with no start or end on its row says it has no clock."""
    from widgets.cycling import told
    out = []
    _ride(T0, out, 600)
    _saved(cyc, out)
    assert told.would_refuse("trim_ride", {"ride": "1", "still": True})["error"] == "nothing_to_cut"
    assert told.would_refuse("trim_ride", {"ride": "1", "still": True, "to_s": -60})["error"] == "still_or_stretch"
    assert cyc.apply_action("trim_ride", {"ride": "1", "still": True, "from_s": 60})["error"] == "still_or_stretch"
    assert told.would_refuse("trim_ride", {"ride": "1", "to_s": -60}) is None
    db = cyc._load()
    s = next(x for x in db["sessions"] if x["id"] == 1)
    s.pop("timeline"), s.pop("ended_at")
    cyc._save(db)
    assert cyc.apply_action("trim_ride", {"ride": "1", "still": True})["error"] == "no_clock"
