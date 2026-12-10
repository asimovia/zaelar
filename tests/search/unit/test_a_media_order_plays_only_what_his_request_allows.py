"""A video or music order plays only what the condition his request states allows (INI-090 S5, step 4).

Measured on a ride (2026-12-09): «ponme el cierre de mercados de hoy» played a six-day-old video. The YouTube card's
`search`, `load` and `queue_search` and the music connector's `search` and `play` now go through the one media door:
the condition is read from his words, applied by code, and the receipt carries it, its window and the rows-grammar
`where`. None meets it → the act says `nothing_matched`, names what there was, and nothing plays. A request that
states nothing plays as before.

Disarm: the card fetching around the door (`_search_door` → `_search_many`) → red.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json

import pytest

from search import hooks
from widgets import store

yt = pytest.importorskip("widgets.youtube.data")


def _ago(days: int) -> str:
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


def _hit(i: int, days: int, dur: int = 600) -> dict:
    return {"videoId": f"v{i:010d}", "title": f"cierre de mercados {i}", "channel": "Canal",
            "published": f"hace {days} días", "published_on": _ago(days), "duration_s": dur, "duration": ""}


TODAY = {"topic": "cierre de mercados", "when": {"unit": "day", "back": 0, "span": "calendar"}}


@pytest.fixture
def card(monkeypatch, tmp_path):
    state = {"reading": {}, "hits": [], "heard": "ponme el cierre de mercados de hoy"}
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(hooks, "model", lambda s, u: json.dumps(state["reading"]))
    monkeypatch.setattr(hooks, "sentence", lambda: state["heard"])
    monkeypatch.setattr(yt, "_search_many", lambda q, n=5, **kw: [dict(h) for h in state["hits"]][:max(n, 12)])
    from widgets.youtube import embed_check as _ec
    monkeypatch.setattr(_ec, "keep_playable", lambda db, hits: hits)
    monkeypatch.setattr(_ec, "refused", lambda ids: set())
    return state


def _act(action: str, payload: dict) -> dict:
    from widgets import server_api
    return asyncio.run(server_api._dispatch("youtube", action, payload))


def test_load_plays_todays_video_wherever_the_source_ranked_it(card):
    card["reading"], card["hits"] = TODAY, [_hit(1, 6), _hit(2, 3), _hit(3, 0)]
    r = _act("load", {"query": "cierre de mercados"})
    assert r.get("ok") is not False, r
    assert str(yt.view_data().get("videoId")) == "v0000000003"


def test_load_with_nothing_from_today_plays_nothing_and_names_what_there_is(card):
    card["reading"], card["hits"] = TODAY, [_hit(1, 6), _hit(2, 3)]
    r = _act("load", {"query": "cierre de mercados"})
    assert r["ok"] is False and r["error"] == "nothing_matched"
    assert [o["published_on"] for o in r["outside"]] == [_ago(3), _ago(6)]
    assert r["where"] == {"published_on>=": _ago(0), "published_on<=": _ago(0)}
    assert not yt.view_data().get("videoId")


def test_the_search_receipt_carries_the_condition_its_window_and_where(card):
    card["reading"], card["hits"] = TODAY, [_hit(1, 6), _hit(2, 0), _hit(3, 0)]
    r = _act("search", {"query": "cierre de mercados"})
    assert r["ok"] and r["count"] == 2 and all(x["published_on"] == _ago(0) for x in r["results"])
    assert r["condition"]["when"] == TODAY["when"] and "topic" not in r["condition"]
    assert r["window"][0].startswith(_ago(0)) and r["where"]["published_on>="] == _ago(0)


def test_a_length_is_a_band_on_the_receipt(card):
    card["reading"] = {"topic": "yoga", "max_s": 600}
    card["hits"] = [_hit(1, 30, 1800), _hit(2, 30, 420)]
    r = _act("search", {"query": "yoga"})
    assert [x["duration_s"] for x in r["results"]] == [420] and r["where"] == {"duration_s<=": 600}


def test_a_request_that_states_nothing_is_answered_as_before(card):
    card["reading"], card["heard"] = {}, "busca vídeos del cierre de mercados"
    card["hits"] = [_hit(1, 6), _hit(2, 3), _hit(3, 0)]
    r = _act("search", {"query": "cierre de mercados", "n": 3})
    assert r["ok"] and r["count"] == 3 and "condition" not in r and "where" not in r
    assert [x["published_on"] for x in r["results"]] == [_ago(6), _ago(3), _ago(0)], "the index's order"


def test_queue_search_queues_only_what_meets_it(card):
    card["reading"], card["hits"] = TODAY, [_hit(1, 6), _hit(2, 0), _hit(3, 2), _hit(4, 0)]
    r = _act("queue_search", {"query": "cierre de mercados", "n": 3})
    assert r.get("ok") is not False, r
    assert [it["videoId"] for it in yt.view_data().get("list") or []] == ["v0000000002", "v0000000004"]
    assert r["where"]["published_on>="] == _ago(0)


def _albums():
    last = str(dt.date.today().year - 1)
    return {"source": "itunes", "tracks": [], "playlists": [], "shows": [], "artists": [],
            "albums": [{"name": "Disco Nuevo", "artist": "A", "year": last, "published_on": f"{last}-05-01",
                        "uri": "", "source": "itunes"},
                       {"name": "Disco Viejo", "artist": "A", "year": "2001", "published_on": "2001-05-01",
                        "uri": "", "source": "itunes"}]}


def test_music_search_keeps_last_years_album_and_says_so(card, monkeypatch):
    from connectors.music import catalog
    from widgets.musica import browse
    monkeypatch.setattr(catalog, "search", lambda q: _albums())
    card["reading"] = {"topic": "A", "when": {"unit": "year", "back": 1, "span": "calendar"}}
    r = browse.a_search("search", {"query": "A"})
    assert [c["name"] for c in r["candidates"]] == ["Disco Nuevo"] and r["where"]["published_on>="].endswith("-01-01")
    card["reading"] = {"topic": "A", "when": {"unit": "day", "back": 0, "span": "calendar"}}
    r = browse.a_search("search", {"query": "A"})
    assert r["candidates"] == [] and r["nothing_matched"] is True and r["outside"]


def test_music_play_with_nothing_that_meets_it_plays_nothing(card, monkeypatch):
    import connectors.music as music
    monkeypatch.setattr(music, "_found", lambda q: {"answer": {}, "candidates": [], "nothing_matched": True,
                                                     "outside": [{"name": "Disco Viejo"}], "where": {"x>=": 1}})

    class _Prov:
        name, plays_in_page = "fake", False

        def play(self, **kw):
            pytest.fail("nothing meets the condition: the provider is never asked to play")
    monkeypatch.setattr(music, "_choose", lambda prefer, screen: (_Prov(), ""))
    monkeypatch.setattr(music, "_already", lambda prov, q: None)
    res = music._play.__wrapped__("disco de hoy de A", "") if hasattr(music._play, "__wrapped__") else \
        music._play("disco de hoy de A", "")
    assert res.ok is False and res.reason == "nothing_matched" and res.extra["outside"]
    assert res.message, "the line is read from the pack, never empty"
