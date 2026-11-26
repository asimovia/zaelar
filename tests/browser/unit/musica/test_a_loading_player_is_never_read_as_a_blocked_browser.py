"""A page player that is still loading, or whose song's clock moves, is never read as a browser keeping it silent
(node 4.641).

Measured on a phone: a song was ordered, the hidden embed's first frame said «unstarted, muted» — it had not even
tried yet, and half a second later it said the owner refused the song. That first frame was reported as «not playing,
muted», acked, and the engine derived `audio_blocked`: «it is loaded but this browser will not let it sound» was
said over a song whose bar was moving. Now a fresh player's -1/5 frames say nothing until it moves (or until the
protocol's silence says it never did), and a clock that advances is the song playing. Disarmed (named) → red.
"""
from __future__ import annotations

import pathlib
import socket
import subprocess
import sys

import pytest

_ENGINE = pathlib.Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def _page():
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    from tests.waiting import port_listening
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=_ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port_listening(port)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.route("**/*youtube-nocookie*/**", lambda r: r.fulfill(status=200, content_type="text/html", body=""))
            page._hb_port = port
            yield page
            browser.close()
    finally:
        srv.terminate()


def _data(vid):
    return {"connected": True, "mode": "youtube", "now_playing": None,
            "yt": {"videoId": vid, "title": "Dai Dai", "paused": False, "cmd_seq": 1, "volume": 70},
            "local": {}, "playlists": [], "recent": [], "counts": {}, "top": [], "fav_current": False,
            "fav": {"id": "", "name": "Favoritos"}, "modes": {"supported": False}, "volume": {"level": 70},
            "queue": {"items": []}, "browse": {}, "view": {"kind": "home", "id": ""}, "_rev": {"epoch": "e1", "rev": 2}}


def _mount(page, vid):
    port = page._hb_port
    page.goto(f"http://127.0.0.1:{port}/widgets/musica/")
    page.set_content("<div style='width:420px;height:520px'><div id='w'></div></div>")
    page.evaluate("""async ([src, data]) => { window.__states = [];
        const mod = await import(src);
        window.__ctx = {action: () => Promise.resolve({ok: true}),
                        state: (p, o) => { window.__states.push([p, o || {}]); return Promise.resolve([]); }, running: true};
        mod.render(document.getElementById('w'), data, window.__ctx); }""",
                  [f"http://127.0.0.1:{port}/widgets/musica/widget.js", _data(vid)])


def _says(page, info):
    page.evaluate("(info) => window.dispatchEvent(new MessageEvent('message', {data: JSON.stringify("
                  "{event: 'infoDelivery', id: 'hb-musica', info})}))", info)


def _states(page):
    return page.evaluate("() => window.__states")


def test_an_unstarted_frame_of_a_fresh_player_says_nothing_and_acks_nothing(_page):
    _mount(_page, "VIDLOADING01")
    n = len(_states(_page))
    for st in (-1, 5):
        _says(_page, {"playerState": st, "muted": True, "volume": 70, "videoData": {"video_id": "VIDLOADING01"}})
    _page.wait_for_timeout(1800)                 # past the protocol's ack grace
    later = _states(_page)[n:]
    assert not [p for p, _o in later if "muted" in p or "playing" in p], f"a loading player was reported: {later}"
    assert not [o for _p, o in later if o.get("applied")], "a loading player's word acked the order"
    _says(_page, {"playerState": 1, "muted": False, "videoData": {"video_id": "VIDLOADING01"}})
    _page.wait_for_timeout(150)
    assert [p.get("playing") for p, _o in _states(_page) if "playing" in p][-1] is True


def test_a_clock_that_moves_is_the_song_playing(_page):
    _mount(_page, "VIDMOVING001")
    _says(_page, {"playerState": 1, "currentTime": 1.0})
    _says(_page, {"playerState": 2, "currentTime": 1.0})
    _page.wait_for_timeout(150)
    assert [p["playing"] for p, _o in _states(_page) if "playing" in p][-1] is False
    _says(_page, {"playerState": 2, "currentTime": 2.0})
    _page.wait_for_timeout(150)
    assert [p["playing"] for p, _o in _states(_page) if "playing" in p][-1] is True, \
        "the progress moved and the card still said it does not play"
