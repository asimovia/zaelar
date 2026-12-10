"""V2-961 — the average speed is distance over MOVING time, one figure with one counting.

Moving: a step between two fixes counts its seconds when BOTH say he moved — the speed its positions give and, when
the fix carries one, its own speed (the lower against `engine.MOVING_KMH`, the number at which the recorder's
auto-pause ends). A still phone sends no fix, so a stop is one long step that its positions call still; GPS drift
while standing moves the positions and the fix's own speed calls it still. `engine.moving_time` counts a track inside
the ride's clock only (no second of a pause): the live ride adds its new steps with it, the save counts the whole
track with it, so the two agree. The ride's page, the list, the Stats record and the totals read the ride's own
`moving_sec`. The average is the km of the moving steps over their seconds (`engine.moving`), one set of steps: the
ride's distance also counts drift while standing, and over the moving time it would put hours of drift into seconds
of riding. A ride saved before gets both from its track on read (store migrations 3 and 4), written once.
"""
from __future__ import annotations

import json
import os

from tests.browser.unit.cycling.conftest import T0, ride_samples, straight_track
from widgets.cycling import engine as E, trackstats as TS, recorder as R, tracks


def _feed(cyc, samples):
    for i in range(0, len(samples), R.BATCH_MAX):
        assert cyc.apply_action("samples", {"owner": "phone", "samples": samples[i:i + R.BATCH_MAX]})["ok"]


def _ride(cyc, monkeypatch, pieces, end_after_ms, between=None):
    """Start a ride on a fixed clock, feed `pieces(t0)` (each a list of samples; `between(i)` runs before piece i),
    and save it `end_after_ms` after t0. Returns (the live figures just before the save, the saved row)."""
    import time as _time
    now = [float(T0)]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
    t0 = cyc._load()["current"]["warmup_until_ms"] + 1000
    for i, piece in enumerate(pieces(t0)):
        if between:
            between(i, now, t0)
        _feed(cyc, piece)
    now[0] = t0 + end_after_ms
    db = cyc._load()
    live = cyc._live(db, db["current"], now[0])
    r = cyc.apply_action("save", {"owner": "phone"})
    return live, next(x for x in cyc._load()["sessions"] if x["id"] == r["ride"])


def _sound(s):
    """Any saved ride: moving time never exceeds its clock; average × moving time is the km of the moving steps, never
    more than its distance; and the average is never above its top speed."""
    assert 0 < s["moving_sec"] <= s["duration_sec"], s
    assert s["avg_speed_kmh"] * s["moving_sec"] / 3600 <= s["distance_km"] + 0.05, s
    assert s["avg_speed_kmh"] <= s["max_speed_kmh"], s


def test_a_three_minute_stop_with_no_fix_is_not_moving_live_or_saved(cyc, monkeypatch):
    """5 min riding, then the phone sends nothing for 3 min (he stands), then 5 min more: the stop is ONE step of
    180 s whose positions say still — whatever speed the fix that ends it carries."""
    def pieces(t0):
        a, lat, seq = ride_samples(t0, 300)
        b, _, _ = ride_samples(t0 + 480_000, 300, lat0=lat + 5 / 111_195, seq0=seq + 10)
        return [a, b]
    live, s = _ride(cyc, monkeypatch, pieces, 780_000)
    assert 560 <= s["moving_sec"] <= 620 and 20 < s["avg_speed_kmh"] < 23, s     # the clock would say ~16.6
    assert abs(live["avg_speed_kmh"] - s["avg_speed_kmh"]) < 0.3, (live, s)       # live and saved: one counting
    _sound(s)
    from datetime import datetime
    from widgets.cycling import stats as ST, totals as TT
    after = datetime.fromtimestamp((T0 + 3_600_000) / 1000).astimezone()
    assert ST.stats(cyc._load(), "all", now=after)["records"]["fastest_avg_kmh"]["value"] == s["avg_speed_kmh"]
    assert TT.totals(cyc._load(), "all", after)["time_sec"] == s["moving_sec"]


def test_a_pause_pressed_while_rolling_is_not_moving(cyc, monkeypatch):
    """He pauses for 2 min and the fixes keep coming at riding speed: by pausing he said it is not riding."""
    def pieces(t0):
        a, lat, seq = ride_samples(t0, 300)
        b, lat, seq = ride_samples(t0 + 300_000, 120, lat0=lat, seq0=seq)
        c, _, _ = ride_samples(t0 + 420_000, 300, lat0=lat, seq0=seq)
        return [a, b, c]

    def between(i, now, t0):
        if i in (1, 2):
            now[0] = t0 + (300_000 if i == 1 else 420_000)
            from widgets.cycling import data
            assert data.apply_action("pause" if i == 1 else "resume", {})["ok"]
    live, s = _ride(cyc, monkeypatch, pieces, 720_000, between)
    assert s["moving_sec"] <= s["duration_sec"] <= 610 and s["moving_sec"] >= 580, s
    assert abs(live["avg_speed_kmh"] - s["avg_speed_kmh"]) < 0.3, (live, s)
    _sound(s)


def test_a_four_minute_hole_between_far_fixes_is_moving_live_and_saved(cyc, monkeypatch):
    """A tunnel: no fix for 4 min, the next one 1.4 km on. Its distance is counted, and so is its time, both ways."""
    def pieces(t0):
        a, lat, seq = ride_samples(t0, 300)
        b, _, _ = ride_samples(t0 + 540_000, 300, lat0=lat + 6 * 240 / 111_195, seq0=seq + 10)
        return [a, b]
    live, s = _ride(cyc, monkeypatch, pieces, 840_000)
    assert s["moving_sec"] >= 820 and 20 < s["avg_speed_kmh"] < 23, s
    assert abs(live["avg_speed_kmh"] - s["avg_speed_kmh"]) < 0.3, (live, s)
    _sound(s)


def test_the_standing_tail_no_longer_moves_the_average_when_it_is_cut(cyc):
    """The track shaped like a measured ride (20 min riding, then a long standing tail with drift): its average
    before the still-ends cut and after it are the same, since the tail was never moving."""
    from tests.browser.unit.cycling.test_a_ride_is_saved_from_where_he_moves_to_where_he_stops import _saved, _tail_ride
    _saved(cyc, _tail_ride())
    db = cyc._load()
    from widgets.cycling import ride_edit as RE
    s = next(x for x in db["sessions"] if x["id"] == 1)
    RE.moving(s)
    before = s["avg_speed_kmh"]
    cyc._save(db)
    assert cyc.apply_action("trim_ride", {"ride": "1", "still": True})["ok"]
    after = next(x for x in cyc._load()["sessions"] if x["id"] == 1)
    assert abs(before - after["avg_speed_kmh"]) <= 0.2, (before, after["avg_speed_kmh"])
    _sound(after)


def test_a_track_with_no_speed_field_counts_moving_from_its_positions():
    """An imported ride: no speed on its fixes; 60 points riding, 24 standing (same place), 5 s apart."""
    tps = straight_track(60) + [dict(p) for p in straight_track(24, speed_mps=0.0, t0=0)]
    last = tps[59]
    for i, p in enumerate(tps[60:]):
        p.update(ts=E.iso(E.ts_ms(last["ts"]) + (i + 1) * 5000), lat=last["lat"], lng=last["lng"])
    for p in tps:
        p.pop("speed_kmh")
    st = TS.compute_session_stats(tps)
    assert st["moving_time_sec"] == 59 * 5, st
    assert abs(st["avg_speed_kmh"] - 21.6) < 0.5, st


def test_a_step_moves_only_when_its_positions_and_its_own_speed_both_say_so():
    assert E.moving_s(0.008, 5, 0.0) == 0.0                         # drift: 5.8 km/h by positions, the fix says still
    assert E.moving_s(0.008, 5) == 5                                 # no speed field: the positions decide
    assert E.moving_s(0.005, 180, 21.6) == 0.0                       # a stop: one long step, still by its positions
    assert E.moving_s(1.44, 240, 21.6) == 240                        # a tunnel: both say moving
    fast = 0.0139                                                    # 10 km/h over 5 s
    assert E.moving_s(fast, 5, E.MOVING_KMH) == 5 and E.moving_s(fast, 5, E.MOVING_KMH - 0.1) == 0.0


def test_a_ride_saved_before_gets_its_moving_time_on_read_written_once(cyc):
    """Store v2: a ride whose average was over the clock gets moving time and its average from its track, by today's
    counting (an old thumbnail cache is never read for it), and the store is written once right after."""
    from widgets import store
    tps = straight_track(60)
    for i in range(24):                                              # two minutes standing at the end
        tps.append({**tps[59], "ts": E.iso(T0 + (60 + i) * 5000), "speed_kmh": 0.0})
    db = cyc._load()
    db["_v"] = 2
    db["sessions"] = [{"id": 1, "status": "done", "name": "Coast", "started_at": tps[0]["ts"], "ended_at": tps[-1]["ts"],
                       "duration_sec": 415, "distance_km": 1.77, "avg_speed_kmh": 15.4, "bike_id": None}]
    store.save("cycling", db)
    tracks.rewrite(1, tps)
    with open(tracks.thumb_path(1), "w", encoding="utf-8") as f:   # an old cache, by the old rule: never read for it
        json.dump({"path": "M0 0", "moving_sec": 999, "stamp": [0, 0]}, f)
    s = cyc._load()["sessions"][0]
    assert s["moving_sec"] == 59 * 5 and 21 < s["avg_speed_kmh"] < 22, s
    with open(os.path.join(store.DATA_DIR, "cycling", "state.json"), encoding="utf-8") as f:
        on_disk = json.load(f)
    assert on_disk["_v"] == cyc.DB_VERSION and on_disk["sessions"][0]["moving_sec"] == 59 * 5 and "_migrated" not in on_disk


def test_one_ride_that_cannot_be_worked_out_loses_no_row_and_the_others_go_on(cyc, monkeypatch):
    """Store v2 with three rides: one track is broken (a fix whose latitude is not a number), one never moved. The
    migration never raises — the host's store would answer it with the seed, and the next write would save that over
    his rides — so the broken one keeps its row untouched, the still one gets None (the totals count its clock), the
    good one gets its moving time, and the store is written once."""
    from widgets import store
    good = straight_track(60)
    still = [{**good[0], "ts": E.iso(T0 + k * 5000), "speed_kmh": 0.0} for k in range(24)]
    broken = straight_track(10)
    broken[5] = {**broken[5], "lat": "x"}
    db = cyc._load()
    db["_v"] = 2
    row = {"status": "done", "name": "Coast", "started_at": good[0]["ts"], "ended_at": good[-1]["ts"],
           "duration_sec": 400, "distance_km": 1.77, "avg_speed_kmh": 15.4, "bike_id": None}
    db["sessions"] = [{**row, "id": i} for i in (1, 2, 3)]
    store.save("cycling", db)
    for i, tps in ((1, good), (2, broken), (3, still)):
        tracks.rewrite(i, tps)
    writes = []
    real = cyc._save
    monkeypatch.setattr(cyc, "_save", lambda d: (writes.append(1), real(d)))
    got = {s["id"]: s for s in cyc._load()["sessions"]}
    assert sorted(got) == [1, 2, 3] and len(writes) == 1, (got, writes)
    assert got[1]["moving_sec"] == 59 * 5
    assert "moving_sec" not in got[2] and got[2]["avg_speed_kmh"] == 15.4          # untouched, said in the log
    assert got[3]["moving_sec"] is None and got[3]["avg_speed_kmh"] == 15.4
    from widgets.cycling import totals as TT
    assert TT._moving(got[3]) == 400
    assert sorted(s["id"] for s in cyc._load()["sessions"]) == [1, 2, 3] and len(writes) == 1


def test_a_ride_in_flight_across_an_update_counts_its_moving_time_once_from_its_track(cyc, monkeypatch):
    """A live row made by a build before the count has no `moving_s`: the next batch counts it once from its track,
    so the live average is the save's."""
    def pieces(t0):
        a, lat, seq = ride_samples(t0, 300)
        b, _, _ = ride_samples(t0 + 300_000, 300, lat0=lat, seq0=seq)
        return [a, b]

    def between(i, now, t0):
        if i == 1:
            db = cyc._load()
            db["current"].pop("moving_s", None)
            db["current"].pop("moving_km", None)
            db["current"].pop("last_tp", None)
            cyc._save(db)
    live, s = _ride(cyc, monkeypatch, pieces, 600_000, between)
    assert abs(live["avg_speed_kmh"] - s["avg_speed_kmh"]) < 0.3 and s["moving_sec"] >= 580, (live, s)


def _drift_track(drift_steps=3786, moving_steps=20, step_ms=2500):
    """A ride that hardly moved: tens of seconds riding at ~14 km/h, then hours standing whose positions drift a few
    tenths of a metre each fix (the fix's own speed says still). Its distance over every step is mostly drift."""
    tps = straight_track(moving_steps + 1, speed_mps=4.0, every_s=step_ms / 1000)
    last = tps[-1]
    for i in range(drift_steps):
        tps.append({**last, "ts": E.iso(E.ts_ms(last["ts"]) + (i + 1) * step_ms), "speed_kmh": 0.0,
                    "lat": last["lat"] + (3e-6 if i % 2 else 0.0)})
    return tps


def test_a_ride_of_hours_of_drift_and_seconds_of_riding_is_not_fast():
    """The average is the moving steps' km over their seconds, never above the ride's top speed. The distance is the
    one rule of what a ride counts (`engine.counted`): sub-metre drift is no step, as the recorder never adds it."""
    st = TS.compute_session_stats(_drift_track())
    assert st["moving_time_sec"] <= 60 and 0.15 < st["distance_km"] < 0.3, st    # the riding, not hours of drift
    assert 12 < st["avg_speed_kmh"] < 16 and st["avg_speed_kmh"] <= st["max_speed_kmh"], st


def test_a_ride_migrated_by_3_gets_its_average_over_the_moving_steps_on_read(cyc):
    """Store v3: the drift ride's average was its whole distance over seconds of moving (tens of km/h on a ride that
    hardly moved). Migration 4 works it out again from its track; its distance is not moved; written once."""
    from widgets import store
    tps = _drift_track()
    db = cyc._load()
    db["_v"] = 3
    db["sessions"] = [{"id": 1, "status": "done", "started_at": tps[0]["ts"], "ended_at": tps[-1]["ts"],
                       "duration_sec": 9482, "distance_km": 2.1, "moving_sec": 49, "avg_speed_kmh": 154.3,
                       "max_speed_kmh": 16.0, "bike_id": None}]
    store.save("cycling", db)
    tracks.rewrite(1, tps)
    s = cyc._load()["sessions"][0]
    assert s["distance_km"] == 2.1 and s["moving_sec"] <= 60, s
    assert 12 < s["avg_speed_kmh"] < 16 and s["avg_speed_kmh"] <= s["max_speed_kmh"], s
    with open(os.path.join(store.DATA_DIR, "cycling", "state.json"), encoding="utf-8") as f:
        assert json.load(f)["sessions"][0]["avg_speed_kmh"] == s["avg_speed_kmh"]


def test_a_store_stamped_2_whose_rides_carry_moving_sec_gets_the_new_average(cyc):
    """An older image writing a newer store stamps it 2 and keeps `moving_sec`: coming forward every saved ride is
    worked out again all the same — the field is not a sign the average is right."""
    from widgets import store
    tps = _drift_track()
    db = cyc._load()
    db["_v"] = 2
    db["sessions"] = [{"id": 1, "status": "done", "started_at": tps[0]["ts"], "ended_at": tps[-1]["ts"],
                       "duration_sec": 9482, "distance_km": 2.1, "moving_sec": 49, "avg_speed_kmh": 154.3,
                       "max_speed_kmh": 16.0, "bike_id": None}]
    store.save("cycling", db)
    tracks.rewrite(1, tps)
    s = cyc._load()["sessions"][0]
    assert s["distance_km"] == 2.1 and 12 < s["avg_speed_kmh"] < 16, s


def _jumpy_track():
    """14 km of riding at 6 m/s, one fix per 5 s, with three jumps of the fix: a fix 2 km off and back, 5 s each way."""
    from widgets.cycling.engine import iso
    tps, lat = [], 41.40
    for i in range(470):
        if i:
            lat += 30 / 111_195
        far = i in (100, 250, 400)
        tps.append({"ts": iso(T0 + i * 5000), "lat": lat + (2.0 / 111.195 if far else 0), "lng": 2.10, "speed_kmh": 21.6,
                    "source": "gps"})
    return tps


def test_a_step_the_distance_leaves_out_is_never_moving():
    """One rule (`engine.counted`) for the steps the distance counts, read by `moving` and the stats' sum: a jump of the
    fix (2 km in 5 s) is in none, and the average stays the riding. «Moving km ≤ distance» holds on these rides, NOT by
    construction: a stored distance can come from elsewhere (an import, an older rule, a stretch `reconstruct_gaps`
    added) — so it is tested, never clamped."""
    tps = _jumpy_track()
    pts = [(E.ts_ms(p["ts"]), p) for p in tps]
    dist = sum(E.haversine_km(a["lat"], a["lng"], b["lat"], b["lng"]) for (ta, a), (tb, b) in zip(pts, pts[1:])
               if E.counted(E.haversine_km(a["lat"], a["lng"], b["lat"], b["lng"]), (tb - ta) / 1000))
    sec, km = E.moving(tps)
    assert km <= dist + 1e-6 and 13.5 < dist < 14.5, (km, dist)
    assert abs(TS.compute_session_stats(tps)["distance_km"] - dist) < 0.01       # the stats' sum: the same rule
    assert 21 < E.avg_kmh(km, sec) < 22.5, E.avg_kmh(km, sec)
    assert E.counted(1.44, 240) and not E.counted(2.0, 5)               # a tunnel counts its line; a jump never


def test_a_store_stamped_4_gets_the_average_without_the_jumps(cyc):
    """Migration 5: a ride saved with jumps of the fix in its track had its moving km above its distance (an average
    over km it never rode). Worked out again from its track, each ride in its own guard; its distance is not moved."""
    from widgets import store
    tps = _jumpy_track()
    db = cyc._load()
    db["_v"] = 4
    db["sessions"] = [{"id": 1, "status": "done", "started_at": tps[0]["ts"], "ended_at": tps[-1]["ts"],
                       "duration_sec": 2345, "distance_km": 14.07, "moving_sec": 2345, "avg_speed_kmh": 30.4,
                       "max_speed_kmh": 23.0, "bike_id": None}]
    store.save("cycling", db)
    tracks.rewrite(1, tps)
    s = cyc._load()["sessions"][0]
    assert s["distance_km"] == 14.07 and 21 < s["avg_speed_kmh"] < 22.5, s
    assert s["avg_speed_kmh"] * s["moving_sec"] / 3600 <= s["distance_km"] + 0.05, s     # moving km within the distance


def test_the_shape_of_the_ride_measured_two_teleports_and_every_fix_twice(cyc):
    """The ride measured on a real store: two jumps of the fix (≈5.9 km in 11 s) inside, and its track holding every
    fix twice. Read once per fix, with the jumps in neither figure: the moving km are never above the distance, the
    average is the riding, and migration 5 brings it there on read."""
    from widgets import store
    tps = _jumpy_track()
    del tps[250]                                         # two teleports, not three
    doubled = [q for p in tps for q in (p, dict(p))]
    db = cyc._load()
    db["_v"] = 4
    db["sessions"] = [{"id": 1, "status": "done", "started_at": tps[0]["ts"], "ended_at": tps[-1]["ts"],
                       "duration_sec": 2345, "distance_km": 14.07, "avg_speed_kmh": 10.6, "max_speed_kmh": 23.0,
                       "bike_id": None}]
    store.save("cycling", db)
    tracks.append(1, doubled)                            # a file as the import left it: every fix twice
    assert len(tracks.load(1)) == len(tps)               # each fix read once
    s = cyc._load()["sessions"][0]
    assert 21 < s["avg_speed_kmh"] < 22.5 and s["avg_speed_kmh"] <= s["max_speed_kmh"], s
    assert s["avg_speed_kmh"] * s["moving_sec"] / 3600 <= s["distance_km"] + 0.05, s


def test_the_same_points_written_twice_leave_the_track_as_once(cyc):
    """The writers of a closed ride (`rewrite`, `merge`) write each fix once: the same input merged twice — a
    `reconstruct_gaps` run again — leaves the file as one run, and rewriting a doubled file cleans it."""
    tps = straight_track(40, speed_mps=5.0, every_s=5)
    tracks.rewrite(7, tps[:20])
    tracks.merge(7, tps[20:])
    tracks.merge(7, tps[20:])
    with open(tracks.path(7), encoding="utf-8") as f:
        assert sum(1 for line in f if line.strip()) == 40
    tracks.append(7, tps)                                # every fix twice on disk
    tracks.rewrite(7, [q for p in tps for q in (p, dict(p))])
    with open(tracks.path(7), encoding="utf-8") as f:
        assert sum(1 for line in f if line.strip()) == 40
