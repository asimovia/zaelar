"""V2-961 — a work act's end state is readable even when the run changes nothing.

`recalc_segment` over rides that did not change leaves every time and the PR as they were; `reconstruct_gaps` on a
ride with no gap adds nothing. The act still ran, and «done» must be readable: each run writes `work` (which act,
on which row, and a count that moves on every run), and both acts declare it as their `done_when` — the act is
`work.act` and `work.n` changed since the order was born. Read here the way the verifier reads it: the manifest's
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
