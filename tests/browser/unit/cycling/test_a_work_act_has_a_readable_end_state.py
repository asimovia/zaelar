"""V2-961 — a work act's end state is readable even when the run changes nothing.

`recalc_segment` over rides that did not change leaves every time and the PR as they were; `reconstruct_gaps` on a
ride with no gap adds nothing. The work is still finished, and «done» must be readable: each FINISHED run writes
`work` (which act, and a count that moves on every finished run), and both acts declare it as their `done_when` — the
act is `work.act` and `work.n` changed since the order was born. A rebuild that rebuilt nothing (the road service
answering nothing) is not finished: `work` unmoved, not met, and the answer a refusal naming the cause. Read here the way the verifier reads it: the manifest's
own clauses, by dotted path over `view_data`.
"""
from __future__ import annotations

import json
import os

from tests.browser.unit.cycling.conftest import straight_track
from tests.browser.unit.cycling.test_segments_keep_their_prs import _saved

_MAN = json.load(open(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "widgets", "cycling", "manifest.json"),
                      encoding="utf-8"))["actions"]


def _field(view, path):
    for part in path.split("."):
        view = view[part]
    return view


def _met(cyc, act, before):
    """The act's declared `done_when`, judged over the view now; `before` is the view when the order was born."""
    now = cyc.view_data()
    for c in _MAN[act]["done_when"]["all"]:
        if "is" in c and str(_field(now, c["field"])) != c["is"]:
            return False
        if c.get("expect") == "changed" and _field(now, c["field"]) == _field(before, c["field"]):
            return False
    return True


def test_recalc_and_reconstruct_are_confirmed_when_they_change_nothing(cyc):
    rid = _saved(cyc, straight_track(80, 6.0, hr=130), "Monday")
    assert cyc.apply_action("create_segment", {"ride": "Monday", "name": "The climb", "from_km": 0.3, "to_km": 1.5})["ok"]
    for _ in range(2):                                   # the second run changes nothing, and is still read as done
        before = cyc.view_data()
        r = cyc.apply_action("recalc_segment", {"segment": "The climb"})
        assert r["ok"] and _met(cyc, "recalc_segment", before), (r, cyc.view_data()["work"])
    before = cyc.view_data()
    r = cyc.apply_action("reconstruct_gaps", {"ride": str(rid)})
    assert r["ok"] and r["gaps_found"] == 0 and _met(cyc, "reconstruct_gaps", before), (r, cyc.view_data()["work"])
    assert not _met(cyc, "recalc_segment", before)       # the last work act was the other one
    assert "done_when_unreadable" not in _MAN["recalc_segment"] and "done_when_unreadable" not in _MAN["reconstruct_gaps"]


def test_a_rebuild_that_rebuilt_nothing_is_not_done(cyc):
    """Gaps found and the road service answering nothing (offline here): not finished — `work.n` unmoved, the
    declaration not met, and the answer a refusal that names the cause with its figures."""
    from widgets.cycling.engine import iso, ts_ms
    track = straight_track(80, 6.0, hr=130)
    for p in track[40:]:                                 # a 2-min hole in the recording
        p["ts"] = iso(ts_ms(p["ts"]) + 120_000)
    rid = _saved(cyc, track, "Holey")
    before = cyc.view_data()
    r = cyc.apply_action("reconstruct_gaps", {"ride": str(rid)})
    assert not r["ok"] and r["error"] == "route_failed" and r["gaps_found"] == 1 and r["failures"] == 1, r
    assert "road-routing" in r["why"]
    assert cyc.view_data()["work"]["n"] == before["work"]["n"] and not _met(cyc, "reconstruct_gaps", before)


def test_only_the_requested_ride_ending_is_confirmed(cyc, monkeypatch):
    from nucleo.circuit import spec, verify
    from tests.browser.unit.cycling.test_every_address_has_one_name_and_voice_reaches_it import _ride
    for act in ("save", "discard"):
        _ride(cyc, monkeypatch)
        goals = {k: spec.render("cycling", k, {}) for k in ("save", "discard")}
        assert cyc.apply_action("stop", {})["held"]
        assert not any(verify.check(goal) for goal in goals.values())
        assert cyc.apply_action(act, {})["ok"]
        for key, goal in goals.items():
            assert verify.check(goal) is (key == act), (key, goal, cyc.view_data()["ui"])


def test_an_empty_recording_does_not_confirm_a_save(cyc):
    from nucleo.circuit import spec, verify
    assert cyc.apply_action("start", {})["ok"]
    goal = spec.render("cycling", "save", {})
    assert cyc.apply_action("save", {})["saved"] is False
    assert verify.check(goal) is not True


def test_a_save_waiting_for_the_recorder_is_still_pending(cyc, monkeypatch):
    from nucleo.circuit import spec, verify
    from tests.browser.unit.cycling.test_every_address_has_one_name_and_voice_reaches_it import _ride
    _ride(cyc, monkeypatch)
    assert cyc.apply_action("claim", {"owner": "phone", "final_batch": True})["ok"]
    goal = spec.render("cycling", "save", {})
    assert cyc.apply_action("save", {})["pending"]
    assert verify.check(goal) is False
    assert "Save pending" in cyc.prompt_digest()
    live = cyc.view_data()["current"]
    reply = {"token": "phone", "ride": live["id"], "request": live["save_request"]}
    assert cyc.apply_action("save", {"owner": reply})["saved"]
    assert verify.check(goal) is True
