"""An ordered start begins muted; its sound comes once the player says it plays (V2-968 C6).

The class: a start with no touch of his INSIDE the embed. On a phone the embed refuses a scripted start with sound,
silently: the operator's phone loaded a video by voice into an unmuted embed and it reported `muted: false`,
`playing: false` for ever; his «play» did the same. The one start every embed allows without a tap is a muted one (a
fresh embed is built with `mute=1&autoplay=1`). So every ordered start of a player that is not playing yet — a video
loaded into the mounted embed, «play», a queue jump — posts `mute` BEFORE the start, and `unMute` only after the player
reports `playing`; an embed restored paused that never played is not loaded into but rebuilt.

Varied: the start by a new video (`loadVideoById` into an embed that played) and by «play» on a paused one, both
after a real gesture on the page (the phone's case: the page may have sound); an embed that never played gets a new
frame. Disarm: `start` posting the order unmuted (the old way) → the first command is not `mute` (red).
"""
from __future__ import annotations

from tests.browser.unit.youtube.test_a_new_video_goes_into_the_same_player import (  # noqa: F401 — the fixture
    _DATA, _V1, _V2, _mount, _post, _render, pg)


def _cmds(pg):
    return [c.get("func") for c in pg.evaluate("() => window.__cmds") if c.get("event") == "command"]


def _gesture(pg):
    pg.mouse.click(5, 5)                                      # a real gesture on the page: it may have sound now
    assert pg.evaluate("() => navigator.userActivation.hasBeenActive")


def _after(cmds: list, first: str) -> list:
    return cmds[len(cmds) - 1 - cmds[::-1].index(first):] if first in cmds else []


def test_a_new_video_in_the_mounted_embed_starts_muted_then_gets_its_sound(pg):
    _mount(pg, {**_DATA, "videoId": _V1})
    _gesture(pg)
    _post(pg, {"event": "infoDelivery", "id": "hb-youtube", "info": {"playerState": 1, "videoData": {"video_id": _V1}}})
    _post(pg, {"event": "onStateChange", "id": "hb-youtube", "info": 0})            # it ended: not playing
    pg.evaluate("() => { window.__cmds.length = 0; }")
    _render(pg, {**_DATA, "videoId": _V2, "title": "Dos", "cmd_seq": 2, "last_cmd": "load"})
    cmds = _cmds(pg)
    assert "loadVideoById" in cmds and cmds.index("mute") < cmds.index("loadVideoById"), cmds
    assert "unMute" not in cmds, f"sound before the new video plays: {cmds}"
    _post(pg, {"event": "infoDelivery", "id": "hb-youtube", "info": {"playerState": 1, "videoData": {"video_id": _V2}}})
    assert "unMute" in _after(_cmds(pg), "loadVideoById"), _cmds(pg)


def test_play_on_a_paused_player_starts_muted_then_gets_its_sound(pg):
    _mount(pg, {**_DATA, "videoId": _V1})
    _gesture(pg)
    _post(pg, {"event": "infoDelivery", "id": "hb-youtube", "info": {"playerState": 2, "videoData": {"video_id": _V1}}})
    pg.evaluate("() => { window.__cmds.length = 0; }")
    _render(pg, {**_DATA, "videoId": _V1, "cmd_seq": 2, "last_cmd": "play"})
    cmds = _cmds(pg)
    assert cmds[:2] == ["mute", "playVideo"], cmds
    _post(pg, {"event": "onStateChange", "id": "hb-youtube", "info": 1})
    assert _cmds(pg)[-1] == "unMute", _cmds(pg)


def test_an_unstarted_embed_is_rebuilt_and_a_start_is_muted_first(pg):
    _mount(pg, {**_DATA, "videoId": _V1, "paused": True})                         # restored paused: never played
    pg.evaluate("() => { window.__f = document.querySelector('.hb-yt-frame iframe'); }")
    _render(pg, {**_DATA, "videoId": _V2, "title": "Dos", "cmd_seq": 2, "last_cmd": "load"})
    f = pg.evaluate("() => { const f = document.querySelector('.hb-yt-frame iframe'); "
                    "return {same: f === window.__f, src: f.src}; }")
    assert not f["same"] and f"/embed/{_V2}?" in f["src"] and "autoplay=1" in f["src"] and "mute=1" in f["src"], f
