"""V2-901 — his bikes: a ride on pedals is not compared with one on an electric bike.

Each ride carries its bike (`bike_id`), each bike its kind (`pedal` | `electric`). A ride starts on the bike in use;
«today I'm on the electric» sets it (and the running ride's). With «compare me only with the same kind» on — the
default — the ghost's rivals and the PR it races are the attempts ridden on that kind; an unassigned ride is nobody's
rival then. A store written before bikes existed opens with every ride unassigned. Deleting a bike never deletes a
ride: with rides and no answer it says how many, then they stay unassigned or move to another bike.
"""
from __future__ import annotations

from widgets import store
from widgets.cycling import bikes as BK
from widgets.cycling import ghost as G


def _seed(cyc):
    """Two bikes, three saved rides through one segment: pedal 400 s, electric 300 s, unassigned 380 s."""
    a = cyc.apply_action
    pedal = a("add_bike", {"name": "Road bike", "kind": "pedal"})["bike"]
    ebike = a("add_bike", {"name": "Commuter", "kind": "electric"})["bike"]
    db = cyc._load()
    db["sessions"] = [{"id": i, "status": "done", "started_at": f"2026-11-0{i}T08:00:00.000Z", "bike_id": b}
                      for i, b in ((1, pedal["id"]), (2, ebike["id"]), (3, None))]
    db["segments"] = [{"id": 7, "name": "The climb", "distance_m": 2000, "pr_time_sec": 300, "pr_session_id": 2,
                       "start_lat": 41.4, "start_lng": 2.1, "end_lat": 41.41, "end_lng": 2.11, "attempts": 3}]
    db["attempts"] = [{"id": n, "segment_id": 7, "session_id": s, "time_sec": t, "is_pr": int(t == 300),
                       "started_at": f"2026-11-0{s}T08:10:00.000Z", "ended_at": f"2026-11-0{s}T08:15:00.000Z"}
                      for n, s, t in ((1, 1, 400), (2, 2, 300), (3, 3, 380))]
    db["next_id"].update(session=4, segment=8, attempt=4)
    cyc._save(db)
    return pedal, ebike


def test_an_old_store_opens_with_every_ride_unassigned(cyc):
    store.save("cycling", {"_v": 1, "status": "idle", "sessions": [{"id": 1, "status": "done"}], "segments": []})
    db = cyc._load()
    assert db["_v"] == 2 and db["bikes"] == [] and db["sessions"][0]["bike_id"] is None
    assert db["bike_pref"] == {"current": None, "same_kind": True}


def test_a_ride_starts_on_the_bike_in_use_and_he_can_change_it(cyc):
    pedal, ebike = _seed(cyc)
    a = cyc.apply_action
    assert cyc.view_data()["bike"]["id"] == pedal["id"]                       # the first bike added is in use
    assert a("set_bike", {"kind": "electric"})["bike"]["id"] == ebike["id"]   # «today I'm on the electric»
    rid = a("start", {})["ride"]
    assert next(s for s in cyc._load()["sessions"] if s["id"] == rid)["bike_id"] == ebike["id"]
    a("set_bike", {"bike": "road bike"})                                       # changed while riding: the ride too
    db = cyc._load()
    assert db["current"]["bike_id"] == pedal["id"] and next(s for s in db["sessions"] if s["id"] == rid)["bike_id"] == pedal["id"]
    a("set_bike", {"ride": "1", "unassigned": True})                           # a saved ride, left without one
    assert next(s for s in cyc._load()["sessions"] if s["id"] == 1)["bike_id"] is None
    assert a("add_bike", {"name": "Gravel", "kind": "cargo"})["ok"] is False   # a kind is pedal or electric


def test_the_ghost_races_only_the_same_kind_and_its_pr(cyc):
    pedal, ebike = _seed(cyc)
    db = cyc._load()
    assert BK.compare_kind(db) == "pedal"
    g = G.segment_ghost(db, 7, BK.compare_kind(db))
    assert [r["time_sec"] for r in g["attempts"]] == [400]                     # not the electric 300, not the unassigned
    assert g["attempts"][0]["is_pr"] == 1                                       # the pedal PR is the pedal best
    assert BK.segments_for(db, "pedal")[0]["pr_time_sec"] == 400               # the live ghost judges the finish on it
    cyc.apply_action("set_compare", {"same_kind": False})
    db = cyc._load()
    allg = G.segment_ghost(db, 7, BK.compare_kind(db))
    assert BK.compare_kind(db) is None and [r["time_sec"] for r in allg["attempts"]] == [300, 380, 400]
    assert [r["kind"] for r in allg["attempts"]] == ["electric", None, "pedal"]  # each rival says its kind
    assert cyc.view_data()["same_kind"] is False


def test_deleting_a_bike_keeps_its_rides(cyc):
    pedal, ebike = _seed(cyc)
    a = cyc.apply_action
    asked = a("delete_bike", {"bike": "Commuter"})
    assert asked["ok"] is False and asked["error"] == "has_rides" and asked["rides"] == 1
    assert a("delete_bike", {"bike": "Commuter", "rides": "move", "to": "Road bike"})["ok"]
    db = cyc._load()
    assert [b["name"] for b in db["bikes"]] == ["Road bike"] and next(s for s in db["sessions"] if s["id"] == 2)["bike_id"] == pedal["id"]
    assert a("delete_bike", {"bike": "Road bike", "rides": "unassign"})["ok"]
    db = cyc._load()
    assert db["bikes"] == [] and len(db["sessions"]) == 3 and all(s["bike_id"] is None for s in db["sessions"])
    assert cyc.view_data()["unassigned_rides"] == 3
