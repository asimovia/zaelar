"""V2-965 P2 — every row act of the video card names its video by its stable id (`videoId`), on every surface.

Class: a row act addressed by its place on a screen. The queue renumbers when a row leaves, the band and the queue
number the same words differently, and a worker has no screen — so «the third one» reached another video. The id is
the one name every surface sends: the card's buttons, a worker's call, and his voice once `refs.resolve` turned the
place he said into the id over the card's `ref_index` (the rows on the face he sees, in paint order).

Varied: the band face and the queue face (the same «2» names two different videos); a queue with a video playing
(rows before it are not painted, so not numbered); «before the second» as an anchor; several ids in one call; an id
that names no row; a saved list's row.

Disarm: publish the queue as `field: "item"` keyed by its 1-based place (the old `ref_index`) →
`test_a_place_he_says_on_the_queue_face_resolves_to_that_rows_id` goes red.
"""
from __future__ import annotations

import pytest

from widgets import refs

from ._band import EN, card, seed, vid  # noqa: F401 — `card` is the fixture


@pytest.fixture
def face(card, monkeypatch):  # noqa: F811
    """The face the card reports, set by the test (no live screen in a unit test)."""
    box = {"face": "inicio"}
    monkeypatch.setattr(card, "_face", lambda db: box["face"])
    monkeypatch.setattr(refs, "_ref_index", lambda w: card.ref_index() if w == "youtube" else [])
    monkeypatch.setattr(refs, "_exposes_ref_index", lambda w: w == "youtube")
    return box


def _queue(card) -> list:  # noqa: F811
    return [it["videoId"] for it in card._load()["list"]]


# ── by id: the act works, an unknown id is refused ───────────────────────────────────────────────────────────────────

def test_every_row_act_works_by_its_id(card):  # noqa: F811
    seed(EN, queue=(1, 2, 3, 4))
    assert card.apply_action("move", {"videoId": vid(4), "before": vid(2)})["ok"]
    assert _queue(card) == [vid(1), vid(4), vid(2), vid(3)]
    assert card.apply_action("move", {"videoId": vid(1), "to": "last"})["ok"]
    assert _queue(card) == [vid(4), vid(2), vid(3), vid(1)]
    assert card.apply_action("remove", {"videoIds": [vid(2), vid(3)]})["ok"]
    assert _queue(card) == [vid(4), vid(1)]
    assert card.apply_action("add_results", {"videoIds": [vid(6), vid(5)]})["ok"]
    assert _queue(card) == [vid(4), vid(1), vid(6), vid(5)]
    assert card.apply_action("play_item", {"videoId": vid(6)})["ok"]
    assert card._load()["videoId"] == vid(6)
    assert card.apply_action("play_result", {"videoId": vid(3)})["ok"]
    assert card._load()["videoId"] == vid(3)


def test_an_id_that_names_no_row_is_refused_and_nothing_moves(card):  # noqa: F811
    seed(EN, queue=(1, 2, 3))
    for act, p in (("play_item", {"videoId": "NOPE0000000"}), ("remove", {"videoId": "NOPE0000000"}),
                   ("remove", {"videoIds": [vid(1), "NOPE0000000"]}), ("move", {"videoId": "NOPE0000000", "to": "1"}),
                   ("move", {"videoId": vid(1), "after": "NOPE0000000"}), ("play_result", {"videoId": "NOPE0000000"}),
                   ("remove", {"item": "2"})):
        assert card.apply_action(act, p)["ok"] is False, (act, p)
    assert _queue(card) == [vid(1), vid(2), vid(3)] and not card._load().get("videoId")


def test_a_saved_lists_row_is_named_by_its_id(card):  # noqa: F811
    seed(EN, queue=(1, 2, 3))
    L = card.apply_action("save_list", {"name": "olives"})
    assert card.apply_action("move_in_list", {"list": L["id"], "videoId": vid(3), "to": "1"})["ok"]
    assert card.apply_action("remove_from_list", {"list": L["id"], "videoId": vid(1)})["ok"]
    assert [it["videoId"] for it in card._load()["lists"][0]["items"]] == [vid(3), vid(2)]
    assert card.apply_action("remove_from_list", {"list": L["id"], "videoId": "NOPE0000000"})["ok"] is False


# ── a place he says is the screen's alias, turned into the id by `refs` ──────────────────────────────────────────────

def test_a_place_he_says_on_the_band_resolves_to_that_rows_id(face):
    seed(EN, queue=(5, 6))
    got = refs.resolve("youtube", "play_result", "3", {})
    assert got.ok and got.payload["videoId"] == vid(3)


def test_a_place_he_says_on_the_queue_face_resolves_to_that_rows_id(face, card):  # noqa: F811
    seed(EN, queue=(4, 5, 6, 1))
    db = card._load()
    db["pos"] = 1                                       # vid(5) plays: vid(4) is behind it, not painted
    card.store.save(card.WID, db)
    face["face"] = "cola"
    got = refs.resolve("youtube", "remove", "2", {})
    assert got.ok and got.payload["videoId"] == vid(6), "the second row he SEES (after the one playing)"
    assert refs.resolve_ids("youtube", "move", {"videoId": vid(1), "before": "1"}).needs == refs.UNTYPED, \
        "a place in a SECOND id key is no id (identity standard S1): the row goes by its id"
    moved = refs.resolve_ids("youtube", "move", {"videoId": vid(1), "before": vid(5)})
    assert moved.ok and moved.payload["before"] == vid(5)
    by_title = refs.resolve("youtube", "play_item", "How to Prune an Olive Tree", {})
    assert by_title.ok and by_title.payload["videoId"] == vid(5)
