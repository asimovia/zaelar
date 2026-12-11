"""A song picked from what the card found plays by its title AND who made it, and the songs found after it are its
queue (node 4.470). Measured in a phone session: «the second one» was a song whose TITLE is an artist's name, by
somebody else — searched by its title alone, the artist's own hit sounded; and «next» right after a pick had no queue."""
from __future__ import annotations

from types import SimpleNamespace

from widgets.musica import browse

ROWS = [{"kind": "track", "name": "Song One", "owner": "First Artist", "uri": "x:track:1"},
        {"kind": "track", "name": "Artist Name", "owner": "Somebody Else", "uri": "x:track:2"},
        {"kind": "album", "name": "An Album", "owner": "First Artist", "uri": "x:album:1"},
        {"kind": "track", "name": "Song Three", "owner": "Third Artist", "uri": "x:track:3"}]


def _pick(monkeypatch, uri):
    from connectors import music
    asked = []

    def play_list(items):
        asked.append(list(items))
        return SimpleNamespace(ok=True, message="w0", reason="", extra={})
    monkeypatch.setattr(music, "play_list", play_list)
    monkeypatch.setattr(browse, "found_rows", lambda: list(ROWS))
    monkeypatch.setattr(browse, "after_play", lambda q, r: None)
    out = browse.a_play_result("play_result", {"uri": uri} if uri else {})
    return out, asked


def test_the_pick_plays_by_title_and_artist_and_queues_the_songs_after_it(monkeypatch):
    out, asked = _pick(monkeypatch, "x:track:2")
    assert out["ok"] and out["position"] == 2 and out["name"] == "Artist Name"
    assert asked == [[("Artist Name Somebody Else", "x:track:2"), ("Song Three Third Artist", "x:track:3")]]


def test_the_last_song_is_a_queue_of_one_and_a_whole_is_never_queued(monkeypatch):
    _out, asked = _pick(monkeypatch, "x:track:3")
    assert asked == [[("Song Three Third Artist", "x:track:3")]]


def test_a_row_is_picked_by_its_uri_and_nothing_else(monkeypatch):
    """V2-965: the row is named by its uri — his «the second one» or «the one by …» is resolved to it by the card's
    `ref_index` before the act; a place or a title reaching the act is no row."""
    assert _pick(monkeypatch, None)[0]["ok"] is False                       # nothing named: asked which
    assert _pick(monkeypatch, "x:track:9")[0]["error"] == "item_not_found"  # an uri the list does not hold
    for payload in ({"item": 2}, {"name": "Song One"}):
        assert browse.a_play_result("play_result", payload)["ok"] is False, payload
