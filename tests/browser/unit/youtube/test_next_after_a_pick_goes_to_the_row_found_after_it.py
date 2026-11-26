"""«Next» right after a video he picked from what was found goes to the row found after it (node 2.269). Measured by
text on a sandbox, 2026-11-26: a search, «play the second one», «next video» → «there are no more videos in the list»,
with six more results on the band. With nothing found after it, or nothing found at all, the list has ended as before."""
from __future__ import annotations

from widgets.youtube import data  # noqa: F401 — the store first: it owns the import order
from widgets.youtube import actions

ROWS = [{"videoId": f"VID0000000{i}", "title": f"w{i}", "channel": "c"} for i in range(1, 4)]


def _db(current: str, results=ROWS):
    return {"list": [], "pos": -1, "videoId": current, "search_results": list(results)}


def test_next_plays_the_row_found_after_the_one_that_sounds(monkeypatch):
    monkeypatch.setattr(actions._d, "_bump", lambda db, cmd: {"ok": True, "cmd": cmd, "videoId": db["videoId"]})
    out = actions._a_next("next", {}, _db("VID00000002"))
    assert out["ok"] and out["videoId"] == "VID00000003" and out["position"] == 3


def test_after_the_last_found_or_with_nothing_found_the_list_has_ended(monkeypatch):
    monkeypatch.setattr(actions._d, "_bump", lambda db, cmd: {"ok": True})
    assert actions._a_next("next", {}, _db("VID00000003"))["error"] == "end_of_list"
    assert actions._a_next("next", {}, _db("VID00000002", results=[]))["error"] == "end_of_list"
    assert actions._a_next("next", {}, _db("OTHER000000"))["error"] == "end_of_list"
