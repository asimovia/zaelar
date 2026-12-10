"""Inside a turn, a video plays only if the media door handed it back or he handed it over (INI-090 S5, class 1).

Measured 2026-12-10 on a sandbox with the media double: for «pon el vídeo del cierre de mercados» the turn ran a web
search, its `load {query}` was refused by the door (nothing from the day it had written into the query), and it then
sent `load {videoId}` with an id from the web search — which played, around the door and around his condition. An id
is now played inside a turn only when it is in his words, a media door handed it back, or the card holds its row;
any other is refused `not_from_the_door` and the act asks by name. His hand on the card, outside a turn, is unchanged.

Disarm: `from_the_door` answering True for every id → red.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from search import hooks
from search import media as M
from widgets import server_api, store

yt = pytest.importorskip("widgets.youtube.data")

FOREIGN = "zwnE_M7IL5E"
DOOR = "A1_s5vid000"


@pytest.fixture
def turn(monkeypatch, tmp_path):
    state = {"heard": "pon el vídeo del cierre de mercados", "turn": "T1", "reading": {},
             "rows": [{"videoId": DOOR, "title": "cierre de mercados", "channel": "Bolsa Hoy", "published": "",
                       "duration": ""}]}
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(hooks, "sentence", lambda: state["heard"])
    monkeypatch.setattr(hooks, "turn", lambda: state["turn"])
    monkeypatch.setattr(hooks, "model", lambda s, u: json.dumps(state["reading"]))
    monkeypatch.setattr(yt, "_search_many", lambda q, n=5, **kw: [dict(r) for r in state["rows"]])
    monkeypatch.setattr(yt, "_oembed_title", lambda vid: {"title": "t", "channel": "c"})
    from widgets.youtube import embed_check as _ec
    monkeypatch.setattr(_ec, "keep_playable", lambda db, hits: hits)
    monkeypatch.setattr(_ec, "refused", lambda ids: set())
    M._HANDED.clear()
    return state


def _act(action: str, payload: dict) -> dict:
    return asyncio.run(server_api._dispatch("youtube", action, payload))


def _playing() -> str:
    return str(yt.view_data().get("videoId") or "")


def test_an_id_from_another_road_is_refused_and_nothing_plays(turn):
    r = _act("load", {"videoId": FOREIGN})
    assert r["ok"] is False and r["error"] == "not_from_the_door" and r["videoIds"] == [FOREIGN]
    assert _playing() == ""


def test_an_id_the_door_handed_back_plays(turn):
    assert _act("search", {"query": "cierre de mercados"})["ok"]
    _act("clear_search", {})
    r = _act("load", {"videoId": DOOR})
    assert r.get("ok") is not False, r
    assert _playing() == DOOR


def test_an_id_he_handed_over_plays(turn):
    turn["heard"] = f"pon este https://youtu.be/{FOREIGN}"
    r = _act("load", {"url": f"https://youtu.be/{FOREIGN}"})
    assert r.get("ok") is not False, r
    assert _playing() == FOREIGN


def test_his_hand_on_the_card_outside_a_turn_is_unchanged(turn):
    turn["heard"] = ""
    r = _act("load", {"videoId": FOREIGN})
    assert r.get("ok") is not False, r
    assert _playing() == FOREIGN


def test_a_row_the_card_holds_plays(turn):
    turn["heard"] = ""
    _act("add", {"videoId": FOREIGN})                         # his hand put it in the list
    turn["heard"] = "pon el segundo de mi lista"
    r = _act("load", {"videoId": FOREIGN})
    assert r.get("ok") is not False, r
    assert _playing() == FOREIGN


def test_add_refuses_a_foreign_id_among_several(turn):
    r = _act("add", {"urls": [f"https://youtu.be/{DOOR}", f"https://youtu.be/{FOREIGN}"]})
    assert r["ok"] is False and r["error"] == "not_from_the_door" and FOREIGN in r["videoIds"]
    assert not (yt.view_data().get("list") or [])


def test_the_engines_own_swap_is_not_refused(turn):
    r = _act("load", {"videoId": FOREIGN, "pick": "ours"})
    assert r.get("error") != "not_from_the_door"


def _old(vid: str, days: int) -> dict:
    import datetime as dt
    return {"videoId": vid, "title": "cierre de mercados", "channel": "Bolsa Hoy", "published": "",
            "published_on": (dt.date.today() - dt.timedelta(days=days)).isoformat(), "duration": ""}


TODAY = {"topic": "cierre de mercados", "when": {"unit": "day", "back": 0, "span": "calendar"}}


def test_a_row_named_outside_the_condition_is_not_playable_in_the_turn_that_refused_it(turn):
    turn["reading"], turn["rows"] = TODAY, [_old("OUT00000001", 4)]
    r = _act("load", {"query": "cierre de mercados"})
    assert r["error"] == "nothing_matched" and r["outside"]
    r = _act("load", {"videoId": "OUT00000001"})
    assert r["ok"] is False and r["error"] == "not_from_the_door"
    assert _playing() == ""


def test_on_his_answer_in_a_later_turn_the_row_named_outside_plays(turn):
    turn["reading"], turn["rows"] = TODAY, [_old("OUT00000001", 4)]
    assert _act("load", {"query": "cierre de mercados"})["error"] == "nothing_matched"
    turn["turn"], turn["heard"], turn["reading"] = "T2", "vale, pon ese", {}
    r = _act("load", {"videoId": "OUT00000001"})
    assert r.get("ok") is not False, r
    assert _playing() == "OUT00000001"


def test_a_row_the_card_holds_is_known_by_its_id_not_by_text():
    from widgets.youtube import data as d
    db = {"list": [{"videoId": "AAAAAAAAAAA", "title": "x"}], "title": "BBBBBBBBBBB in a title", "videoId": ""}
    assert set(d._row_ids(db)) == {"AAAAAAAAAAA"}
