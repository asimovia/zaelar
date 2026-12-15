"""A row's id is opaque: a store holding counter ids (older rows) and minted ids (`seg_…`, rows made since the identity
standard) saves, shows, names, pages and files every row the same way (V2-961). Class: an id read as a number where
the standard makes it an opaque string — one minted segment took down every save, the whole view and the name index."""
from __future__ import annotations

import pytest

from tests.browser.unit.cycling.conftest import T0, ride_samples, straight_track
from widgets.cycling import engine as E
from widgets.cycling import segments as SG
from widgets.cycling import tracks


def _saved(cyc, track, name):
    db = cyc._load()
    rid = SG._next_id(db, "session")
    db["sessions"].append({"id": rid, "status": "done", "started_at": track[0]["ts"], "name": name, "distance_km": 2.0,
                           "duration_sec": 400, "start_lat": track[0]["lat"], "start_lng": track[0]["lng"]})
    cyc._save(db)
    tracks.append(rid, track)
    return rid


@pytest.fixture
def mixed(cyc):
    """Two saved rides; an older segment with a counter id (as stores from before the standard hold), a newer minted one."""
    _saved(cyc, straight_track(80, 6.0, t0=T0 - 2 * 86_400_000, hr=130), "Monday")
    _saved(cyc, straight_track(80, 6.0, t0=T0 - 86_400_000, hr=130), "Tuesday")
    assert cyc.apply_action("create_segment", {"ride": "Monday", "name": "Old one", "from_km": 0.2, "to_km": 1.0})["ok"]
    db = cyc._load()
    old = db["segments"][0]
    for a in db.get("attempts") or []:
        if a["segment_id"] == old["id"]:
            a["segment_id"] = 7
    old["id"] = 7                                       # a counter id, the legacy form
    cyc._save(db)
    r = cyc.apply_action("create_segment", {"ride": "Monday", "name": "New one", "from_km": 0.4, "to_km": 1.4})
    assert r["ok"] and str(r["segment"]).startswith("seg_"), r
    return r["segment"]


def _ride_and_save(cyc):
    samples, _, _ = ride_samples(T0, 300, speed_mps=6.0, lat0=41.40)
    cyc.apply_action("start", {}); cyc.apply_action("claim", {"owner": "p"})
    for i in range(0, len(samples), 400):
        assert cyc.apply_action("samples", {"owner": "p", "samples": samples[i:i + 400]})["ok"]
    assert cyc.apply_action("stop", {}).get("held")
    return cyc.apply_action("save", {})


def test_a_ride_saves_over_a_store_with_minted_ids(cyc, mixed):
    r = _ride_and_save(cyc)
    assert r.get("ok"), r
    db = cyc._load()
    assert {a["segment_id"] for a in db.get("attempts") or []} >= {7, mixed}, r


def test_the_view_the_names_and_the_pages_carry_every_row(cyc, mixed):
    v = cyc.view_data()
    assert v["rides_total"] == 2 and {s["id"] for s in v["segments"]} == {7, mixed} and "saved_rev" in v
    labels = {(x["field"], x["label"]) for x in cyc.ref_index()}
    assert {("segment", "Old one"), ("segment", "New one")} <= labels
    newest = cyc.apply_action("segments_page", {"sort": "newest"})["rows"]
    assert [x["id"] for x in newest] == [mixed, 7]       # the minted one is the newer
    assert cyc.apply_action("segment_detail", {"segment": mixed})["ok"]


def test_a_minted_ride_id_names_its_files_and_a_path_is_refused():
    assert tracks.path("rde_ab12cd34").endswith("rde_ab12cd34.jsonl") and tracks.path(3).endswith("3.jsonl")
    with pytest.raises(ValueError):
        tracks.path("../state")


def test_age_orders_counters_before_minted_rows_and_minted_ones_by_when():
    rows = [{"id": 2}, {"id": "seg_b", "created_at": "2026-12-12T10:00:00Z"}, {"id": 10},
            {"id": "seg_a", "created_at": "2026-12-13T10:00:00Z"}]
    assert [r["id"] for r in sorted(rows, key=E.newest_first)] == ["seg_a", "seg_b", 10, 2]


def test_disarm_an_id_read_as_a_number_is_seen(cyc, mixed, monkeypatch):
    """Disarmed: the old rule (the id as a number) put back — the save and the view must fall."""
    monkeypatch.setattr(SG, "newest_first", lambda s: -int(s.get("id") or 0))
    with pytest.raises(Exception):
        r = _ride_and_save(cyc)
        assert r.get("ok"), r
