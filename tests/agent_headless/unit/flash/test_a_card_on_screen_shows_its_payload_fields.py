"""A card on screen shows the turn its declared payload FIELDS (node 12.838, V2-838 R3).

search-buy-used-car ES (2026-11-02): «evita Flexicar» reached the sheet as a `criteria.changes` sentence in the
model's words. The `criteria` op was composed by the voice turn itself (an inline action), and the voice prompt
carries action NAMES only: the declared `excluded` field — the one thing that rules rows out by name — existed in
the manifest and nowhere the composing model looked. A field the model never sees is a field it never fills.

The mechanism is the declared field, not a sentence about behaviour: for a card ON SCREEN the catalog adds one line
with the payload keys of each offered direct action — any card. A card
that is not on screen costs nothing, an internal op is not named, and the keys never join an action's name.
"""
from __future__ import annotations

from widgets import brief


def test_every_direct_action_lists_its_keys_and_an_internal_one_none():
    """Every offered direct action names its declared keys (the field contract is the payload itself, since V2-950:
    the `how` gate had no caller left); an internal op is never named, and the keys never join an action's name."""
    acts = {"seen": {"payload": {"x": 1}, "internal": True}, "play": {"direct": True, "payload": {"q": "…", "at": 0}},
            "add": {"direct": True, "payload": {"title": "…", "when": "…"}}}
    assert brief._payload_keys(acts) == "play: q·at ; add: title·when"
