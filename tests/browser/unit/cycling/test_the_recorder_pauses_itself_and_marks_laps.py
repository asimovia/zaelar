"""V2-961 P3b — the recorder pauses itself, marks laps, says how old its last fix is and ends an unfinished ride
at its data (recorder.py).

Auto-pause is an interval of TIME like his own pauses: standing still for 10 s opens it at the 10th second, moving
closes it, and one late batch gives the same ride as many small ones; a pause he made never closes by moving; the
option off records as before. A lap is a mark in time, its figures worked out at the save from the trackpoints, so
a batch that arrives after the mark lands in the right lap. The live row carries the age of the last fix (the card
and the voice say no speed past 15 s). A ride that received nothing for 10 min, saved from a screen that does not record
it, is saved up to its last sample; its owner's save or the voice's keeps the clock (a locked phone is silent, not
dead). Nothing of this is written into a SAVED ride per batch: `saved_rev` does not move while it records.
"""
from __future__ import annotations

import pytest

from tests.browser.unit.cycling.conftest import ride_samples


@pytest.fixture
def clock(monkeypatch, cyc):
    import time as _time
    now = [1_800_000_000_000.0]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    return now


def _start(cyc, auto=True):
    db = cyc._load()
    db.setdefault("bike_pref", {"current": None, "same_kind": True})["auto_pause"] = auto
    cyc._save(db)
    assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
    return cyc._load()["current"]


def _ride_stop_ride(t, seq0=0):
    """60 s riding, 30 s standing still (fixes keep coming), 60 s riding."""
    a, lat, seq = ride_samples(t, 60, seq0=seq0)
    b, lat, seq = ride_samples(t + 60_000, 30, speed_mps=0.0, lat0=lat, seq0=seq)
    c, lat, seq = ride_samples(t + 90_000, 60, lat0=lat, seq0=seq)
    return a + b + c


def _feed(cyc, batch, size=None):
    """As the screen sends: in pieces the engine takes whole (its `BATCH_MAX`), or smaller ones."""
    from widgets.cycling import recorder as R
    n = size or R.BATCH_MAX
    for i in range(0, len(batch), n):
        assert cyc.apply_action("samples", {"owner": "phone", "samples": batch[i:i + n]})["ok"]


def test_standing_still_pauses_the_ride_and_moving_resumes_it(cyc, clock):
    cur = _start(cyc)
    t = cur["warmup_until_ms"] + 1000
    _feed(cyc, _ride_stop_ride(t))
    db = cyc._load()
    ps = db["current"]["pauses"]
    assert len(ps) == 1 and ps[0][2] == "auto" and ps[0][0] == t + 70_000, ps      # still from 60 s, paused from 70 s
    assert t + 90_000 <= ps[0][1] <= t + 93_000, ps                                  # closed when he moves again
    kinds = [e["kind"] for e in cyc.view_data()["current"]["events"]]
    assert "auto_pause" in kinds and "auto_resume" in kinds, kinds
    clock[0] = t + 150_000
    v = cyc.view_data()["current"]
    assert v["paused"] is False and 130 <= v["elapsed_s"] <= 134, v["elapsed_s"]     # 153 s from the start, ~20 paused


def test_one_late_batch_gives_the_same_pauses_as_many(cyc, clock):
    cur = _start(cyc)
    t = cur["warmup_until_ms"] + 1000
    batch = _ride_stop_ride(t)
    _feed(cyc, batch, size=10)
    many = cyc._load()["current"]
    cyc.apply_action("discard", {})
    cur = _start(cyc)
    _feed(cyc, _ride_stop_ride(cur["warmup_until_ms"] + 1000))
    one = cyc._load()["current"]
    shift = one["warmup_until_ms"] - many["warmup_until_ms"]
    assert [[p[0] + shift, p[1] + shift, *p[2:]] for p in many["pauses"]] == one["pauses"]
    assert round(many["distance_km"], 4) == round(one["distance_km"], 4)


def test_auto_pause_is_off_unless_he_turned_it_on(cyc, clock):
    assert cyc.apply_action("start", {})["ok"] and cyc._load()["current"]["auto_pause"] is False


def test_the_option_off_and_his_own_pause_never_end_by_moving(cyc, clock):
    cur = _start(cyc, auto=False)
    _feed(cyc, _ride_stop_ride(cur["warmup_until_ms"] + 1000))
    assert cyc._load()["current"]["pauses"] == []                                    # off: standing still is riding
    cyc.apply_action("discard", {})
    cur = _start(cyc)
    t = cur["warmup_until_ms"] + 1000
    a, lat, seq = ride_samples(t, 60)
    b, lat, seq = ride_samples(t + 60_000, 20, speed_mps=0.0, lat0=lat, seq0=seq)
    _feed(cyc, a + b)
    assert cyc.view_data()["current"]["auto_paused"] is True
    clock[0] = t + 80_000
    assert cyc.apply_action("pause", {})["already"]                                  # «pause» while auto-paused...
    c, _, _ = ride_samples(t + 80_000, 30, lat0=lat, seq0=seq)
    _feed(cyc, c)
    v = cyc.view_data()["current"]
    assert v["paused"] is True and v["auto_paused"] is False                         # ...is his: moving does not end it


def test_laps_are_marks_in_time_worked_out_at_the_save(cyc, clock):
    cur = _start(cyc, auto=False)
    t = cur["warmup_until_ms"] + 1000
    clock[0] = t + 100_000
    assert cyc.apply_action("lap", {})["lap"] == 1                                   # the mark comes BEFORE its samples
    v = cyc.view_data()
    assert v["lap"] == 1 and v["current"]["lap"]["n"] == 2
    _feed(cyc, ride_samples(t, 300)[0])
    clock[0] = t + 300_000
    r = cyc.apply_action("save", {})
    s = next(x for x in cyc._load()["sessions"] if x["id"] == r["ride"])
    laps = s["laps"]
    assert [x["n"] for x in laps] == [1, 2] and laps[0]["duration_sec"] == 103, laps   # from the countdown end
    assert sum(x["duration_sec"] for x in laps) == s["duration_sec"]
    assert 0.55 <= laps[0]["distance_km"] <= 0.62 and 1.15 <= laps[1]["distance_km"] <= 1.22, laps   # 6 m/s


def test_the_live_row_says_how_old_its_fix_is_and_nothing_saved_moves_per_batch(cyc, clock):
    cur = _start(cyc)
    t = cur["warmup_until_ms"] + 1000
    rev = cyc.view_data()["saved_rev"]
    a, lat, seq = ride_samples(t, 60)
    _feed(cyc, a)
    clock[0] = t + 62_000
    assert cyc.view_data()["current"]["fix_age_s"] <= 3
    assert cyc.apply_action("lap", {})["ok"] and cyc.view_data()["saved_rev"] == rev          # a lap batch
    b, _, _ = ride_samples(t + 62_000, 15, speed_mps=0.0, lat0=lat, seq0=seq)
    _feed(cyc, b)
    assert cyc._load()["current"]["pauses"] and cyc.view_data()["saved_rev"] == rev          # a stand-still batch
    clock[0] = t + 100_000
    v = cyc.view_data()
    assert v["current"]["fix_age_s"] >= 20 and v["saved_rev"] == rev
    assert v["current"]["stale_after_s"] == 15 and v["current"]["batch_max"] == 500   # the recorder's numbers
    assert "standing still (0 km/h)" in cyc.prompt_digest()      # silence after a still fix is standing (#706 R3)


def test_an_unfinished_ride_is_saved_up_to_its_last_sample(cyc, clock):
    cur = _start(cyc)
    t = cur["warmup_until_ms"] + 1000
    _feed(cyc, ride_samples(t, 120)[0])
    clock[0] = t + 3 * 3600_000                                                      # the phone died: hours later
    assert cyc.view_data()["current"]["idle_s"] > 600
    r = cyc.apply_action("save", {"owner": "desktop"})                              # «save what there is», elsewhere
    assert 120 <= r["summary"]["duration_sec"] <= 124, r["summary"]


@pytest.mark.parametrize("who", ["phone", ""])
def test_a_silent_ride_saved_by_its_owner_or_by_voice_keeps_the_clock(cyc, clock, who):
    cur = _start(cyc)                                                                # a locked phone holds its samples
    t = cur["warmup_until_ms"] + 1000
    _feed(cyc, ride_samples(t, 120)[0])
    clock[0] = t + 120_000 + 11 * 60_000                                             # 11 min with nothing received
    assert cyc.view_data()["current"]["idle_s"] > 600
    r = cyc.apply_action("save", {"owner": who} if who else {})
    s = next(x for x in cyc._load()["sessions"] if x["id"] == r["ride"])
    tl = s.get("timeline_orig") or s["timeline"]
    assert (tl["ended_ms"] - tl["started_ms"]) / 1000 >= 775, tl                     # the save keeps the clock...
    assert r["still_cut"]["undo"] == "restore_ride" and s["duration_sec"] < 200      # ...and its silent still tail
    assert cyc.apply_action("restore_ride", {"ride": str(r["ride"])})["duration_sec"] >= 775   # is cut, with its way back
