"""ONE live player per card: another video on a mounted embed is LOADED into it, never a new iframe (T3).

A new iframe has no gesture of his: on a phone it starts muted and its unmute can pause it, so the next video of a queue
did not play on its own. This renders the real card over a stubbed embed that echoes every command it receives, with the
REAL host reporter, and checks: the second video keeps the same <iframe> element and its src, and the embed receives
`loadVideoById` with the new id; what the embed says before it delivers the new video (the old one's `ended`) is
dropped; the new video's word is reported with ITS id, and its `ended` names it; a change of KIND (a stream of ours)
still rebuilds the frame. The swap is for an embed that has started once (an embed restored paused that never played is
rebuilt: `test_an_unstarted_embed_is_rebuilt_and_a_start_is_muted_first`). Disarm: `canSwap` returning false → a new
iframe (red).
"""
from __future__ import annotations

import json
import pathlib
import socket
import subprocess
import sys

import pytest

_V1, _V2 = "dQw4w9WgXcQ", "9bZkp7q19f0"
_ENGINE = pathlib.Path(__file__).resolve().parents[4]
_DATA = {"title": "Uno", "channel": "C", "volume": 70, "muted": False, "paused": False, "list": [], "player_error": "",
         "pos": -1, "search_results": [], "platforms": [], "blocked_channels": [], "lists": [], "history": [],
         "prefs": {}, "channels": [], "suggested": [], "connector_shelf": [], "cmd_seq": 1}
# The stub embed hands every command it receives back to the page, so the test reads what the player was told.
_ECHO = ("<html><script>addEventListener('message', (e) => parent.postMessage("
         "JSON.stringify({hbEcho: e.data}), '*'));</script></html>")


def _free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port


@pytest.fixture(scope="module")
def pg():
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    port = _free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=_ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    from tests.waiting import port_listening
    port_listening(port)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.route("**://i.ytimg.com/**", lambda r: r.fulfill(status=200, content_type="image/gif", body=b"GIF89a"))
            page.route("**://www.youtube.com/**", lambda r: r.fulfill(status=200, content_type="text/html", body=_ECHO))
            page.route("**/api/library/**", lambda r: r.fulfill(status=404, body=""))
            page._hb = (f"http://127.0.0.1:{port}/widgets/youtube/", f"http://127.0.0.1:{port}/widgets/youtube/widget.js")
            yield page
            browser.close()
    finally:
        srv.terminate()


def _mount(pg, data: dict):
    origin, src = pg._hb
    pg.goto(origin)
    pg.set_content("<div id='w' style='width:660px'></div>")
    pg.evaluate("""async ([src, data]) => {
        window.__calls = []; window.__posts = []; window.__cmds = [];
        addEventListener('message', (e) => { try { const m = JSON.parse(e.data);
          if (m.hbEcho) window.__cmds.push(JSON.parse(m.hbEcho)); } catch (_) {} });
        const R = await import('/frontend/app/widgets/state-reporter.js?v=1');
        const rep = window.__rep = R.stateReporter('youtube', 'youtube', {device: 'desktop:aaa', fetch: async (u, init) => {
            window.__posts.push(JSON.parse(init.body)); return {status: 200, json: async () => ({ok: true, facts: []})}; }});
        window.__ctx = {action: (n, p) => { window.__calls.push([n, p || {}]); return Promise.resolve({ok: true}); },
                        state: (p, o) => rep.report(p, o), top: () => {}, running: true};
        window.__mod = await import(src);
        window.__mod.render(document.getElementById('w'), data, window.__ctx);
      }""", [src, data])
    pg.wait_for_timeout(1200)                                  # the embed loads and takes commands (700 ms)


def _render(pg, data: dict):
    pg.evaluate("(d) => window.__mod.render(document.getElementById('w'), d, window.__ctx)", data)
    pg.wait_for_timeout(300)


def _post(pg, msg: dict):
    pg.evaluate("(m) => window.postMessage(JSON.stringify(m), '*')", msg)
    pg.wait_for_timeout(150)


def test_another_video_is_loaded_into_the_same_embed_and_its_end_names_it(pg):
    _mount(pg, {**_DATA, "videoId": _V1})
    _post(pg, {"event": "infoDelivery", "id": "hb-youtube", "info": {"playerState": 1, "videoData": {"video_id": _V1}}})
    pg.evaluate("() => { window.__f = document.querySelector('.hb-yt-frame iframe'); window.__src = window.__f.src; }")
    _render(pg, {**_DATA, "videoId": _V2, "title": "Dos", "cmd_seq": 2, "last_cmd": "next"})
    same = pg.evaluate("() => document.querySelector('.hb-yt-frame iframe') === window.__f && window.__f.src === window.__src")
    assert same, "a new video must not mount a new iframe"
    loads = [c for c in pg.evaluate("() => window.__cmds") if c.get("func") == "loadVideoById"]
    assert loads and loads[-1]["args"] == [{"videoId": _V2, "startSeconds": 0}], loads
    # the old video's last words before the embed delivers the new one: dropped — its `ended` advances nothing
    _post(pg, {"event": "onStateChange", "id": "hb-youtube", "info": 0})
    assert not [c for c in pg.evaluate("() => window.__calls") if c[0] == "ended"]
    # the new video's word reaches the door with ITS id, and its end names it
    _post(pg, {"event": "infoDelivery", "id": "hb-youtube", "info": {"playerState": 1, "videoData": {"video_id": _V2}}})
    ids = [(b.get("patch") or {}).get("playing_id") for b in pg.evaluate("() => window.__posts")]
    assert _V2 in ids, ids
    _post(pg, {"event": "onStateChange", "id": "hb-youtube", "info": 0})
    assert ["ended", {"videoId": _V2}] in pg.evaluate("() => window.__calls")


def test_a_change_of_kind_still_builds_a_new_frame(pg):
    _mount(pg, {**_DATA, "videoId": _V1})
    _render(pg, {**_DATA, "videoId": "", "src": "/api/library/stream/a.mp4", "source": "local", "cmd_seq": 2})
    assert pg.evaluate("() => !!document.querySelector('video.hb-yt-video') && !document.querySelector('.hb-yt-frame iframe')")
