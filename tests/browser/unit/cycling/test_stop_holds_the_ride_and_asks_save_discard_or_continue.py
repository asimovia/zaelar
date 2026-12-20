"""V2-961 §12.4 — stop ends NOTHING: it holds the clock and opens ONE choice, Save · Discard · Continue.

Stop is the pause, his (moving never ends it), with `held` set: every screen and the digest read that one state.
Continue (the act `resume`) puts the clock back on. Save saves with no further question and lands on the ride's page; «save the ride»
while riding is stop + save in one. Discard keeps its one question (the host's). A ride with nothing recorded is not
kept. While held there is no saved row: `delete_ride` cannot reach it (the P7b EN road «discard → stop + delete_ride»
is closed by construction). A lap never ends, holds or saves a ride.
"""
from __future__ import annotations

import time

import pytest

from tests.browser.unit.cycling.conftest import T0, ride_samples


def _riding(cyc, monkeypatch, seconds=300, speed_mps=6.0, every_s=1):
    import time as _time
    now = [float(T0)]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
    cur = cyc._load()["current"]
    t0 = cur["warmup_until_ms"] + 1000
    if seconds:
        batch, _, _ = ride_samples(t0, seconds, speed_mps=speed_mps, every_s=every_s)
        for i in range(0, len(batch), 500):
            assert cyc.apply_action("samples", {"owner": "phone", "samples": batch[i:i + 500]})["ok"]
    now[0] = t0 + seconds * 1000
    return now, cur["id"]


def _saved(cyc):
    return [s for s in cyc._load()["sessions"] if s.get("status") == "done"]


def test_stop_holds_the_clock_saves_nothing_and_continue_puts_it_back(cyc, monkeypatch):
    now, rid = _riding(cyc, monkeypatch)
    r = cyc.apply_action("stop", {})
    assert r["ok"] and r["held"] and r["choice"] == {"save": "save", "discard": "discard", "continue": "resume"}, r
    v = cyc.view_data()
    assert v["status"] == "running" and v["held"] is True and v["paused"] is True and not _saved(cyc), v["status"]
    el = v["current"]["elapsed_s"]
    now[0] += 120_000                                        # two minutes on the choice: the clock does not run
    assert cyc.view_data()["current"]["elapsed_s"] == el
    assert cyc.apply_action("lap", {})["ok"] and cyc.view_data()["held"] is True and not _saved(cyc)   # a lap never ends it
    assert cyc.apply_action("stop", {})["already"] is True   # a second stop changes nothing
    r = cyc.apply_action("resume", {})                       # «Continue» is resume
    assert r["ok"] and r["held"] is False and r["paused"] is False, r
    v = cyc.view_data()
    assert (v["status"], v["held"], v["paused"]) == ("running", False, False) and not _saved(cyc)


def test_save_from_the_choice_saves_and_lands_on_the_rides_page(cyc, monkeypatch):
    now, rid = _riding(cyc, monkeypatch)
    assert cyc.apply_action("stop", {})["held"]
    r = cyc.apply_action("save", {})
    assert r["ok"] and r["status"] == "idle" and r["ride"] == rid and r["summary"]["status"] == "done", r
    ui = cyc.view_data()["ui"]
    assert (ui["view"], ui["ride"]) == ("ride", rid)


def test_save_the_ride_while_riding_is_stop_and_save_in_one(cyc, monkeypatch):
    now, rid = _riding(cyc, monkeypatch)
    r = cyc.apply_action("save", {})
    assert r["ok"] and r["ride"] == rid and [s["id"] for s in _saved(cyc)] == [rid], r


def test_discard_from_the_choice_and_its_cancel_keeps_the_ride_held(cyc, monkeypatch):
    """The host asks discard's one question; its cancel calls nothing, so the ride stays held with the choice open."""
    import json
    from pathlib import Path
    from widgets.cycling import data
    man = json.loads((Path(data.__file__).parent / "manifest.json").read_text())["actions"]
    assert man["discard"].get("confirm") and not man["stop"].get("confirm") and not man["save"].get("confirm") \
        and not man["resume"].get("confirm") and "continue" not in man   # one question, on discard only; continue is resume
    now, rid = _riding(cyc, monkeypatch)
    assert cyc.apply_action("stop", {})["held"]
    assert cyc.view_data()["held"] is True                   # «no» to the question: nothing called, still held
    r = cyc.apply_action("discard", {})
    assert r["ok"] and r["discarded"] == rid and not _saved(cyc) and cyc.view_data()["status"] == "idle"


def test_a_held_ride_has_no_saved_row_for_delete_ride_to_reach(cyc, monkeypatch):
    """P7b's EN road «discard → stop + delete_ride»: stop saves nothing now, and the row being recorded is refused."""
    now, rid = _riding(cyc, monkeypatch)
    assert cyc.apply_action("stop", {})["held"]
    for ref in (str(rid), "last"):
        r = cyc.apply_action("delete_ride", {"ride": ref})
        assert not r["ok"] and "being recorded" in r["error"], (ref, r)
    assert cyc.view_data()["held"] is True and cyc.view_data()["status"] == "running"


def test_a_ride_with_nothing_recorded_is_not_kept_and_says_why(cyc, monkeypatch):
    now, rid = _riding(cyc, monkeypatch, seconds=0)
    now[0] += 60_000
    r = cyc.apply_action("save", {})
    assert r["ok"] and r["saved"] is False and r["not_kept"] == rid and "NOT saved" in r["why"], r
    assert not _saved(cyc) and not any(s["id"] == rid for s in cyc._load()["sessions"])   # no 0 km row


def test_stop_on_an_auto_paused_ride_makes_the_pause_his(cyc, monkeypatch):
    """Held while standing auto-paused: moving again does not end the hold, only his answer does."""
    from widgets.cycling import recorder as R
    now, rid = _riding(cyc, monkeypatch)
    db = cyc._load()
    db["current"]["pauses"].append([now[0], None, "auto"])
    cyc._save(db)
    assert cyc.apply_action("stop", {})["held"]
    cur = cyc._load()["current"]
    assert R.is_paused(cur) and not R.is_auto_paused(cur)


def test_the_digest_names_the_live_controls_and_the_open_choice_in_his_language(cyc, monkeypatch):
    from i18n import runtime as rt
    from widgets.cycling import told
    now, rid = _riding(cyc, monkeypatch)
    d = cyc.prompt_digest()
    for key, act in (("pause", "pause"), ("lap", "lap"), ("hold_finish", "stop")):
        assert f"«{told._label(key)}» ({act})" in d, (key, d)
    assert told._label("pause") and not any(c in told._label("pause") for c in "⏸▶■")
    assert cyc.apply_action("stop", {})["held"]
    d = cyc.prompt_digest()
    assert "HELD" in d and all(f"«{told._label(k)}» ({a})" in d for k, a in (("save", "save"), ("discard", "discard"), ("continue", "resume"))), d
    assert told._label("save") == " ".join(rt.text("widgets.cycling.save", "").split())   # the button's own label


def test_save_never_loses_a_track_a_ride_with_distance_and_no_moving_second_is_saved(cyc, monkeypatch):
    """A bike pushed uphill, a walk: distance and not one step at riding speed. His «save» saves it (`moving_sec`
    None, its track on disk); only a ride with no distance is not kept."""
    from widgets.cycling import tracks
    now, rid = _riding(cyc, monkeypatch, seconds=300, speed_mps=0.7, every_s=2)   # 2.5 km/h
    cur = cyc._load()["current"]
    assert cur["distance_km"] > 0 and not cur.get("moving_s"), cur
    r = cyc.apply_action("save", {})
    assert r["ok"] and r["saved"] is True and r["ride"] == rid and "not_kept" not in r, r
    s = next(x for x in _saved(cyc) if x["id"] == rid)
    assert s["distance_km"] > 0 and s["moving_sec"] is None and len(tracks.load(rid)) > 1, s


def test_a_ride_with_heart_rate_and_no_distance_is_saved_with_its_track(cyc, monkeypatch):
    """A trainer, the phone on the bars: fixes that never leave the spot and a heart rate, 0 km. His «save» keeps it
    (0 km, `moving_sec` None, its track on disk); only a ride that holds nothing is not kept."""
    from widgets.cycling import tracks
    now, rid = _riding(cyc, monkeypatch, seconds=300, speed_mps=0.0)
    assert not cyc._load()["current"]["distance_km"]
    r = cyc.apply_action("save", {})
    assert r["ok"] and r["saved"] is True and r["ride"] == rid, r
    s = next(x for x in _saved(cyc) if x["id"] == rid)
    tps = tracks.load(rid)
    assert s["moving_sec"] is None and len(tps) > 1 and any(p.get("heart_rate") for p in tps), s


def test_start_on_a_ride_on_hold_never_answers_for_a_clock_it_leaves_off(cyc, monkeypatch):
    now, rid = _riding(cyc, monkeypatch)
    assert cyc.apply_action("pause", {})["paused"]
    r = cyc.apply_action("start", {})                        # «continue the ride» sent as start: the one ride goes on
    v = cyc.view_data()
    assert r["ok"] and r["ride"] == rid and r["paused"] is False and (v["status"], v["paused"]) == ("running", False), r
    assert not r.get("already") and cyc.apply_action("start", {})["already"] is True   # «already» only when nothing changed
    assert cyc.apply_action("stop", {})["held"]
    r = cyc.apply_action("start", {})                        # held: the choice is his, start neither picks it nor says ok
    assert not r["ok"] and r["held"] and "resume" in r["error"] and cyc.view_data()["held"] is True, r


@pytest.mark.parametrize("action", ["pause", "lap", "stop", "resume", "discard", "save"])
def test_a_delayed_control_cannot_change_the_next_ride(cyc, monkeypatch, action):
    _, old = _riding(cyc, monkeypatch, seconds=4)
    assert cyc.apply_action("discard", {"recording": old})["discarded"] == old
    _, new = _riding(cyc, monkeypatch, seconds=6)
    assert old != new
    if action in ("resume", "discard"):
        assert cyc.apply_action("stop", {"recording": new})["held"]
    before = cyc._load()
    payload = {"owner": {"ride": old, "token": "phone"}} if action == "save" else {"recording": old}
    assert not cyc.apply_action(action, payload)["ok"]
    assert cyc._load() == before
    assert cyc.apply_action(action, {"recording": new})["ok"]


@pytest.mark.parametrize("invalid", [True, 1.0])
def test_a_non_integer_cannot_identify_the_recording(cyc, monkeypatch, invalid):
    _, rid = _riding(cyc, monkeypatch, seconds=4)
    assert rid == 1
    assert not cyc.apply_action("save", {"owner": {"ride": invalid, "token": "phone"}})["ok"]
    assert cyc._load()["current"]["id"] == rid
