"""V2-901 — his bikes: a ride on pedals is not compared with one on an electric bike.

Each ride carries its bike (`bike_id`), each bike its kind (`pedal` | `electric`). A ride starts on the bike in use;
«today I'm on the electric» sets it (and the running ride's). With «compare me only with the same kind» on — the
default — the ghost's rivals and the PR it races are the attempts ridden on that kind, and a ride on no bike: its class
is unknown, so it enters every comparison and no bike is deduced for its day (V2-961 C). A store written before bikes existed opens with every ride unassigned. Deleting a bike never deletes a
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
    assert db["_v"] == cyc.DB_VERSION and db["bikes"] == [] and db["sessions"][0]["bike_id"] is None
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
    assert [r["time_sec"] for r in g["attempts"]] == [380, 400]                # not the electric 300; the unknown class enters
    assert g["attempts"][0]["is_pr"] == 1                                       # the PR is the best of that comparison
    assert BK.segments_for(db, "pedal")[0]["pr_time_sec"] == 380               # the live ghost judges the finish on it
    cyc.apply_action("set_option", {"key": "same_kind", "value": False})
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


# ── The ghost is an accessory of the recording: no rivals is a normal state, and its failure never drops a sample ──

import pytest  # noqa: E402

from tests.browser.unit.cycling.conftest import ride_samples  # noqa: E402


@pytest.fixture
def clock(monkeypatch, cyc):
    import time as _time
    now = [1_800_000_000_000.0]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    return now


def _ride_into_the_segment(cyc, seconds=40):
    """Start a ride at the segment's start (41.4, 2.1) and send its batches: what the action answered, the view."""
    cyc.apply_action("start", {})
    cyc.apply_action("claim", {"owner": "phone"})
    cur = cyc._load()["current"]
    batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, seconds)
    half = len(batch) // 2
    r1 = cyc.apply_action("samples", {"owner": "phone", "samples": batch[:half]})     # enters the segment
    r2 = cyc.apply_action("samples", {"owner": "phone", "samples": batch[half:]})     # is inside it, selected
    return r1, r2, cyc.view_data()


@pytest.mark.parametrize("rivals", ["none_of_this_kind", "unassigned_bike", "segment_without_attempts"])
def test_a_segment_with_no_rival_is_recorded_like_any_other(cyc, clock, rivals):
    pedal, ebike = _seed(cyc)
    db = cyc._load()
    if rivals == "none_of_this_kind":           # he rides the pedal one where only the electric has passed
        db["attempts"] = [a for a in db["attempts"] if a["session_id"] == 2]
        cyc._save(db)
        cyc.apply_action("set_bike", {"bike": str(pedal["id"])})
    elif rivals == "unassigned_bike":           # no bike in use: nothing narrows the comparison
        cyc._save(db)
        cyc.apply_action("set_bike", {"unassigned": True})
    else:                                       # a segment nobody has ridden yet
        db["attempts"] = []
        cyc._save(db)
    r1, r2, v = _ride_into_the_segment(cyc)
    assert r1.get("ok") and r2.get("ok"), (r1, r2)
    cur = v["current"]
    assert v["status"] == "running" and cur["distance_km"] > 0.15, cur["distance_km"]
    assert [s["id"] for s in cur["ghost"]["inside"]] == [7] and cur["ghost"]["selected"] == 7
    if rivals != "unassigned_bike":
        assert cur["ghost"]["attempts"] == [] and cur["ghost"]["pr_polyline"] is None      # «no rivals of this kind»
    else:
        assert len(cur["ghost"]["attempts"]) == 3


@pytest.mark.parametrize("broken", ["tick", "segment_ghost"])
def test_a_ghost_that_fails_never_drops_a_sample(cyc, clock, monkeypatch, caplog, broken):
    """Whatever breaks in the ghost — following the segments on a fix, or reading the rivals — the batch is taken,
    the distance grows, the trackpoints are kept and the card still shows the ride. The failure is said with its
    traceback once per step of that ride, not once per fix."""
    from widgets.cycling import tracks
    _seed(cyc)

    def boom(*a, **k):
        raise RuntimeError("ghost down")
    monkeypatch.setattr(G, broken, boom)
    monkeypatch.setattr(G, "_said", set())
    with caplog.at_level("WARNING", logger="widgets.cycling"):
        r1, r2, v = _ride_into_the_segment(cyc)
    said = [r for r in caplog.records if "ghost step" in r.getMessage()]
    assert said and all(r.exc_info for r in said), said
    assert len({r.getMessage() for r in said}) == len(said), [r.getMessage() for r in said]
    assert r1.get("ok") and r2.get("ok"), (r1, r2)
    assert v["status"] == "running" and v["current"]["distance_km"] > 0.15, v
    assert len(tracks.load(v["current"]["id"])) >= 5
    assert v["current"]["ghost"]["attempts"] == []


def test_the_homes_segment_row_is_judged_as_its_page_judges_it(cyc):
    """V2-961 P1b (R1): the home's PR and latest time of a segment follow the same rule as its page — with the switch
    on, a pedal ride after an electric PR is compared with the PEDAL PR, never the electric one; off, every attempt."""
    pedal, ebike = _seed(cyc)
    db = cyc._load()                                       # a newer pedal pass at 390 s after the electric 300 s PR
    db["sessions"].append({"id": 4, "status": "done", "started_at": "2026-11-09T08:00:00.000Z", "bike_id": pedal["id"]})
    db["attempts"].append({"id": 4, "segment_id": 7, "session_id": 4, "time_sec": 390, "is_pr": 0,
                           "started_at": "2026-11-09T08:10:00.000Z", "ended_at": "2026-11-09T08:16:30.000Z"})
    cyc._save(db)

    def page_row():                                        # the home's row, the list's row and the segment's page
        v = cyc.view_data()
        det = cyc.apply_action("segment_detail", {"segment": "7"})
        row = cyc.apply_action("segments_page", {})["rows"][0]
        assert row == v["segments"][0], (row, v["segments"][0])
        latest = det["trend"][-1] if det["trend"] else None
        assert det["pr"]["time_sec"] == (det["ranking"][0]["time_sec"] if det["ranking"] else None)   # its PR heads its ranking
        return ({"pr_time_sec": row["pr_time_sec"], "last_time_sec": row["last_time_sec"]},
                {"pr_time_sec": det["pr"]["time_sec"], "last_time_sec": latest["time_sec"] if latest else None})

    home, page = page_row()
    assert home == page == {"pr_time_sec": 380, "last_time_sec": 390}      # pedal and the ride on no bike, no electric «+1:30»
    cyc.apply_action("set_option", {"key": "same_kind", "value": False})
    home, page = page_row()
    assert home == page == {"pr_time_sec": 300, "last_time_sec": 390}      # switched off: every attempt counts


def test_a_ride_on_no_bike_is_compared_the_same_everywhere(cyc):
    """One filter (`bikes.same_class`): with «only the same kind» on, the segment's count, its PR, its ranking, the ghost
    and a ride's place read the same rides — the pedal one and the one on no bike, never the electric one. Before, the
    unassigned ride was left out, and a segment whose rides had no bike read «PR –, 0» while its passes said 3."""
    from widgets.cycling import ride_page, segment_page
    _seed(cyc)
    db = cyc._load()
    c = BK.compared(db)[7]
    ranked = [a["time_sec"] for a in BK.ranking(db, 7, c["kind"])]
    rivals = [a["time_sec"] for a in G.segment_ghost(db, 7, c["kind"])["attempts"]]
    assert c["kind"] == "pedal" and c["attempts"] == 2 and c["pr_time_sec"] == 380
    assert ranked == rivals == [380, 400]
    assert [r["time_sec"] for r in segment_page.detail(db, db["segments"][0])["ranking"]] == ranked
    on_pedal = next(a for a in ride_page._attempts(db, db["sessions"][0], [], None) if a["segment_id"] == 7)
    assert (on_pedal["position"], on_pedal["of"], on_pedal["pr_time_sec"]) == (2, 2, 380)


def test_start_requires_the_requested_bike_even_when_there_is_a_default(cyc):
    _, ebike = _seed(cyc)
    a = cyc.apply_action
    before = cyc._load()
    for request in ({"bike": "Unknown", "kind": "electric"}, {"kind": "cargo"}):
        assert a("start", request)["error"] == "bike_not_found"
        assert cyc._load() == before
    assert a("start", {"kind": "electric"})["bike"]["id"] == ebike["id"]


def test_a_kind_shared_by_two_bikes_asks_which_one_before_start_or_assignment(cyc):
    _seed(cyc)
    a = cyc.apply_action
    a("add_bike", {"name": "Tourer", "kind": "pedal"})
    before = cyc._load()
    for act in ("start", "set_bike"):
        result = a(act, {"kind": "pedal"})
        assert result["error"] == "ambiguous"
        assert set(result["candidates"]) == {"Tourer", "Road bike"}
        assert cyc._load() == before


def test_an_unknown_bike_cannot_resume_a_paused_ride(cyc):
    _seed(cyc)
    a = cyc.apply_action
    assert a("start", {})["ok"] and a("pause", {})["ok"]
    before = cyc._load()
    assert a("start", {"bike": "Unknown"})["error"] == "bike_not_found"
    assert cyc._load() == before
