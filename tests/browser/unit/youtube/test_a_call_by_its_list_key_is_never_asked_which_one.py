"""A call that names its rows by a list key is never refused for an empty single key (audit gate, 2026-11-22).

`widget_action` resolves every id key once (`refs.resolve_ids`). With the queue published and the single key empty, it
asked «which one?» over a call that named its rows by the list key — a valid call refused. (Keys since V2-965:
`videoId` / `videoIds`.) Only a key that CARRIES a value is resolved; an
empty or absent one goes to the handler as given.
"""
from __future__ import annotations

from widgets import refs

_ROWS = [{"id": "v1", "label": "First video", "field": "videoId"}, {"id": "v2", "label": "Second video", "field": "videoId"}]


def test_remove_by_its_list_key_with_an_empty_single_key_reaches_the_handler(monkeypatch):
    monkeypatch.setattr(refs, "_exposes_ref_index", lambda w: True)
    monkeypatch.setattr(refs, "_ref_index", lambda w: list(_ROWS))
    got = refs.resolve_ids("youtube", "remove", {"videoIds": ["v1", "v2"], "videoId": ""})
    assert got.ok and got.payload == {"videoIds": ["v1", "v2"], "videoId": ""}
    assert refs.resolve_ids("youtube", "remove", {"videoIds": ["v1", "v2"]}).ok, "an absent key goes as given too"
    named = refs.resolve_ids("youtube", "remove", {"videoId": "Second video"})
    assert named.ok and named.payload["videoId"] == "v2", "a key that carries a name still resolves"
