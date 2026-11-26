"""«Open this channel» with no channel named opens the one of the video on the player (node 2.269). Measured by text,
2026-11-26: the action refused («which channel?»), the model then passed his words as the name and ANOTHER channel
opened — 21 s and four calls for one tap's worth of intent. A channel he names is still the one opened."""
from __future__ import annotations

from widgets.youtube import data  # noqa: F401 — the store first: it owns the import order
from widgets.youtube import channels


def _asked(monkeypatch, payload):
    asked = []

    def unfollowed(db, name):
        asked.append(name)
        return {"ok": False, "error": "w0"}                 # stop here: which channel it looked for is the subject
    monkeypatch.setattr(channels, "_followed", lambda db, name: None)
    monkeypatch.setattr(channels, "_unfollowed", unfollowed)
    out = channels.apply("open_channel", payload, {"channel": "Some Channel", "videoId": "VID00000001"})
    return asked, out


def test_no_channel_named_is_the_playing_videos_channel(monkeypatch):
    asked, out = _asked(monkeypatch, {})
    assert asked == ["Some Channel"] and out["error"] == "w0"


def test_a_named_channel_is_the_one_opened(monkeypatch):
    assert _asked(monkeypatch, {"channel": "Another One"})[0] == ["Another One"]
