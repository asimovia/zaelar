"""The video card's controls say what the PLAYER does, never what was ordered (INI-042 #53).

Measured on a phone (2026-11-24): «play» ordered, the embed held its start back — the card showed «pause», progress 0
and a live speaker over a silent, still video, and his taps only told the store. Now the faces read the player's own
events (`onStateChange`, `infoDelivery`, our <video>'s events): ▶ until it plays (⏸ while it plays or loads), the
speaker crossed while it is silent, the volume it says, the one-tap «sound» while a wanted sound is silent; and a tap
moves the player IN the gesture. Driven on the real card with the embed's own postMessage stream and our <video>.
Disarm: the faces read the order again (`playingNow` → the order) → red.
"""
from __future__ import annotations

from tests.browser.unit.youtube.test_the_player_reports_what_it_plays import (  # noqa: F401 — the module's fixture
    _DATA, _V1, _mount, _post, browser_page)

_FACES = """() => { const b = [...document.querySelectorAll('.hb-yt-ctrls .hb-yt-cbtn')];
    const h = document.querySelector('.hb-yt-unmute');
    return {play: b[1].title, wait: b[1].classList.contains('wait'), muted: b[5].classList.contains('off'),
            vol: document.querySelector('.hb-yt-vol').textContent, hint: h ? h.style.display : 'none'}; }"""


def _state(pg, n: int):
    _post(pg, {"event": "onStateChange", "id": "hb-youtube", "info": n})


def test_the_faces_follow_the_player_never_the_order(browser_page):
    pg = browser_page
    _mount(pg, {**_DATA, "videoId": _V1, "paused": False, "muted": False})       # ordered: play, with sound
    f = pg.evaluate(_FACES)
    assert (f["play"], f["muted"], f["hint"]) == ("Play", True, "flex"), f"the order painted as the player's word: {f}"
    _state(pg, 3)
    f = pg.evaluate(_FACES)
    assert f["play"] == "Pausa" and f["wait"], f
    _state(pg, 1)
    _post(pg, {"event": "infoDelivery", "id": "hb-youtube", "info": {"muted": False, "volume": 64}})
    f = pg.evaluate(_FACES)
    assert (f["play"], f["wait"], f["muted"], f["vol"], f["hint"]) == ("Pausa", False, False, "64%", "none"), f
    _state(pg, 2)
    assert pg.evaluate(_FACES)["play"] == "Play"
    _state(pg, 1)
    _post(pg, {"event": "onError", "id": "hb-youtube", "info": 150})
    assert pg.evaluate(_FACES)["play"] == "Play", "a refused video still showed «pause»"


def test_his_own_mute_is_crossed_without_the_hint(browser_page):
    pg = browser_page
    _mount(pg, {**_DATA, "videoId": _V1, "muted": True})
    _post(pg, {"event": "infoDelivery", "id": "hb-youtube", "info": {"playerState": 1, "muted": True, "volume": 70}})
    f = pg.evaluate(_FACES)
    assert (f["play"], f["muted"], f["vol"], f["hint"]) == ("Pausa", True, "—", "none"), f


def test_a_tap_moves_the_player_in_the_gesture(browser_page):
    pg = browser_page
    _mount(pg, {**_DATA, "videoId": "", "src": "/api/library/stream/a.mp4", "source": "local", "paused": True})
    pg.evaluate("""() => { window.__played = 0;
        HTMLMediaElement.prototype.play = function(){ window.__played++; return Promise.resolve(); };
        const v = document.querySelector('video.hb-yt-video'); v.muted = true; }""")
    pg.wait_for_timeout(200)
    assert pg.evaluate(_FACES)["muted"] is True, "the <video>'s own silence is not on the speaker"
    pg.click(".hb-yt-ctrls .hb-yt-cbtn.main")
    assert pg.evaluate("() => window.__played") == 1, "the tap only told the store"
    pg.locator(".hb-yt-ctrls .hb-yt-cbtn").nth(5).click()
    pg.wait_for_timeout(200)
    assert pg.evaluate("() => document.querySelector('video.hb-yt-video').muted") is False
    assert pg.evaluate(_FACES)["muted"] is False
    calls = [c[0] for c in pg.evaluate("() => window.__calls")]
    assert calls[-2:] == ["play", "unmute"], calls
