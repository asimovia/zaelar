"""A track can be a FILE in the agent's own library (V2-638) — the music widget's third source.

The widget had two ways to make sound, and both are somebody else's catalog: a Spotify device, or a hidden
YouTube iframe. This is the third, and it is what makes a playlist able to mix a Spotify link, a YouTube link
and a local file, which is what the operator asked for.

The design claim these cases defend: **a local track needs no new schema.** The track shape already carries
`uri` and YouTube-audio already uses a scheme there (`yt:<id>`), so a local track is just `uri = "local:<rel>"`
and every existing path — playlists, Recent, Top, dedup — keeps working untouched.
"""
from __future__ import annotations

import pytest

from widgets.musica import local_audio


@pytest.fixture
def lib(monkeypatch, tmp_path):
    """A real library rooted in a temp workspace, and an isolated widget store."""
    from library import paths
    from nucleo import workspace as ws
    from widgets import store
    monkeypatch.setattr(ws, "root", lambda: tmp_path)
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "_wdata"))
    store._last_hash.clear()
    paths._ov_cache.update(path=None, mtime=None, data={})
    paths.ensure()
    yield paths
    paths._ov_cache.update(path=None, mtime=None, data={})


# ── the uri scheme carries it, so nothing else changes ──────────────────────────────────────────────────────

def test_a_local_track_is_recognised_by_its_uri_scheme():
    assert local_audio.is_local({"uri": "local:audio/song.mp3"}) is True
    assert local_audio.rel_of({"uri": "local:audio/song.mp3"}) == "audio/song.mp3"
    for other in ({"uri": "yt:abc"}, {"uri": "spotify:track:x"}, {}, {"uri": ""}):
        assert local_audio.is_local(other) is False
        assert local_audio.rel_of(other) == ""


def test_a_file_becomes_a_track_with_the_ordinary_shape(lib):
    (lib.dir_for("audio") / "Miles Davis - So What.mp3").write_bytes(b"x")
    t = local_audio.track_from_library("audio/Miles Davis - So What.mp3")
    assert t["artist"] == "Miles Davis" and t["title"] == "So What"
    assert t["uri"] == "local:audio/Miles Davis - So What.mp3"
    assert t["src"].startswith("/api/library/stream?path=")
    assert set(("title", "artist", "album", "art", "query", "uri", "videoId")) <= set(t)


def test_a_filename_without_a_delimiter_never_invents_an_artist(lib):
    """Guessing an artist from a bare filename is how a library fills with wrong credits that then propagate
    into Recent, Top and every playlist that holds the track."""
    (lib.dir_for("audio") / "track01.mp3").write_bytes(b"x")
    t = local_audio.track_from_library("audio/track01.mp3")
    assert t["artist"] == "" and t["title"] == "track01"


def test_a_file_that_is_not_playable_audio_is_refused(lib):
    (lib.dir_for("audio") / "song.wma").write_bytes(b"x")     # audio, but no browser decodes it
    (lib.dir_for("video") / "film.mp4").write_bytes(b"x")     # playable, but not audio
    assert local_audio.track_from_library("audio/song.wma") is None
    assert local_audio.track_from_library("video/film.mp4") is None
    assert local_audio.track_from_library("audio/missing.mp3") is None


# ── playing one: the bar shows ONE thing ───────────────────────────────────────────────────────────────────

def test_playing_a_local_track_clears_the_youtube_block(lib):
    """Leaving it behind would have the card claiming two songs at once."""
    (lib.dir_for("audio") / "a.mp3").write_bytes(b"x")
    db = {"yt": {"videoId": "abc", "cmd_seq": 3}}
    r = local_audio.play(db, local_audio.track_from_library("audio/a.mp3"))
    assert r["ok"] and db["local"]["src"] and db["yt"] == {}


def test_replaying_the_same_file_is_a_new_event(lib):
    """Without a bumped seq the widget cannot tell «play this again» from «nothing changed», and the second
    request is silently ignored."""
    (lib.dir_for("audio") / "a.mp3").write_bytes(b"x")
    t = local_audio.track_from_library("audio/a.mp3")
    db = {}
    local_audio.play(db, t)
    first = db["local"]["seq"]
    local_audio.play(db, t)
    assert db["local"]["seq"] == first + 1


def test_a_file_deleted_since_it_was_listed_refuses_out_loud(lib):
    (lib.dir_for("audio") / "a.mp3").write_bytes(b"x")
    t = local_audio.track_from_library("audio/a.mp3")
    (lib.dir_for("audio") / "a.mp3").unlink()
    r = local_audio.play({}, t)
    from widgets.say import say
    assert r["ok"] is False and r["reason"] == say("musica", "say_file_gone", "")   # in his language


# ── the widget: dispatch, the bar's mode, and mixed playlists ──────────────────────────────────────────────

def test_the_bar_reports_a_third_mode(lib):
    from widgets.musica import data
    (lib.dir_for("audio") / "a.mp3").write_bytes(b"x")
    out = data.apply_action("play_local", {"path": "audio/a.mp3"})
    assert out["ok"]
    assert data.view_data()["mode"] == "local"


def test_play_local_refuses_a_file_that_is_not_there(lib):
    from widgets.musica import data
    r = data.apply_action("play_local", {"path": "audio/nope.mp3"})
    from widgets.say import say
    assert r["ok"] is False and r["error"] == say("musica", "say_not_in_library", "")


def test_a_played_local_track_lands_in_recent(lib):
    from widgets.musica import data
    (lib.dir_for("audio") / "Nina Simone - Feeling Good.mp3").write_bytes(b"x")
    data.apply_action("play_local", {"path": "audio/Nina Simone - Feeling Good.mp3"})
    recent = data.view_data().get("recent") or []
    assert any(t.get("title") == "Feeling Good" and t.get("artist") == "Nina Simone" for t in recent)


def test_a_connector_track_still_goes_through_the_connector(lib, monkeypatch):
    """The local branch must not swallow the ordinary path."""
    from widgets.musica import data
    seen = {}

    class _R:
        ok, message, reason, track = True, "", "", None

    monkeypatch.setattr("connectors.music.control",
                        lambda action, **k: seen.update({"action": action, **k}) or _R(), raising=False)
    r = data._play_track({"title": "Something", "query": "something", "uri": "yt:abc"}, {})
    assert r["ok"] and seen["action"] == "play" and seen["uri"] == "yt:abc"


def test_a_local_track_in_a_playlist_is_never_queued_into_the_connector(lib, monkeypatch):
    """The connector queue holds query STRINGS it re-resolves; a file has nothing to re-resolve, so queueing
    it would silently drop it."""
    from widgets.musica import data
    (lib.dir_for("audio") / "a.mp3").write_bytes(b"x")
    (lib.dir_for("audio") / "b.mp3").write_bytes(b"x")
    queued = []

    class _R:
        ok, message, reason, track = True, "", "", None

    monkeypatch.setattr("connectors.music.control",
                        lambda action, **k: (queued.append((action, k.get("uri"))) if action == "queue" else None) or _R(),
                        raising=False)
    a = local_audio.track_from_library("audio/a.mp3")
    b = local_audio.track_from_library("audio/b.mp3")
    spot = {"title": "S", "artist": "", "album": "", "art": "", "query": "s", "uri": "spotify:track:s",
            "videoId": ""}
    db = data._load_db()
    db["playlists"] = [{"id": "mix", "name": "Mix", "art": "", "tracks": [a, spot, b]}]
    data._persist(db)
    out = data.apply_action("play_playlist", {"playlist": "mix"})
    assert out["ok"]
    assert [u for _, u in queued] == ["spotify:track:s"]      # only the connector track was queued
    assert data.view_data()["mode"] == "local"                # and the local first track is what plays


def test_a_local_track_ending_clears_the_bar(lib, monkeypatch):
    from widgets.musica import data
    (lib.dir_for("audio") / "a.mp3").write_bytes(b"x")
    data.apply_action("play_local", {"path": "audio/a.mp3"})
    assert data.view_data()["mode"] == "local"
    first = data.view_data()["local"]["seq"]
    data.apply_action("ended", {"local_seq": True})
    data.apply_action("ended", {})  # a late iframe notification
    assert data.view_data()["mode"] == "local"
    data.apply_action("next", {})
    assert data.view_data()["mode"] != "local"
    data.apply_action("play_local", {"path": "audio/a.mp3"})
    second = data.view_data()["local"]["seq"]
    assert second != first
    data.apply_action("ended", {"local_seq": first})
    assert data.view_data()["mode"] == "local"
    data.apply_action("ended", {"local_seq": second})
    assert data.view_data()["mode"] != "local"
    calls = []
    monkeypatch.setattr("connectors.music.control", lambda *a, **k: calls.append(a))
    data.apply_action("ended", {"local_seq": second})
    assert not calls
    assert data.view_data()["mode"] != "local"


def test_local_transport_does_not_touch_the_streaming_account(lib, monkeypatch):
    from connectors import music
    from widgets.musica import data
    from widgets import store
    file = {"src": "/api/library/audio/a.mp3", "seq": 8, "seek": {"n": 2, "to": 31}, "paused": False}
    store.save("musica", {"local": file})
    routed = []
    monkeypatch.setattr(music, "_for_control", lambda prefer: routed.append(prefer))
    for action, stopped in [("pause", True), ("pause", True), ("resume", False), ("pause", True), ("play", False)]:
        result = data.apply_action(action, {})
        assert result["ok"] and result["provider"] == "local"
        assert data.view_data()["local"] == {**local_audio.display({"local": file}), "paused": stopped}
    assert music.control("stop").ok
    assert data.view_data()["local"]["paused"]
    assert not routed
    music.control("resume", prefer="spotify")
    assert routed == ["spotify"] and data.view_data()["local"]["paused"]


def test_global_stop_sees_an_ordered_file_even_before_its_first_report(lib):
    from widgets import producers
    spec = producers.spec("musica")
    data = {"local": {"src": "/api/library/audio/a.mp3", "paused": False}}
    assert producers.is_producing(data, spec)
    data["local"]["paused"] = True
    assert not producers.is_producing(data, spec)


def test_failed_local_pause_does_not_fall_through_to_another_device(lib, monkeypatch):
    from connectors import music
    from widgets import store
    store.save("musica", {"local": {"src": "/api/library/audio/a.mp3", "paused": False}})
    routed = []
    monkeypatch.setattr(music, "_for_control", lambda prefer: routed.append(prefer))

    def fail(*args):
        raise OSError("test")

    monkeypatch.setattr(store, "save", fail)
    result = music.control("pause")
    assert not result.ok and result.provider == "local" and not routed
    assert not store.load("musica", {})["local"]["paused"]


@pytest.mark.parametrize("kind", ["invalid", "current_link", "legacy_link"])
def test_an_unreadable_source_cannot_route_elsewhere_or_rewrite_the_store(lib, monkeypatch, kind):
    from pathlib import Path
    from connectors import music
    from widgets import store
    from widgets.musica import data
    path = Path(store._path("musica"))
    if kind == "invalid":
        path.write_text("{", encoding="utf-8")
    else:
        if kind == "legacy_link":
            path = Path(store._legacy_path("musica"))
        path.symlink_to("missing.json")
    routed = []
    monkeypatch.setattr(music, "_for_control", lambda prefer: routed.append(prefer))
    result = data.apply_action("pause", {})
    assert not result["ok"] and not routed
    assert path.read_text(encoding="utf-8") == "{" if kind == "invalid" else path.is_symlink()


def test_a_local_file_never_adjusts_a_streaming_device(lib, monkeypatch):
    from connectors import music
    from widgets import store
    from widgets.musica import data
    store.save("musica", {"local": {"src": "/api/library/audio/a.mp3", "seq": 7}})
    routed = []
    monkeypatch.setattr(music, "_for_control", lambda prefer: routed.append(prefer))
    for action in ("volume_up", "volume_down", "set_volume"):
        assert not data.apply_action(action, {"level": 45})["ok"]
    assert not routed
    for mute in (True, False):
        assert data.apply_action("set_volume", {"mute": mute})["ok"]
        view = data.view_data()
        assert view["volume"]["muted"] is mute and view["local"]["seq"] == 7
        assert view["volume"]["level"] is None
        assert not routed


def test_local_mute_needs_a_player_receipt(lib, monkeypatch):
    from nucleo.circuit import spec, verify
    from tests.browser.unit.musica.page_player import page_player
    from widgets import store
    from widgets.musica import data
    store.save("musica", {"local": {"src": "/api/library/audio/a.mp3", "seq": 7}})
    says = page_player(monkeypatch)
    for mute in (True, False):
        goal = spec.render("musica", "set_volume", {"mute": mute})
        assert goal
        assert data.apply_action("set_volume", {"mute": mute})["ok"]
        says(muted=not mute, volume=100)
        assert verify.check(goal) is False
        says(muted=mute, volume=100)
        assert verify.check(goal) is True


def test_local_mute_survives_replay_but_a_late_tap_never_changes_a_provider(lib, monkeypatch):
    from connectors import music
    from widgets.musica import data
    (lib.dir_for("audio") / "a.mp3").write_bytes(b"x")
    routed = []
    monkeypatch.setattr(music, "_for_control", lambda prefer: routed.append(prefer))
    data.apply_action("play_local", {"path": "audio/a.mp3"})
    assert data.apply_action("mute_local", {"mute": True, "seq": 1})["ok"]
    data.apply_action("play_local", {"path": "audio/a.mp3"})
    assert data.view_data()["volume"]["muted"]
    data.apply_action("next", {})
    assert not data.apply_action("mute_local", {"mute": False, "seq": 2})["ok"]
    assert not routed


def test_replacement_does_not_confirm_or_receive_an_old_mute(lib, monkeypatch):
    from nucleo.circuit import spec, verify
    from tests.browser.unit.musica.page_player import page_player
    from widgets import store
    from widgets.musica import data
    store.save("musica", {"local": {"src": "/api/library/audio/a.mp3", "seq": 7}})
    says = page_player(monkeypatch)
    goal = spec.render("musica", "set_volume", {"mute": True})
    assert goal
    store.save("musica", {"local": {"src": "/api/library/audio/a.mp3", "seq": 8}})
    says(muted=True, volume=100)
    assert verify.check(goal) is not True
    assert not data.apply_action("mute_local", {"mute": True, "seq": 7})["ok"]
    assert not data.view_data()["volume"]["muted"]


def test_a_file_at_full_volume_does_not_confirm_a_numeric_request(lib, monkeypatch):
    from nucleo.circuit import spec
    from tests.browser.unit.musica.page_player import page_player
    from widgets import store
    store.save("musica", {"local": {"src": "/api/library/audio/a.mp3", "seq": 7}})
    page_player(monkeypatch)(muted=False, volume=100)
    assert spec.render("musica", "set_volume", {"level": 100}) is None
