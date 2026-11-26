"""The brain sees what the music card shows, and volume reaches the player making the sound (V2-812 T-02).

Measured on a phone: the card showed a song playing, yet every read of it said «items: NONE — the card is OPEN but
EMPTY» — the only thing the brain got was the saved-lists index, and he had no lists. Asked «are you sure it isn't
muted?», the agent answered it had no data and the card was empty. And the volume, by voice or by the card's own
slider, went to the first connected provider (Spotify, on a device elsewhere) while the sound came from somewhere
else.

Now emptiness is the widget's to say (`refs.items_line` defers to a published interior), the music card publishes
its live state (song, which player and where; whether the page player plays, its volume and a silent browser are
what that player REPORTS — the app's state line, V2-884), and every control goes
to the provider the last start was recorded on (`connectors.music.sounding_provider`).
"""
from __future__ import annotations

import pytest

from connectors import music
from connectors.music import base as mb
from connectors.music import registry
from widgets.musica import data as md


class _Remote(mb.MusicProvider):
    """A connected provider that plays on a device elsewhere, recording what it is asked."""
    name = "spotify"
    plays_elsewhere = True

    def __init__(self):
        self.calls: list = []

    def connected(self): return True
    def search(self, query, limit=5): return []
    def play(self, query="", uri="", device=""): return mb.MusicResult(ok=False, reason="no_track")
    def pause(self): self.calls.append("pause"); return mb.MusicResult(ok=True, provider=self.name)
    def resume(self): return mb.MusicResult(ok=True, provider=self.name)
    def next(self): self.calls.append("next"); return mb.MusicResult(ok=True, provider=self.name)
    def previous(self): return mb.MusicResult(ok=True, provider=self.name)

    def set_volume(self, percent):
        self.calls.append(("volume", percent))
        return mb.MusicResult(ok=True, provider=self.name, action="volume")

    def now_playing(self):
        return mb.NowPlaying(playing=True, volume=40, provider=self.name, device="Home computer",
                             track=mb.Track(id="t9", title="Elsewhere", artist="Someone"))


@pytest.fixture
def card(monkeypatch, tmp_path):
    import widgets.store as store
    from connectors.music import youtube_audio as yta
    from connectors.spotify import auth
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))   # the store's own layout: `has_state` reads it too
    monkeypatch.setattr(auth, "status", lambda: {"logged_in": True, "can_connect": True})
    remote, page = _Remote(), yta.YouTubeAudioProvider()
    monkeypatch.setattr(registry, "available", lambda: [remote, page])
    monkeypatch.setattr(registry, "get", lambda n: {"spotify": remote, "youtube": page}.get(n))
    store.save("musica", {"yt": {"videoId": "VID00000001", "title": "Dai Dai - Shakira", "paused": False,
                                 "cmd_seq": 2, "volume": 50},
                          "source": {"provider": "youtube", "screen": "mobile:aa11", "query": "shakira"}})
    return remote


def test_a_card_showing_a_song_with_no_lists_is_not_empty(card, monkeypatch):
    from widgets import read as widget_read
    from widgets import refs
    from tests.browser.unit.musica.page_player import page_player
    assert "VACÍO" not in refs.items_line("musica"), "no saved lists is not «nothing on the widget»"
    block = widget_read.read("musica")
    assert "Dai Dai" in block and "Shakira" in block and "phone" in block, "the song he sees reaches the brain"
    assert "volume 50%" not in block, "V2-884: the page player's volume is what it REPORTS, never the order"
    page_player(monkeypatch)(playing=True, playing_id="VID00000001", muted=False, volume=50)
    block = widget_read.read("musica")
    assert "volume=50" in block and "musica@phone(front): playing" in block, block


def test_a_card_with_nothing_on_it_is_still_said_empty(card):
    import widgets.store as store
    from widgets import refs
    store.save("musica", {})
    md._np_last.update(at=0.0, np=None)
    card.now_playing = lambda: mb.NowPlaying(playing=False, provider="spotify")
    assert "VACÍO" in refs.items_line("musica"), "a truly empty widget keeps saying so"


def test_volume_by_voice_and_by_slider_reaches_the_player_that_sounds(card):
    r = music.control("volume_up")
    assert r.ok and md._load_db()["yt"]["volume"] == 65, "50 + a notch, on the page player that sounds"
    md.apply_action("set_volume", {"level": 30})
    assert md._load_db()["yt"]["volume"] == 30
    assert not [c for c in card.calls if isinstance(c, tuple)], "the device elsewhere was never touched"


def test_a_start_recorded_on_the_device_sends_the_controls_there(card):
    music.placement.record("spotify", device_id="pc", device="Home computer", screen="desktop:bb22")
    music.control("set_volume", percent=20)
    music.control("next")
    assert ("volume", 20) in card.calls and "next" in card.calls
    assert "Home computer" in md.prompt_digest(), "the digest names the device it sounds on"



def _state_lines(block: str) -> list:
    return [ln for ln in block.splitlines() if "musica@" in ln or "musica: state" in ln]


def test_with_spotify_playing_the_page_says_nothing_beside_it(card, monkeypatch):
    """V2-884 audit P1: Spotify sounding on his device and the state block said `musica@computer(front): !playing` — or
    `musica: state unreported` — beside «NOW … · Spotify · playing». The page player's report is the card's state only
    while the page plays (`surface_acts`); a provider's device is the provider's line."""
    from widgets import read as widget_read
    from tests.browser.unit.musica.page_player import page_player
    from widgets import store
    store.save("musica", {"yt": {"videoId": "VID00000001", "title": "Dai Dai", "paused": True, "volume": 50},
                          "source": {"provider": "spotify", "device_id": "pc", "live": True}})
    md._np_last.update(at=0.0, np=None)
    page_player(monkeypatch)(playing=False, playing_id="VID00000001", muted=False, volume=50)
    block = widget_read.read("musica")
    assert "Elsewhere" in block and "Spotify" in block and "playing" in block, block
    lines = _state_lines(block)
    assert lines and not any("Dai Dai" in ln or "!playing" in ln for ln in lines), \
        f"the page's stale report or order spoke beside Spotify: {block}"
    class _Ctx:                                                     # X1: the tick stores what Spotify plays
        def save(self, data):
            store.save("musica", data)
    md.tick(_Ctx())
    assert any('playing (stop: pause), title="Elsewhere" (ordered)' in ln for ln in _state_lines(widget_read.read("musica"))), \
        widget_read.read("musica")
    store.save("musica", {"yt": {"videoId": "VID00000001", "title": "Dai Dai", "volume": 50},
                          "source": {"provider": "youtube", "screen": "mobile:aa11"}})
    assert _state_lines(widget_read.read("musica")), "a song in the page: its report is the state again"


def test_disarm_a_page_line_beside_spotify_contradicts_it(card, monkeypatch):
    """Disarm: `surface_acts` always True → the page's «!playing» rides beside Spotify's «playing»."""
    from widgets import read as widget_read
    from tests.browser.unit.musica.page_player import page_player
    from widgets import store
    monkeypatch.setattr(md, "surface_acts", lambda db: True)
    store.save("musica", {"yt": {"videoId": "VID00000001", "title": "Dai Dai", "paused": True, "volume": 50},
                          "source": {"provider": "spotify", "device_id": "pc", "live": True}})
    md._np_last.update(at=0.0, np=None)
    page_player(monkeypatch)(playing=False, playing_id="VID00000001", muted=False, volume=50)
    assert _state_lines(widget_read.read("musica")), "the disarm did not land"


def test_spotify_is_read_while_someone_looks_and_stored_only_when_it_changes(card, monkeypatch):
    """X1 (plan estado-UI §12): he pauses or skips in Spotify itself and the card, open, kept the old track. Its tick
    reads Spotify while the card is on a screen or the session is ours, and stores the reading only when it changed
    (the save repaints the card and feeds its line); nobody looking at a session not ours costs no call at all.
    Disarm: the tick reads with nobody looking → red."""
    import widgets.store as store
    from tests.on_screen import show
    from widgets.musica import now_playing as np_mod
    calls, saved = [], []
    reading = {"title": "Elsewhere", "artist": "Someone", "playing": True, "device": "Home computer"}
    monkeypatch.setattr(np_mod, "_read_now_playing", lambda: calls.append(1) or dict(reading))

    class _Ctx:
        def save(self, data):
            saved.append(dict(data.get("spotify_seen") or {}))
            store.save("musica", data)
    store.save("musica", {"source": {}})                         # Spotify plays, never our session, nobody looks
    md.tick(_Ctx())
    assert calls == [], "a reading with nobody looking at a session not ours"
    show("desktop:x1", ["musica"])                               # he opens the card
    md.tick(_Ctx())
    md.tick(_Ctx())                                              # nothing changed: nothing stored again
    reading.update(title="Another one", playing=False)           # he skips and pauses in Spotify
    md.tick(_Ctx())
    assert len(calls) == 3 and [s["title"] for s in saved] == ["Elsewhere", "Another one"], (calls, saved)


def test_what_another_person_of_the_account_plays_is_never_kept(card, monkeypatch):
    """X1, the review: the tick kept what Spotify played on ANOTHER person's device of the account, and the line carried
    it into every prompt. What the card would show is what it keeps: never ours there, nothing (operator, 2026-11-08).
    Disarm: the tick keeps the reading as it is → red."""
    import widgets.store as store
    from tests.on_screen import show
    from widgets import state_render
    from widgets.musica import now_playing as np_mod
    monkeypatch.setattr(np_mod, "_read_now_playing", lambda: {"title": "Su canción", "artist": "Alguien", "playing": True,
                                                                "device": "Móvil de Ana", "device_id": "ana",
                                                                "provider": "spotify"})
    monkeypatch.setattr(np_mod, "_elsewhere", lambda db, now: {"provider": "spotify", "device": "Móvil de Ana"})

    class _Ctx:
        def save(self, data):
            store.save("musica", data)
    store.save("musica", {"source": {}})                         # the account plays elsewhere, never our session
    show("desktop:x1b", ["musica"])
    md.tick(_Ctx())
    assert not (md._load_db().get("spotify_seen") or {}), "another person's song was kept"
    assert "Su canción" not in state_render.clause("musica"), state_render.clause("musica")
