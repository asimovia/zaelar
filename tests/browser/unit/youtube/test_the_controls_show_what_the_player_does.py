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

_FACES = """() => { const p = document.querySelector('.hb-yt-ctrls .hb-yt-cbtn.main'), m = document.querySelector('.hb-yt-ctrls .hb-yt-cbtn.snd');
    const h = document.querySelector('.hb-yt-unmute');
    return {play: p.getAttribute('aria-label'), wait: p.classList.contains('wait'), muted: m.classList.contains('off'),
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
    pg.click(".hb-yt-ctrls .hb-yt-cbtn.snd")
    pg.wait_for_timeout(200)
    assert pg.evaluate("() => document.querySelector('video.hb-yt-video').muted") is False
    assert pg.evaluate(_FACES)["muted"] is False
    calls = [c[0] for c in pg.evaluate("() => window.__calls")]
    assert calls[-2:] == ["play", "unmute"], calls


_ECHO = "<script>addEventListener('message', (e) => parent.postMessage('ECHO:' + e.data, '*'))</script>"
_ORB = """() => { const b = document.createElement('button'); b.id = 'orb'; b.textContent = 'orb';
    b.style.cssText = 'position:fixed;right:10px;top:10px;width:60px;height:60px'; document.body.appendChild(b); }"""


def test_only_a_tap_on_the_card_gives_the_embed_sound(browser_page):
    """voz-a-tope V6.1: the gesture unlock listened on the whole page — a tap on the orb or the mic gave the embed sound
    in that gesture, and the embed taking the device's audio cut the voice. Only a tap on the card does it now."""
    pg = browser_page
    pg.route("**://www.youtube.com/**", lambda r: r.fulfill(status=200, content_type="text/html", body=_ECHO))
    try:
        _mount(pg, {**_DATA, "videoId": _V1, "paused": False, "muted": False})
        pg.evaluate("""() => { window.__echo = []; addEventListener('message', (e) => {
            if(typeof e.data === 'string' && e.data.startsWith('ECHO:')) window.__echo.push(e.data.slice(5)); }); }""")
        pg.evaluate(_ORB)
        pg.wait_for_timeout(900)                         # the embed's `load` + its 700 ms state push arm the unlock
        # the engine's fact `audio_blocked` arms it (`Y.armUnlock`, the facts' paint): what a held-silent phone gets
        pg.evaluate("async () => { const m = await import('/widgets/youtube/js/state.js'); m.Y.armUnlock(); }")
        pg.evaluate("window.__echo = []")
        pg.click("#orb")
        pg.wait_for_timeout(250)
        assert not [m for m in pg.evaluate("window.__echo") if "unMute" in m], "a tap on the orb gave the embed sound"
        pg.click(".hb-yt-title")
        pg.wait_for_timeout(250)
        assert [m for m in pg.evaluate("window.__echo") if "unMute" in m], "a tap on the card did not give it sound"
    finally:
        pg.unroute("**://www.youtube.com/**")
