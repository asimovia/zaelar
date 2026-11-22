"""A call that names its rows by a list key is never refused for an empty single key (audit gate, 2026-11-22).

`widget_action` resolves every id key once (`refs.resolve_ids`). With the queue published and `item` empty, it asked
«which one?» over `remove {items: "1,2"}` — a valid call refused. Only a key that CARRIES a value is resolved; an
empty or absent one goes to the handler as given.
"""
from __future__ import annotations

from widgets import refs

_ROWS = [{"id": "v1", "label": "First video", "field": "item"}, {"id": "v2", "label": "Second video", "field": "item"}]


def test_remove_by_items_with_an_empty_item_reaches_the_handler(monkeypatch):
    monkeypatch.setattr(refs, "_exposes_ref_index", lambda w: True)
    monkeypatch.setattr(refs, "_ref_index", lambda w: list(_ROWS))
    got = refs.resolve_ids("youtube", "remove", {"items": "1,2", "item": ""})
    assert got.ok and got.payload == {"items": "1,2", "item": ""}
    assert refs.resolve_ids("youtube", "remove", {"items": "1,2"}).ok, "an absent key goes as given too"
    named = refs.resolve_ids("youtube", "remove", {"item": "Second video"})
    assert named.ok and named.payload["item"] == "v2", "a key that carries a name still resolves"
