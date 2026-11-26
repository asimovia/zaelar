"""A video the player refuses is replaced by one of ITS OWN search, never by a row of an older one (node 2.269).

Measured by voice: «put on a video of X» loaded one whose owner blocks embedding; the swap took the first row of the
search band — the rows of a search made minutes before, for something else — and what he had been watching earlier
started again. The band counts only when the refused video was picked from it; else the same request is searched again.
"""
from __future__ import annotations

from widgets.youtube import data  # noqa: F401 — the store first: it owns the import order
from widgets.youtube import availability


def _db(**over):
    return {"videoId": "DEAD0000001", "pos": -1, "list": [], "last_query": "second request",
            "search_results": [{"videoId": "OLD00000001", "title": "old 1"}, {"videoId": "OLD00000002", "title": "old 2"}],
            **over}


def test_an_older_search_band_is_not_where_the_replacement_comes_from(monkeypatch):
    asked = []
    monkeypatch.setattr(availability, "_search_id", lambda q, *_a: (asked.append(q), {
        "videoId": "NEW00000001", "title": "new", "channel": "c", "published": ""})[1])
    got = availability.next_unblocked(_db(), "DEAD0000001")
    assert got["videoId"] == "NEW00000001" and asked == ["second request"]


def test_a_video_picked_from_the_band_is_replaced_by_the_next_row_of_it(monkeypatch):
    monkeypatch.setattr(availability, "_search_id", lambda *_a: {"videoId": ""})
    band = [{"videoId": "DEAD0000001", "title": "picked"}, {"videoId": "OLD00000002", "title": "next row"}]
    assert availability.next_unblocked(_db(search_results=band), "DEAD0000001")["videoId"] == "OLD00000002"
