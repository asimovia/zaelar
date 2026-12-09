"""V2-961 — the average speed is distance over MOVING time, one figure with one owner.

Moving is a speed at or over `engine.MOVING_KMH`, the number at which the recorder's auto-pause ends and
`recorder.still` stops calling a fix standing: a fix's own speed when it carries one, else the one its positions give
(an imported track with no speed field). The live ride, the save, the Stats records and the totals read that one
figure; a stop is not slow riding. A ride saved before this gets it from its track on read (store migration 3).
"""
from __future__ import annotations

from tests.browser.unit.cycling.conftest import ride_samples, straight_track
from widgets.cycling import engine as E, recorder as R, tracks


def _feed(cyc, samples):
    for i in range(0, len(samples), R.BATCH_MAX):
        assert cyc.apply_action("samples", {"owner": "phone", "samples": samples[i:i + R.BATCH_MAX]})["ok"]


def test_a_stop_in_the_middle_does_not_lower_the_average(cyc, monkeypatch):
    """5 min at 21.6 km/h, 3 min standing (auto-pause off), 5 min more: the average stays ~21.6, live and saved."""
    import time as _time
    now = [0.0]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    from tests.browser.unit.cycling.conftest import T0
    now[0] = float(T0)
    assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
    t0 = cyc._load()["current"]["warmup_until_ms"] + 1000
    a, lat, seq = ride_samples(t0, 300)
    stand = [{"seq": seq + 1 + i, "kind": "location", "t": t0 + 300_000 + i * 1000, "lat": lat, "lon": 2.10,
              "accuracy_m": 5.0, "speed_mps": 0.0} for i in range(180)]
    b, _, _ = ride_samples(t0 + 480_000, 300, lat0=lat, seq0=seq + 200)
    _feed(cyc, a + stand + b)
    now[0] = t0 + 780_000
    db = cyc._load()
    live = cyc._live(db, db["current"], now[0])
    assert 20 < live["avg_speed_kmh"] < 23, live                     # live, over the same moving time
    r = cyc.apply_action("stop", {"owner": "phone"})
    s = next(x for x in cyc._load()["sessions"] if x["id"] == r["ride"])
    assert 20 < s["avg_speed_kmh"] < 23, s                          # the clock would say ~16.6
    assert 560 <= s["moving_sec"] <= 620, s
    from datetime import datetime
    from widgets.cycling import stats as ST, totals as TT
    after = datetime.fromtimestamp((t0 + 3600_000) / 1000).astimezone()
    assert ST.stats(cyc._load(), "all", now=after)["records"]["fastest_avg_kmh"]["value"] == s["avg_speed_kmh"]
    assert TT.totals(cyc._load(), "all", after)["time_sec"] == s["moving_sec"]


def test_a_track_with_no_speed_field_counts_moving_from_its_positions():
    """An imported ride: no speed on its fixes; 60 points riding, 24 standing (same place), 5 s apart."""
    tps = straight_track(60) + [dict(p) for p in straight_track(24, speed_mps=0.0, t0=0)]
    last = tps[59]
    for i, p in enumerate(tps[60:]):
        p.update(ts=E.iso(E.ts_ms(last["ts"]) + (i + 1) * 5000), lat=last["lat"], lng=last["lng"])
    for p in tps:
        p.pop("speed_kmh")
    st = E.compute_session_stats(tps)
    assert st["moving_time_sec"] == 59 * 5, st
    assert abs(st["avg_speed_kmh"] - 21.6) < 0.5, st


def test_a_ride_saved_before_gets_its_moving_time_on_read(cyc):
    """Store v2: a ride whose average was worked out over the clock gets moving time and its average from its track."""
    from tests.browser.unit.cycling.conftest import T0
    tps = straight_track(60)
    for i in range(24):                                              # two minutes standing at the end
        tps.append({**tps[59], "ts": E.iso(T0 + (60 + i) * 5000), "speed_kmh": 0.0})
    db = cyc._load()
    db["_v"] = 2
    db["sessions"] = [{"id": 1, "status": "done", "name": "Coast", "started_at": tps[0]["ts"], "ended_at": tps[-1]["ts"],
                       "duration_sec": 415, "distance_km": 1.77, "avg_speed_kmh": 15.4, "bike_id": None}]
    from widgets import store
    store.save("cycling", db)
    tracks.rewrite(1, tps)
    s = cyc._load()["sessions"][0]
    assert s["moving_sec"] == 59 * 5 and 21 < s["avg_speed_kmh"] < 22, s


def test_a_standing_fix_that_drifts_is_not_moving():
    """8 m of GPS drift in 5 s reads 5.8 km/h from the positions; the fix's own speed says he stands."""
    assert E.moving_s(0.008, 5, 0.0) == 0.0
    assert E.moving_s(0.008, 5) == 5                                 # no speed field: the positions decide
    assert E.moving_s(0.0, 5, E.MOVING_KMH) == 5 and E.moving_s(0.0, 5, E.MOVING_KMH - 0.1) == 0.0
