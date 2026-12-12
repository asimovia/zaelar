"""«Quita los tres últimos» — several places on the screen reach the action's plural id key as ids
(refactor2710-01, bank case v2-756; V2-965 P2; identity standard S1, T-conv-design-review §22).

An action that acts on several rows at once declares the plural of its id key (`youtube` `remove {videoId, videoIds}`).
The places he says are `pos` — the numbers the card prints beside its rows (`no`) — never the id key: several places
that each name one printed row go to the plural key AS THE ROWS' IDS; «4,5,6» in the id key is `untyped`, with the
rows by id; a place that names no row still asks; an action without the plural key takes no list of places.

Disarm: drop the `pos` branch of `refs.resolve_ids` → the first test fails.
"""
from widgets import refs

ROWS = [{"id": f"v{i}", "no": i, "label": f"Starship Flight {i}", "field": "videoId"} for i in range(1, 7)]
SPEC = {"actions": {"remove": {"payload": {"videoId": "id", "videoIds": "ids"}, "ref": "videoId", "positional": True},
                    "play_item": {"payload": {"videoId": "id"}, "ref": "videoId", "positional": True}}}


def _resolve(monkeypatch, action, payload, pos=None):
    monkeypatch.setattr(refs, "_ref_index", lambda wid: ROWS)
    monkeypatch.setattr(refs, "_exposes_ref_index", lambda wid: True, raising=False)
    monkeypatch.setattr(refs.runtime, "get", lambda wid: SPEC)
    return refs.resolve_ids("youtube", action, payload, pos)


def test_three_places_go_to_the_plural_key_as_ids(monkeypatch):
    r = _resolve(monkeypatch, "remove", {}, [4, 5, 6])
    assert r.ok and r.payload.get("videoIds") == ["v4", "v5", "v6"] and "videoId" not in r.payload, \
        (r.ok, r.needs, r.payload)


def test_places_in_the_id_key_are_untyped(monkeypatch):
    r = _resolve(monkeypatch, "remove", {"videoId": "4,5,6"})
    assert not r.ok and r.needs == refs.UNTYPED, (r.needs, r.payload)


def test_a_place_that_is_no_row_still_asks(monkeypatch):
    assert not _resolve(monkeypatch, "remove", {}, [4, 5, 9]).ok


def test_an_action_without_a_plural_key_takes_no_list_of_places(monkeypatch):
    assert _resolve(monkeypatch, "play_item", {}, [4, 5]).needs == refs.UNTYPED
