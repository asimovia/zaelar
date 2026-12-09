"""V2-961 P4a — one saved ride's page reads ONE series, and the saved laps get their first reader.

The charts, the map's colour and the scrubber read the same rows `[km, lat, lng, alt, speed, hr, t]`, so a scrub at
row i is one instant on all of them. Time in zone counts a reading until the next one, never across a hole longer
than a GPS gap. The laps the recorder worked out at the save come back as they were saved. Each segment crossed says
where on the series it starts and ends, and his position and PR among rides of ITS kind when the kinds are kept
apart (never the kind of the bike in use today).
"""
from __future__ import annotations

from tests.browser.unit.cycling.conftest import straight_track
from widgets.cycling import ride_page as RP
from widgets.cycling import segments as SG
from widgets.cycling import tracks


def _saved(cyc, track, name, laps=None, bike=None):
    db = cyc._load()
    rid = SG._next_id(db, "session")
    db["sessions"].append({"id": rid, "status": "done", "started_at": track[0]["ts"], "ended_at": track[-1]["ts"],
                           "name": name, "distance_km": 2.0, "duration_sec": 400, "start_lat": track[0]["lat"],
                           "start_lng": track[0]["lng"], "locality": None, "weather_temp_c": None, "laps": laps or [], "bike_id": bike})
    cyc._save(db)
    tracks.append(rid, track)
    return rid


def test_one_series_feeds_the_charts_the_map_and_the_scrubber(cyc):
    _saved(cyc, straight_track(80, 6.0, hr=130, climb_per_pt=0.5), "Hills", laps=[{"n": 1, "duration_sec": 200, "distance_km": 1.2}])
    det = cyc.apply_action("ride_detail", {"ride": "Hills"})
    s = det["series"]
    assert det["ok"] and len(s) == 80 and all(len(r) == 7 for r in s)
    assert det["cols"] == ["km", "lat", "lng", "alt", "speed", "hr", "t"]                     # the read owns the shape
    assert s[0][0] == 0 and s[-1][0] > 2.3 and all(b[0] >= a[0] for a, b in zip(s, s[1:]))     # km only grows
    assert s[-1][6] == 79 * 5 and s[-1][3] > s[0][3] and s[10][5] == 130 + 10 % 7               # t, altitude, hr
    assert det["laps"] == [{"n": 1, "duration_sec": 200, "distance_km": 1.2}]                    # as saved
    assert det["splits"] and "route" not in det                   # the editor reads its own line (`segment_track`)


def test_time_in_zone_counts_readings_and_never_a_hole(cyc):
    pts = straight_track(40, 6.0, hr=130)                     # 130..136: Z2 and Z3 for the default age (HR max 190)
    z = {x["zone"]: x["sec"] for x in RP.zones_of(pts, None)}
    assert sum(z.values()) == 39 * 5 and z["z2"] > 0 and z["z3"] > 0 and z["z5"] == 0
    hole = pts[:20] + straight_track(20, 6.0, hr=130, t0=1_800_000_000_000 + 20 * 5000 + 600_000)
    assert sum(x["sec"] for x in RP.zones_of(hole, None)) == 38 * 5                       # the 10-min hole counts nothing
    assert RP.zones_of(straight_track(20, 6.0), None) == []                              # no heart rate, no zones


def test_a_segment_crossed_says_where_it_sits_and_his_position(cyc):
    _saved(cyc, straight_track(80, 6.0, t0=1_700_000_000_000), "Monday")
    _saved(cyc, straight_track(80, 6.0, t0=1_700_100_000_000, slow=(10, 50, 0.7)), "Tuesday")
    assert cyc.apply_action("create_segment", {"ride": "Monday", "name": "The climb", "from_km": 0.3, "to_km": 1.5})["ok"]
    a = cyc.apply_action("ride_detail", {"ride": "Tuesday"})["attempts"][0]
    lo, hi = a["rows"]
    assert 0 < lo < hi < 79 and a["position"] == 2 and a["of"] == 2 and a["pr_time_sec"] < a["time_sec"]


def test_a_ride_is_compared_within_its_own_kind_not_the_bike_in_use(cyc):
    db = cyc._load()
    db["bikes"] = [{"id": 1, "name": "Road", "kind": "pedal"}, {"id": 2, "name": "City", "kind": "electric"}]
    db["bike_pref"] = {"current": 2, "same_kind": True}                    # today he is on the electric
    cyc._save(db)
    _saved(cyc, straight_track(80, 6.0, t0=1_700_000_000_000), "Fast pedal", bike=1)
    _saved(cyc, straight_track(80, 6.0, t0=1_700_100_000_000, slow=(10, 50, 0.7)), "Slow pedal", bike=1)
    _saved(cyc, straight_track(80, 9.0, t0=1_700_200_000_000), "Electric", bike=2)
    assert cyc.apply_action("create_segment", {"ride": "Fast pedal", "name": "The climb", "from_km": 0.3, "to_km": 1.5})["ok"]
    a = cyc.apply_action("ride_detail", {"ride": "Slow pedal"})["attempts"][0]
    pedal = sorted(x["time_sec"] for x in cyc._load()["attempts"] if x["session_id"] != 3)
    assert (a["position"], a["of"], a["pr_time_sec"]) == (2, 2, pedal[0]), a          # disarmed (the bike in use): no position
