"""V2-965 P2 — every row act of the music card names its row by the collection's stable id (CRIT-K74).

Class: a row act addressed by its place on a screen. A list's song was `item: "3"`, a queued song `item: "2"`, a search
result `item: 2` — a worker has no screen, and a place read later names whatever sits there now. Now a list's song is
its `trackId` (given once by the store, kept), a queued song its `query` (the queue holds nothing else), a result its
`uri`. «The third one» is only an alias the card publishes in `ref_index()`, numbered as it paints, and
`refs.resolve` turns it into the id.

Varied: a song by id in a list that is not on screen; the same title in two lists; a place said while that list is on
screen and while it is not; an id the store does not hold; a store written before its songs had ids.

Disarm: drop the `no` of the list on screen in `digest.ref_index` → `test_a_place_he_says_is_the_id_of_the_row_on_screen`
goes red.
"""
from __future__ import annotations

import pytest

from widgets import refs
from widgets import store
from widgets.musica import data as md


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    from connectors.spotify import auth
    monkeypatch.setattr(store, "_path", lambda wid: str(tmp_path / f"{wid}.json"))
    monkeypatch.setattr(store, "_legacy_path", lambda wid: str(tmp_path / f"{wid}_legacy.json"))
    monkeypatch.setattr(auth, "status", lambda: {"logged_in": False, "can_connect": True})


def _songs(*titles):
    return [{"title": t, "artist": "X", "query": f"{t} X", "uri": "", "art": ""} for t in titles]


def _seed(view_id=""):
    store.save("musica", {"playlists": [{"id": "rock", "name": "Rock", "art": "", "tracks": _songs("A", "B", "C")},
                                        {"id": "jazz", "name": "Jazz", "art": "", "tracks": _songs("C", "D")}],
                          "view": {"kind": "playlist", "id": view_id} if view_id else {"kind": "home", "id": ""}})


def _ids(pl):
    return [t["trackId"] for p in md._load_db()["playlists"] if p["id"] == pl for t in p["tracks"]]


def test_a_store_without_ids_gets_them_once_and_keeps_them():
    _seed()
    first = _ids("rock") + _ids("jazz")
    assert all(first) and len(set(first)) == 5
    assert _ids("rock") + _ids("jazz") == first, "an id given at each read is no id"


def test_a_song_is_removed_by_its_id_in_a_list_not_on_screen():
    _seed(view_id="rock")
    c_jazz = _ids("jazz")[0]
    assert md.apply_action("remove_from_playlist", {"playlist": "jazz", "trackId": c_jazz})["ok"]
    db = md._load_db()["playlists"]
    assert [t["title"] for t in db[1]["tracks"]] == ["D"] and [t["title"] for t in db[0]["tracks"]] == ["A", "B", "C"]


def test_an_id_the_store_does_not_hold_is_refused_and_nothing_moves():
    _seed()
    for act in ("remove_from_playlist", "move_track"):
        out = md.apply_action(act, {"playlist": "rock", "trackId": "nope", "to": "1"})
        assert out["ok"] is False and out["error"] == "track_not_found", act
    assert md.apply_action("remove_from_playlist", {"playlist": "rock", "item": "2"})["ok"] is False, "a place is no row"
    assert [t["title"] for t in md._load_db()["playlists"][0]["tracks"]] == ["A", "B", "C"]


def test_a_place_he_says_is_the_id_of_the_row_on_screen():
    _seed(view_id="jazz")
    got = refs.resolve("musica", "remove_from_playlist", "2", {"playlist": "jazz"})
    assert got.ok and got.payload["trackId"] == _ids("jazz")[1], got
    # a title two lists hold is asked, never guessed
    assert refs.resolve("musica", "remove_from_playlist", "C", {}).ok is False


def test_a_place_with_no_list_on_screen_names_no_song():
    _seed()
    assert refs.resolve("musica", "move_track", "2", {"to": "1"}).ok is False


def test_a_result_is_named_by_its_uri():
    store.save("musica", {"browse": {"search": {"query": "q", "candidates": [
        {"kind": "track", "name": "One", "owner": "O", "uri": "x:track:1"},
        {"kind": "album", "name": "Two", "owner": "T", "uri": "x:album:2"}]}}})
    got = refs.resolve("musica", "play_result", "2", {})
    assert got.ok and got.payload["uri"] == "x:album:2", got


def test_a_queued_song_is_named_by_its_query(monkeypatch):
    from widgets.musica import player
    monkeypatch.setattr(md, "_live_fields", lambda db, **k: {"mode": "youtube"})
    store.save("musica", {"yt": {"videoId": "v1", "queue": ["Song A", "Song B"]}})
    got = refs.resolve("musica", "queue_remove", "2", {})
    assert got.ok and got.payload["query"] == "Song B", got
    assert player._index({"query": "Song B"}, [{"query": "Song A"}, {"query": "Song B"}]) == 1
    assert player._index({"item": "2"}, [{"query": "Song A"}, {"query": "Song B"}]) is None, "a place is no song"
