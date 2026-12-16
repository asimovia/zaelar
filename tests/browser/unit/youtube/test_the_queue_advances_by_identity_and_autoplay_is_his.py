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


def test_mixed_queue_round_trip_and_resume(monkeypatch):
    from widgets.youtube import sources
    from connectors.torrent import service
    monkeypatch.setattr(service, "status", lambda rid: {"ok": True, "name": rid})
    db = yt._load()
    db["list"] = [{"source": "local", "src": "/api/library/stream?path=" + name, "title": name,
                   "videoId": "", "channel": "Library"} for name in ("a.mp4", "b.mp4")]
    db["list"] += [sources.item_from_torrent("HASH"), {"videoId": _A, "title": "A"}]
    store.save(yt.WID, db)
    act = yt.apply_action
    ids = [r["videoId"] for r in yt.view_data()["list"]]
    assert all(ids) and len(set(ids)) == 4
    act("save_list", {"name": "mix"})
    act("clear_list")
    assert act("play_list", {"list": "mix"})["ok"]
    act("pause")
    act("play")
    assert yt.view_data()["videoId"] == ids[0]
    act("player_progress", {"videoId": ids[0], "pos": 42, "dur": 100})
    for prev, current in zip(ids, ids[1:]):
        act("ended", {"videoId": prev})
        assert act("ended", {"videoId": prev})["stale"]
        assert yt.view_data()["videoId"] == current
    assert not yt.view_data()["src"]
    act("clear_list")
    assert act("load", {"videoId": ids[0]})["ok"]
    assert yt.view_data()["watch"][ids[0]]["p"] == 42
    assert act("add", {"videoId": ids[2]})["ok"]
    assert yt.view_data()["list"][0]["torrent_id"] == "HASH"
    act("close")
    assert not yt.view_data()["src"] and not yt.view_data()["videoId"]


@pytest.mark.parametrize("kind", ["local", "torrent"])
def test_follow_stream_collection_and_play_from_feed(monkeypatch, kind):
    from library import index
    from connectors.torrent import service
    from widgets.youtube import channels
    monkeypatch.setattr(channels, "find", lambda name: pytest.fail("unexpected channel lookup"))
    monkeypatch.setattr(index, "listing", lambda *a, **k: [
        {"url": "/api/library/stream?path=b.mp4", "name": "b", "rel": "b.mp4", "updated": 10}])
    monkeypatch.setattr(service, "active", lambda: [
        {"id": "hash", "kind": "video", "playable": True, "name": "b"}])
    monkeypatch.setattr(service, "status", lambda rid: {"ok": True})
    act = yt.apply_action
    assert act("follow_channel", {"channel": "Collection", "channel_id": kind})["ok"]
    row, = yt.view_data()["feed"]
    assert act("open_channel", {"channel": "Collection"})["id"] == kind
    assert yt.view_data()["channel_page"]["items"][0]["id"] == row["videoId"]
    assert act("load", {"videoId": row["videoId"]})["ok"]
    assert yt.view_data()["source"] == kind
    from widgets import producers
    assert producers.starts_production("youtube", "play_" + kind)
    assert producers.is_producing(yt.view_data(), producers.spec("youtube"))
    assert act("unfollow_channel", {"channel": "Collection"})["ok"]
    assert not yt.view_data()["feed"]
    assert yt.view_data()["history"][0]["videoId"] == row["videoId"]
