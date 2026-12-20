"""V2-901 — a ride is recorded from the device bridge's sample batches exactly as the source app did on each fix.

One screen owns the ride (a stranger's batch is refused); the 5-s GPS countdown and 2 s more only calibrate; a fix
worse than 30 m or implying over 80 km/h is dropped; a batch sent twice counts once; a pause is an interval of
TIME, so samples that arrive late are judged by when they were taken; a trackpoint is kept every 5 s with the heart
rate of that moment (none without a strap — never a zero); a GPS blackout over 30 s is rebuilt along the road, or
counted straight when no road is found; saving closes the ride with its summary, discarding deletes its track.
"""
from __future__ import annotations

import os

import pytest

from tests.browser.unit.cycling.conftest import loc, ride_samples
from widgets.cycling import net, tracks


@pytest.fixture
def clock(monkeypatch, cyc):
    import time as _time
    now = [1_800_000_000_000.0]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    return now


def _start(cyc, owner="phone"):
    r = cyc.apply_action("start", {})
    assert r["ok"] and r["status"] == "running"
    assert cyc.apply_action("claim", {"owner": owner})["ok"]
    return cyc._load()["current"]


def test_one_screen_owns_the_ride(cyc, clock):
    cur = _start(cyc)
    assert cyc.apply_action("claim", {"owner": "laptop"}).get("owned_by_another_screen")
    batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, 10)
    assert cyc.apply_action("samples", {"owner": "laptop", "samples": batch}).get("owned_by_another_screen")
    assert cyc.view_data()["current"]["has_location"] is False


def test_the_countdown_only_calibrates_and_a_retry_counts_once(cyc, clock):
    cur = _start(cyc)
    warm, lat, seq = ride_samples(cur["countdown_until_ms"] - 5000, 7)          # countdown + warm-up: nothing counts
    cyc.apply_action("samples", {"owner": "phone", "samples": warm})
    v = cyc.view_data()["current"]
    assert v["distance_km"] == 0 and v["route"] == [] and not os.path.exists(tracks.path(cur["id"]))
    batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, 120, lat0=lat, seq0=seq)
    cyc.apply_action("samples", {"owner": "phone", "samples": batch})
    once = cyc.view_data()["current"]
    assert 0.69 <= once["distance_km"] <= 0.72, once["distance_km"]             # 119 s at 6 m/s
    assert 20 < once["speed_kmh"] < 23 and once["max_speed_kmh"] >= once["speed_kmh"]
    n = len(tracks.load(cur["id"]))
    assert 19 <= n <= 21, n                         # one trackpoint once MORE than 5 s passed: every 6 s at 1 Hz
    cyc.apply_action("samples", {"owner": "phone", "samples": batch})          # the retry after the locked screen
    assert cyc.view_data()["current"]["distance_km"] == once["distance_km"] and len(tracks.load(cur["id"])) == n


def test_a_bad_fix_and_a_jump_are_dropped(cyc, clock):
    cur = _start(cyc)
    t = cur["warmup_until_ms"] + 1000
    batch, lat, seq = ride_samples(t, 20, hr=None)
    batch += [loc(seq + 1, t + 20_000, lat + 0.0090, 2.10, acc=5),               # 1 km in one second: a GPS jump
              loc(seq + 2, t + 21_000, lat + 0.0002, 2.10, acc=45)]              # 45 m accuracy: not trusted
    cyc.apply_action("samples", {"owner": "phone", "samples": batch})
    v = cyc.view_data()["current"]
    assert 0.10 <= v["distance_km"] <= 0.12, v["distance_km"]
    assert v["heart_rate"] is None and not v["has_heart_rate"]                  # no strap: no reading, not a zero
    assert all(p["heart_rate"] is None for p in tracks.load(cur["id"]))


def test_a_pause_is_judged_by_when_each_sample_was_taken(cyc, clock):
    cur = _start(cyc)
    t = cur["warmup_until_ms"] + 1000
    clock[0] = t + 60_000
    cyc.apply_action("pause", {})
    clock[0] = t + 120_000
    cyc.apply_action("resume", {})
    batch, _, _ = ride_samples(t, 180)                                          # arrives AFTER the pause ended
    cyc.apply_action("samples", {"owner": "phone", "samples": batch})
    v = cyc.view_data()["current"]
    assert 0.70 <= v["distance_km"] <= 0.73, v["distance_km"]                  # 2 of the 3 minutes count
    assert v["paused"] is False and 60 <= v["elapsed_s"] <= 66, v["elapsed_s"]  # riding time leaves the pause out


def test_a_blackout_is_rebuilt_along_the_road_or_counted_straight(cyc, clock, monkeypatch):
    cur = _start(cyc)
    t = cur["warmup_until_ms"] + 1000
    a, lat, seq = ride_samples(t, 20)
    b, _, _ = ride_samples(t + 80_000, 20, lat0=lat + 0.0027, seq0=seq)        # 60 s blind, ~300 m further
    road = {"distance_m": 420.0, "duration_sec": 60,
            "coordinates": [[2.10, lat], [2.1015, lat + 0.0013], [2.10, lat + 0.0027]]}
    monkeypatch.setattr(net, "route", lambda frm, to, profile="cycling", timeout=2.5: road)
    cyc.apply_action("samples", {"owner": "phone", "samples": a + b})
    v = cyc.view_data()["current"]
    assert any(e["kind"] == "gap_rebuilt" for e in v["events"])
    rebuilt = [p for p in tracks.load(cur["id"]) if p["source"] == "reconstructed"]
    assert len(rebuilt) >= 10 and v["reconstructed"] == len(rebuilt)
    assert 0.64 <= v["distance_km"] <= 0.66, v["distance_km"]   # 2×114 m ridden + 420 m of road, the gap counted ONCE
    cyc.apply_action("save", {})
    cur = _start(cyc)
    t = cur["warmup_until_ms"] + 1000
    monkeypatch.setattr(net, "route", lambda *a, **k: None)                    # no road found
    a, lat, seq = ride_samples(t, 20)
    b, _, _ = ride_samples(t + 80_000, 20, lat0=lat + 0.0027, seq0=seq)
    cyc.apply_action("samples", {"owner": "phone", "samples": a + b})
    v = cyc.view_data()["current"]
    assert any(e["kind"] == "gap_straight" for e in v["events"]) and 0.52 <= v["distance_km"] <= 0.54


def test_save_keeps_the_summary_and_discard_deletes_the_track(cyc, clock):
    cur = _start(cyc)
    batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, 300, hr=140)
    for i in range(0, len(batch), 500):                       # the screen's pieces
        assert cyc.apply_action("samples", {"owner": "phone", "samples": batch[i:i + 500]})["ok"]
    r = cyc.apply_action("save", {})
    s = r["summary"]
    assert r["status"] == "idle" and s["status"] == "done" and 1.7 <= s["distance_km"] <= 1.8
    assert s["avg_hr"] == 140 and s["max_hr"] == 140 and 300 <= s["duration_sec"] <= 303   # from the countdown's end
    assert s["avg_speed_kmh"] is not None and s["start_lat"] is not None
    v = cyc.view_data()
    assert v["status"] == "idle" and v["rides"][0]["id"] == cur["id"] and (v["ui"]["view"], v["ui"]["ride"]) == ("ride", cur["id"])   # lands on its page
    cur = _start(cyc)
    cyc.apply_action("samples", {"owner": "phone", "samples": ride_samples(cur["warmup_until_ms"] + 1000, 30)[0]})
    assert os.path.exists(tracks.path(cur["id"]))
    assert cyc.apply_action("discard", {})["discarded"] == cur["id"]
    assert not os.path.exists(tracks.path(cur["id"])) and [x["id"] for x in cyc.view_data()["rides"]] == [s["id"]]


def test_a_batch_is_taken_whole_or_not_at_all(cyc, clock):
    """V2-961 §12.5 (L0): the engine never takes part of a batch and answers ok — a batch over its size is refused
    whole, naming the size, and nothing moves; the screen sends pieces of that size (`ride.js flush`)."""
    from widgets.cycling import recorder as R
    cur = _start(cyc)
    batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, R.BATCH_MAX // 2 + 50)
    assert len(batch) > R.BATCH_MAX
    before = cyc._load()["current"]
    assert cyc.apply_action("samples", {"owner": "phone", "samples": batch}) == \
        {"ok": False, "too_many": True, "max": R.BATCH_MAX, "taken": 0}
    assert cyc._load()["current"] == before and not tracks.load(cur["id"])
    for i in range(0, len(batch), R.BATCH_MAX):
        assert cyc.apply_action("samples", {"owner": "phone", "samples": batch[i:i + R.BATCH_MAX]})["ok"]
    assert cyc._load()["current"]["distance_km"] > 0
    cyc.apply_action("save", {})
    assert cyc.apply_action("samples", {"owner": "phone", "samples": batch[:1]})["ride_over"] is True


def test_a_phone_app_started_again_is_still_heard(cyc, clock):
    """#706 R1: «already taken» belongs to the RIDE, never to the counter of the process that sent it — the phone app
    started again counts from 1, and its samples are taken because they are LATER than the last of their kind; the
    same piece sent twice still counts once."""
    cur = _start(cyc)
    first, lat, seq = ride_samples(cur["warmup_until_ms"] + 1000, 60, seq0=5000)    # the old process: seq high
    assert cyc.apply_action("samples", {"owner": "phone", "samples": first})["ok"]
    before = cyc.view_data()["current"]["distance_km"]
    again, _, _ = ride_samples(cur["warmup_until_ms"] + 61_000, 60, lat0=lat, seq0=0)  # the new process: seq from 1
    r = cyc.apply_action("samples", {"owner": "phone", "samples": again})
    assert r["ok"] and r["taken"] == len(again), r
    after = cyc.view_data()["current"]["distance_km"]
    assert after > before + 0.3, (before, after)
    assert cyc.apply_action("samples", {"owner": "phone", "samples": again})["taken"] == 0
    assert cyc.view_data()["current"]["distance_km"] == after


def test_silence_after_a_still_fix_is_standing_and_after_a_moving_one_is_lost_gps(cyc, clock):
    """#706 R3: the phone sends no position while it does not move, so silence alone says nothing. The recorder
    says which it is from its last fix: already about nothing (the auto-pause's own «moving» speed) → `still`;
    moving → not still, and a stale fix is lost GPS. The digest says the same."""
    cur = _start(cyc)
    moving, lat, seq = ride_samples(cur["warmup_until_ms"] + 1000, 30)
    cyc.apply_action("samples", {"owner": "phone", "samples": moving})
    clock[0] = cur["warmup_until_ms"] + 60_000                       # 30 s of silence after riding at 6 m/s
    v = cyc.view_data()["current"]
    assert v["still"] is False and v["fix_age_s"] > v["stale_after_s"]
    from widgets.cycling import told
    assert "speed not available" in told.prompt_digest()
    stop, _, _ = ride_samples(cur["warmup_until_ms"] + 31_000, 8, speed_mps=0.2, lat0=lat, seq0=seq)
    cyc.apply_action("samples", {"owner": "phone", "samples": stop})
    v = cyc.view_data()["current"]
    assert v["still"] is True and v["fix_age_s"] > v["stale_after_s"], v["fix_age_s"]
    assert "standing still (0 km/h)" in told.prompt_digest()


def test_the_strap_chosen_on_the_recording_phone_is_said_in_three_states(cyc, clock):
    """V2-961 L0c: the claim carries the strap chosen on the recording phone (or none), so «is my band connected?»
    has an answer: none chosen; chosen and no reading (looking for it); the number."""
    from widgets.cycling import told
    cur = _start(cyc)                                                           # claimed with no strap
    assert cyc.view_data()["current"]["strap"] is None and "no heart-rate strap chosen" in told.prompt_digest()
    assert cyc.apply_action("claim", {"owner": "phone", "strap": {"name": "Polar H10"}})["ok"]   # the same phone again
    assert cyc.view_data()["current"]["strap"] == {"name": "Polar H10"}
    assert "looking for Polar H10" in told.prompt_digest()
    batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, 5, hr=142)
    cyc.apply_action("samples", {"owner": "phone", "samples": batch})
    clock[0] = cur["warmup_until_ms"] + 6000
    assert "heart rate 142 bpm" in told.prompt_digest()


def test_voice_save_waits_for_the_recorders_last_batch_and_resume_cancels_it(cyc, clock):
    owner = "s-phone"
    cur = _start(cyc, owner)
    assert cyc.apply_action("claim", {"owner": owner, "final_batch": True})["ok"]
    clock[0] += 30000
    reply = {"token": owner, "ride": cur["id"]}
    for cancel in ("resume", "stop", None):
        result = cyc.apply_action("save", {})
        assert result["pending"] and not result["saved"]
        live = cyc.view_data()["current"]
        assert live["held"] is True and live["save_request"]
        assert cyc._load()["current"]["held"] is True
        if "request" in reply:
            assert not cyc.apply_action("save", {"owner": reply})["ok"]
        reply["request"] = live["save_request"]
        if cancel:
            assert cyc.apply_action(cancel, {})["ok"]
            assert not cyc.view_data()["current"].get("save_request")
            assert not cyc.apply_action("save", {"owner": reply})["ok"]
    assert not cyc.apply_action("save", {"owner": dict(reply, token="other")})["ok"]
    samples = ride_samples(cur["warmup_until_ms"] + 1000, 15)[0]
    assert cyc.apply_action("samples", {"owner": owner, "samples": samples})["ok"]
    assert cyc.apply_action("save", {"owner": reply})["saved"]
    assert tracks.load(cur["id"])
    following = _start(cyc, owner)
    assert not cyc.apply_action("save", {"owner": reply})["ok"]
    assert cyc.view_data()["current"]["id"] == following["id"]


def test_a_screen_without_final_batch_support_still_saves_directly(cyc, clock):
    _start(cyc, "flush-phone")
    assert cyc.apply_action("save", {})["status"] == "idle"


def test_a_save_request_is_a_control_token_compared_with_its_owner_by_equality(cyc, clock):
    """The save request is one request's token (`runtime_ids.request_token`), never an object id: its holder compares
    it by equality. A request held before the standard (uuid hex) is still the request that saves; any other is stale."""
    from nucleo import runtime_ids
    owner = "s-phone"
    cur = _start(cyc, owner)
    assert cyc.apply_action("claim", {"owner": owner, "final_batch": True})["ok"]
    clock[0] += 30000
    assert cyc.apply_action("save", {})["pending"]
    minted = cyc._load()["current"]["save_request"]
    assert len(minted) == 32 and runtime_ids.kind_of(minted) == ""
    db = cyc._load()
    db["current"]["save_request"] = old = "8c9d0e1f2a3b4c5d6e7f8091a2b3c4d5"     # held by a screen before the change
    cyc._save(db)
    reply = {"token": owner, "ride": cur["id"]}
    for stale in (minted, "8c9d0e1f2a3b4c5d6e7f8091a2b3c4d6", ""):
        assert not cyc.apply_action("save", {"owner": dict(reply, request=stale)})["ok"], stale
    samples = ride_samples(cur["warmup_until_ms"] + 1000, 15)[0]
    assert cyc.apply_action("samples", {"owner": owner, "samples": samples})["ok"]
    assert cyc.apply_action("save", {"owner": dict(reply, request=old)})["saved"]


@pytest.mark.parametrize("action", ["claim", "samples"])
def test_a_replaced_ride_cannot_claim_or_feed_its_successor(cyc, clock, action):
    old = _start(cyc)
    assert cyc.apply_action("discard", {"recording": old["id"]})["ok"]
    assert cyc.apply_action("start", {})["ok"]
    current = cyc._load()["current"]
    claim = {"owner": "phone", "recording": current["id"]}
    if action == "samples":
        assert cyc.apply_action("claim", claim)["ok"]
    payload = dict(claim)
    if action == "samples":
        payload["samples"] = ride_samples(current["warmup_until_ms"] + 1000, 10)[0]
    before = cyc._load()
    assert not cyc.apply_action(action, dict(payload, recording=old["id"]))["ok"]
    assert cyc._load() == before
    assert cyc.apply_action(action, payload)["ok"]


def test_buffered_samples_obey_the_ride_boundary(cyc, clock):
    cur = _start(cyc)
    start = cur["created_ms"]
    batch = [{"kind": "heart_rate", "t": start - 1, "bpm": 120},
             {"kind": "altitude", "t": start - 2, "relative_m": 42},
             {"kind": "heart_rate", "t": start, "bpm": 83}]
    r = cyc.apply_action("samples", {"owner": "phone", "recording": cur["id"], "samples": batch})
    assert r["taken"] == 1
    assert cyc._load()["current"]["last_of"] == {"heart_rate": start}
