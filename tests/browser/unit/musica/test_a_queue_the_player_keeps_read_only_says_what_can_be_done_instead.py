"""A queue the player keeps read-only is said with what can be done instead (V2-980-T8). Spotify's API edits no
queue (`MusicProvider.queue_edit` base: `unsupported`): «take it out», «move it up» and «empty it» each answered
the same «can be seen but not edited», and he was left with nothing to do. Each now names the act this card
declares for it — skip it when it comes up, play it now, pause — in his language; an act the card does not
declare is never offered."""
from __future__ import annotations

import pytest

from connectors import music
from connectors.music.base import MusicResult
from widgets.musica import player

QUEUE = {"items": [{"title": "Lluvia de Marzo", "artist": "Los Ficticios", "art": "", "query": "lluvia de marzo"}],
         "editable": False, "source": "spotify"}


@pytest.fixture
def read_only(monkeypatch):
    from widgets.musica import data as _d
    monkeypatch.setattr(_d, "_load_db", lambda: {})
    monkeypatch.setattr(_d, "_live_fields", lambda db: {"mode": "spotify"})
    monkeypatch.setattr(_d, "_save_view", lambda: None)
    monkeypatch.setattr(player, "queue_view", lambda live, db: QUEUE)
    monkeypatch.setattr(music, "queue_edit", lambda op, i=-1, to=-1:
                        MusicResult(ok=False, provider="spotify", action="queue_" + op, reason="unsupported"))


@pytest.mark.parametrize("lang,op,said", [
    ("es", "remove", "puedo saltarla"), ("en", "remove", "I can skip it"),
    ("es", "move", "puedo ponerte esa canción ahora"), ("en", "move", "I can play that song now"),
    ("es", "clear", "puedo pausar la música"), ("en", "clear", "I can pause the music"),
])
def test_a_read_only_queue_says_what_can_be_done_instead(read_only, monkeypatch, lang, op, said):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)          # his language, as `say` reads it
    got = player._queue_edit(op, {"query": "lluvia de marzo"})
    assert got["ok"] is False and got["reason"] == "unsupported"
    assert "Spotify" in got["message"] and said in got["message"], got


def test_what_the_card_does_not_declare_is_never_offered(read_only, monkeypatch):
    from widgets import runtime
    real = runtime.get
    monkeypatch.setattr(runtime, "get", lambda w: {**real(w), "actions": {}} if w == "musica" else real(w))
    got = player._queue_edit("remove", {"query": "lluvia de marzo"})
    assert "skip" not in got["message"] and "saltar" not in got["message"], got
