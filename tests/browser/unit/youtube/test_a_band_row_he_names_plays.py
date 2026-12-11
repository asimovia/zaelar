"""Node 2.593 — a row of the search band he names by title or channel PLAYS (`find-videos-on-a-topic-no-ai-slop`, EN).

«play the Palm Centre one first», twice: the model called `play_item` with the row's title over an empty queue, and
the card read only a number — he heard «Solo hay 6 resultados.» Nothing ever played. Since V2-965 a row act names its
video by its `videoId`: the title he says is turned into that id by `refs.resolve` over the card's `ref_index` (the
band is the numbered face), and `play_item` plays a band row by its id even with other videos queued. Words that only
LOOK like rows come back to the caller as rows to choose from — never a guess.

Disarm: `play_item` without the band lookup → `test_a_named_band_row_plays_even_with_other_videos_queued` goes red.
"""
from __future__ import annotations

import pytest

from widgets import refs

from ._band import EN, card, seed, vid  # noqa: F401 — `card` is the fixture


@pytest.fixture
def index(card, monkeypatch):  # noqa: F811
    monkeypatch.setattr(card, "_face", lambda db: "inicio")
    monkeypatch.setattr(refs, "_ref_index", lambda w: card.ref_index() if w == "youtube" else [])
    monkeypatch.setattr(refs, "_exposes_ref_index", lambda w: w == "youtube")


def test_the_title_the_model_wrote_is_that_rows_id_and_it_plays(card, index):  # noqa: F811
    seed(EN)
    got = refs.resolve("youtube", "play_item", "How to Prune an Olive Tree", {})
    assert got.ok and got.payload["videoId"] == vid(5), got
    assert card.apply_action("play_item", got.payload).get("ok") is not False
    assert card.view_data()["videoId"] == vid(5)


def test_a_named_band_row_plays_even_with_other_videos_queued(card):  # noqa: F811
    seed(EN, queue=(1, 2))
    assert card.apply_action("play_item", {"videoId": vid(4)}).get("ok") is not False
    assert card.view_data()["videoId"] == vid(4), "not in the queue, but on the band he is looking at"


def test_words_on_several_rows_are_rows_to_choose_never_a_play(card, index):  # noqa: F811
    seed(EN)
    got = refs.resolve("youtube", "play_result", "olive tree", {})
    assert not got.ok and got.rows, "an ambiguity goes back as rows"
    assert card.apply_action("play_result", {"videoId": "olive tree"})["error"] == "item_not_found"
    assert not card.view_data().get("videoId"), "an ambiguity never plays a guess"
