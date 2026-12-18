"""A worker that writes a book never takes his screen nor his sound (stories, a producer with a declared split).

The class: a write that also opened. `create` and `write_chapter` selected the book they saved, so a worker composing
a story moved the book and chapter in front of him and stopped what was sounding. Saving and opening are now two acts:
`create` and `write_chapter` save by ids and answer ids, progress and plan; `open_book` (his, `"worker": false`) is
what shows a book, and his screen chains it after its own save. An edit invalidates only what came from the chapter it
edited: its track, its render, its live reading.

Both routes of the generic door: the worker's (`worker_api_exec._exec_allow` → `widget_data`, after the policy) and
his hand's (`apply_action`). Varied: book A sounding by its track or read live; the worker writes a NEW book B, or a
new chapter in the SAME book A. A worker asking to open B is refused by the policy; his hand opens B.
Disarm: `_a_create` / `_a_write_chapter` calling `_select` again → red (selection, scope and the voice move).
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from nucleo.cli.worker_policy import ALLOW, DENY, classify_act


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """Book A open on his screen and sounding (a rendered track playing, or a live reading), in an ISOLATED store."""
    from widgets import store
    from widgets.stories import data, listening
    from nucleo.conversation_host import voice_mouth
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    stops, jobs = [], []
    monkeypatch.setattr(voice_mouth, "stop", lambda *a, **k: stops.append("voice"))
    monkeypatch.setattr(voice_mouth, "live", lambda: True)
    monkeypatch.setattr(data, "_start", jobs.append)

    async def render(*args, **kwargs):
        return {"rel": "a.wav", "src": "/a"}
    monkeypatch.setattr(data.audio, "render", render)
    real_stop = listening.stop
    monkeypatch.setattr(listening, "stop", lambda db: stops.append("listening") or real_stop(db))
    act = data.apply_action
    a = act("create", {"title": "Book A"})["book_id"]
    ch = act("write_chapter", {"book_id": a, "title": "One", "lines": [{"text": "Once."}]})["chapter_id"]
    assert act("render_audio", {"book_id": a, "chapter_id": ch})["ok"]
    asyncio.run(jobs.pop())
    yield SimpleNamespace(data=data, act=act, a=a, ch=ch, stops=stops, jobs=jobs)
    for walk in jobs:
        walk.close()


def _sound(desk, how):
    if how == "track":
        assert desk.act("open_book", {"book_id": desk.a, "chapter_id": desk.ch})["ok"]
        assert desk.act("play")["ok"]
    else:
        assert desk.act("read", {"book_id": desk.a, "chapter_id": desk.ch})["ok"]   # the walk stays parked in `jobs`
    desk.stops.clear()
    return _his(desk)


def _his(desk):
    """What he has: the selection, the book's scope, what sounds, and its track."""
    v = desk.data.view_data()
    a = next(b for b in desk.data._load()["books"] if b["id"] == desk.a)
    return dict(book=v["book_id"], chapter=v["chapter_id"], scope=a.get("scope"), playing=v["playing"],
                reading=bool((v["reading"] or {}).get("on")), track=v["track"])


def _worker(action, payload):
    from nucleo.cli import worker_api_exec
    assert classify_act("widget_data", {"widget_id": "stories", "action": action, "payload": payload}) == ALLOW
    got = asyncio.run(worker_api_exec._exec_allow("widget_data", {"widget_id": "stories", "action": action,
                                                                   "payload": payload}, SimpleNamespace(uid="", task_id="t-1")))
    assert got["ok"], got
    return got["result"]["data"]


@pytest.mark.parametrize("how", ["track", "reading"])
def test_a_worker_writes_book_b_while_a_sounds_and_a_is_untouched(desk, how):
    before = _sound(desk, how)
    b = _worker("create", {"title": "Book B", "outline": ["Opening"]})
    assert b["book_id"] != desk.a and b["chapter_id"]
    w = _worker("write_chapter", {"book_id": b["book_id"], "chapter_id": b["chapter_id"], "lines": [{"text": "Hi."}]})
    assert w["chapter_id"] == b["chapter_id"]
    assert _his(desk) == before and before["playing" if how == "track" else "reading"], (_his(desk), before)
    assert not desk.stops, f"the voice or the player was stopped: {desk.stops}"
    seen = _worker("inspect", {"book_id": b["book_id"], "chapter_id": b["chapter_id"]})    # B by its ids
    assert seen["lines"][0]["text"] == "Hi." and seen["chapter_id"] == b["chapter_id"]
    assert classify_act("widget_data", {"widget_id": "stories", "action": "open_book",
                                        "payload": {"book_id": b["book_id"]}}) == DENY      # opening is his
    opened = desk.act("open_book", {"book_id": b["book_id"]})                                # his hand opens B
    assert opened["ok"] and desk.data.view_data()["book_id"] == b["book_id"]


@pytest.mark.parametrize("how", ["track", "reading"])
def test_a_worker_adds_a_chapter_to_the_book_that_sounds_and_only_that_chapter_is_new(desk, how):
    before = _sound(desk, how)
    w = _worker("write_chapter", {"book_id": desk.a, "title": "Two", "lines": [{"text": "Twice."}]})
    assert w["chapter_id"] != desk.ch
    assert _his(desk) == before and not desk.stops, (_his(desk), before, desk.stops)
    assert desk.act("inspect", {"book_id": desk.a, "chapter_id": desk.ch})["track"] == {"rel": "a.wav", "src": "/a"}
    _worker("write_chapter", {"book_id": desk.a, "chapter_id": desk.ch, "lines": [{"text": "Again."}]})
    after = _his(desk)                     # editing the chapter that sounds stops it, and only it: no track, no walk
    assert after["book"] == before["book"] and after["chapter"] == before["chapter"] and after["scope"] == before["scope"]
    assert not after["playing"] and not after["reading"] and not after["track"]
