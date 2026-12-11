"""V2-952 T2 · The end of a video advances the queue ONCE, by the video that ended, and only with autoplay on.

  · `ended` names its video: a late report for a video that is no longer the current one is ignored, so it can never
    skip the one playing now;
  · `autoplay` is a stored preference, ON by default, set through `set_preference` (no action of its own); off, the
    end of a video is only marked;
  · `next` and `ended` share one advance step.
"""
import pytest

from widgets import store
from widgets.youtube import data as yt

_A, _B, _C = "AAAAAAAAAAA", "BBBBBBBBBBB", "CCCCCCCCCCC"


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    yield
    yt.apply_action("clear_preference", {"key": "autoplay"})   # a preference is a rules row: leave none behind


def _queue_and_play():
    db = yt._load()
    db["list"] = [{"videoId": v, "title": v, "url": "https://youtu.be/" + v} for v in (_A, _B, _C)]
    store.save(yt.WID, db)
    yt.apply_action("play_item", {"videoId": yt._load()["list"][0]["videoId"]})
    assert yt._load()["videoId"] == _A


def test_autoplay_is_on_until_he_switches_it_off():
    assert yt.view_data()["autoplay"] is True
    r = yt.apply_action("set_preference", {"key": "autoplay", "value": False})
    assert r["ok"] and r["key"] == "autoplay" and r["value"] is False
    assert yt.view_data()["autoplay"] is False


def test_the_end_of_the_current_video_advances_once():
    _queue_and_play()
    yt.apply_action("ended", {"videoId": _A})
    assert yt._load()["videoId"] == _B


def test_a_late_end_of_a_video_no_longer_playing_skips_nothing():
    _queue_and_play()
    yt.apply_action("next", {})
    assert yt._load()["videoId"] == _B
    r = yt.apply_action("ended", {"videoId": _A})        # the old video's end arrives after he skipped
    assert r["stale"] is True and yt._load()["videoId"] == _B


def test_with_autoplay_off_the_end_is_only_marked():
    _queue_and_play()
    yt.apply_action("set_preference", {"key": "autoplay", "value": "off"})
    yt.apply_action("ended", {"videoId": _A})
    d = yt._load()
    assert d["videoId"] == _A and d["paused"] is True and d["last_cmd"] == "ended"
    assert yt.apply_action("next", {})["videoId"] == _B   # his own «next» still moves on
