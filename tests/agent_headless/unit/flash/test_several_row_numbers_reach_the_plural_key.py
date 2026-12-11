"""«Quita los tres últimos» — several places on the screen reach the action's plural id key as ids
(refactor2710-01, bank case v2-756; V2-965 P2).

An action that acts on several rows at once declares the plural of its id key (`youtube` `remove {videoId, videoIds}`).
The model put «4,5,6» in the single key; the resolver read it as ONE reference and asked «which one exactly?» over a
list of six. Several places that each name one row of the screen now go to the plural key AS THE ROWS' IDS — a place
is only the screen's alias (CRIT-K74); a place that names no row, or an action without the plural key, keeps the
single-row resolution.

Disarm: return [] at the top of `refs._several_rows` → the first test asks again.
"""
from widgets import refs

ROWS = [{"id": f"v{i}", "no": i, "label": f"Starship Flight {i}", "field": "videoId"} for i in range(1, 7)]
SPEC = {"actions": {"remove": {"payload": {"videoId": "id", "videoIds": "ids"}, "ref": "videoId"},
                    "play_item": {"payload": {"videoId": "id"}, "ref": "videoId"}}}


def _resolve(monkeypatch, action, ref):
    monkeypatch.setattr(refs, "_ref_index", lambda wid: ROWS)
    monkeypatch.setattr(refs, "_exposes_ref_index", lambda wid: True, raising=False)
    monkeypatch.setattr(refs.runtime, "get", lambda wid: SPEC)
    return refs.resolve("youtube", action, ref, {"videoId": ref})


def test_three_places_go_to_the_plural_key_as_ids(monkeypatch):
    r = _resolve(monkeypatch, "remove", "4,5,6")
    assert r.ok and r.payload.get("videoIds") == ["v4", "v5", "v6"] and "videoId" not in r.payload, \
        (r.ok, r.needs, r.payload)


def test_a_place_that_is_no_row_still_asks(monkeypatch):
    r = _resolve(monkeypatch, "remove", "4,5,9")
    assert not r.ok


def test_an_action_without_a_plural_key_resolves_one_row(monkeypatch):
    r = _resolve(monkeypatch, "play_item", "4,5")
    assert not r.payload.get("videoIds") if r.ok else True
