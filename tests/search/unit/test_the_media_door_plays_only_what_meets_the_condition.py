"""The media door hands back only what meets the condition the request states (INI-090 S5, step 3).

Measured on a ride (2026-12-09): «ponme el cierre de mercados de hoy» played a six-day-old video. Here the door reads
the condition while it asks the sources, drops by code every row outside it, asks a source that can filter by upload
time once more inside the window when nothing that came back fits, and answers `nothing_matched` — with the newest
rows outside it named — when nothing fits at all, so nothing plays. A request that states nothing is answered as it
always was. Rows are dated relative to the real clock, as the door judges them.

Disarm: the door keeping `cands` instead of what `fits` → red.
"""
from __future__ import annotations

import contextvars
import datetime as dt
import json

import pytest

from search import hooks
from search import media as M
from search import video as V


def _ago(days: float) -> str:
    return (dt.datetime.now() - dt.timedelta(days=days)).date().isoformat()


def _vid(i: int, days: float, dur: int | None = 600, title: str = "cierre de mercados") -> dict:
    return {"videoId": f"{i:011d}", "title": f"{title} {i}", "channel": "c", "published_on": _ago(days),
            "duration_s": dur}


TODAY = {"when": {"unit": "day", "back": 0, "span": "calendar"}}
YESTERDAY = {"when": {"unit": "day", "back": 1, "span": "calendar"}}


@pytest.fixture
def reads(monkeypatch):
    """The reader answers `reads[0]`; every call is counted."""
    state = {"answer": {}, "calls": [], "sentence": ""}
    monkeypatch.setattr(hooks, "model", lambda system, user: state["calls"].append(user) or json.dumps(state["answer"]))
    monkeypatch.setattr(hooks, "sentence", lambda: state["sentence"])
    return state


@pytest.fixture
def videos(monkeypatch):
    """The video door's answers: `unfiltered`, and `windowed` when asked inside a window."""
    state = {"unfiltered": [], "windowed": [], "asked": []}

    def fake(q, n=5, *, after=None, before=None, **kw):
        state["asked"].append({"q": q, "after": after, "before": before})
        return list(state["windowed"] if after else state["unfiltered"])
    monkeypatch.setattr(V, "find_videos", fake)
    return state


def test_only_todays_video_is_handed_back(reads, videos):
    reads["answer"] = {"topic": "cierre de mercados", **TODAY}
    videos["unfiltered"] = [_vid(1, 6), _vid(2, 0), _vid(3, 4)]
    got = M.find_media("cierre de mercados", kind="video")
    assert [c["video_id"] for c in got["candidates"]] == [f"{2:011d}"]
    assert got["condition"]["when"] == TODAY["when"] and not got.get("nothing_matched")


def test_nothing_that_came_back_fits_so_the_source_is_asked_inside_the_window(reads, videos):
    reads["answer"] = {"topic": "cierre de mercados", **TODAY}
    videos["unfiltered"] = [_vid(1, 6), _vid(3, 4)]
    videos["windowed"] = [_vid(7, 0), _vid(8, 0)]
    got = M.find_media("cierre de mercados hoy", kind="video")
    assert {c["video_id"] for c in got["candidates"]} == {f"{7:011d}", f"{8:011d}"}
    again = videos["asked"][-1]
    assert again["q"] == "cierre de mercados", "asked by its topic, without the words of time"
    assert again["after"] and again["before"] and again["before"] - again["after"] == pytest.approx(86400, abs=3700)


def test_when_nothing_fits_nothing_is_handed_back_and_what_there_is_is_named(reads, videos):
    reads["answer"] = {"topic": "cierre de mercados", **TODAY}
    videos["unfiltered"] = [_vid(1, 6), _vid(3, 4), _vid(4, 2)]
    got = M.find_media("cierre de mercados", kind="video")
    assert got["candidates"] == [] and got["nothing_matched"] is True
    assert [o["video_id"] for o in got["outside"]] == [f"{4:011d}", f"{3:011d}", f"{1:011d}"], "newest first"
    assert all("item" not in o for o in got["outside"])


def test_a_length_is_applied_the_same_way(reads, videos):
    reads["answer"] = {"topic": "yoga", "max_s": 300}
    videos["unfiltered"] = [_vid(1, 30, 1800, "yoga"), _vid(2, 30, 240, "yoga"), _vid(3, 30, None, "yoga")]
    got = M.find_media("yoga", kind="video")
    assert [c["video_id"] for c in got["candidates"]] == [f"{2:011d}"]


def test_a_request_that_states_nothing_is_answered_as_before(reads, videos):
    videos["unfiltered"] = [_vid(i, i) for i in range(1, 10)]
    got = M.find_media("cierre de mercados", kind="video", k=5)
    assert len(got["candidates"]) == 5 and got["condition"] == {} and not got.get("nothing_matched")
    assert len(videos["asked"]) == 1, "no second ask without a condition"


def test_a_callers_own_reading_is_used_and_none_is_none(reads, videos):
    videos["unfiltered"] = [_vid(1, 6), _vid(2, 0)]
    got = M.find_media("x", kind="video", condition={})
    assert len(got["candidates"]) == 2 and reads["calls"] == [], "condition={}: the reader is not asked"
    got = M.find_media("x", kind="video", condition=TODAY)
    assert [c["video_id"] for c in got["candidates"]] == [f"{2:011d}"] and reads["calls"] == []


def test_his_words_are_read_in_his_context_not_the_readers_thread(reads, videos):
    var = contextvars.ContextVar("turn_words", default="")
    hooks_sentence = lambda: var.get()  # noqa: E731 — what `nucleo.request.model.heard` is: a context read
    import search.hooks as H
    H.sentence = hooks_sentence
    var.set("ponme el cierre de mercados de hoy")
    videos["unfiltered"] = [_vid(1, 0)]
    M.find_media("cierre de mercados", kind="video")
    assert reads["calls"][-1].startswith("ponme el cierre de mercados de hoy")


def test_a_reader_that_fails_costs_no_row(monkeypatch, videos):
    monkeypatch.setattr(hooks, "model", lambda s, u: (_ for _ in ()).throw(RuntimeError("down")))
    videos["unfiltered"] = [_vid(1, 6), _vid(2, 0)]
    got = M.find_media("x", kind="video")
    assert len(got["candidates"]) == 2 and "failure" not in got


def test_music_by_its_year_and_podcast_episodes_by_their_day(reads):
    last_year = dt.datetime.now().year - 1
    answer = {"source": "itunes", "tracks": [], "playlists": [], "shows": [], "artists": [],
              "albums": [{"name": "Jazz Now", "artist": "A", "year": str(last_year), "uri": "", "source": "itunes"},
                         {"name": "Jazz Old", "artist": "A", "year": "2001", "uri": "", "source": "itunes"}]}
    reads["answer"] = {"topic": "jazz", "when": {"unit": "year", "back": 1, "span": "calendar"}}
    got = M.find_media("jazz", catalogue=lambda q: answer, video=False)
    assert [c["name"] for c in got["candidates"]] == ["Jazz Now"]

    eps = [{"title": "338. The Show", "owner": "The Show", "published_on": _ago(1), "duration_s": 4400,
            "url": "https://example.com/338.mp3", "source": "itunes"},
           {"title": "337. The Show", "owner": "The Show", "published_on": _ago(8), "duration_s": 4000,
            "url": "https://example.com/337.mp3", "source": "itunes"}]
    reads["answer"] = {"topic": "The Show", **YESTERDAY}
    got = M.find_media("The Show", kind="podcast", episodes=lambda q: eps)
    assert [c["name"] for c in got["candidates"]] == ["338. The Show"]
    assert got["candidates"][0]["kind"] == "episode" and got["candidates"][0]["url"].endswith("338.mp3")


@pytest.mark.parametrize("row, cond, ok", [
    ({"published_on": "2025"}, {"when": {"unit": "year", "back": 1, "span": "calendar"}}, None),
    ({"published_on": "2001"}, {"when": {"unit": "year", "back": 1, "span": "calendar"}}, False),
])
def test_a_row_known_only_by_its_year_fits_a_window_it_overlaps(row, cond, ok):
    last = str(dt.datetime.now().year - 1)
    row = {"published_on": last} if ok is None else row
    assert M.fits(row, cond) is (ok is None)
