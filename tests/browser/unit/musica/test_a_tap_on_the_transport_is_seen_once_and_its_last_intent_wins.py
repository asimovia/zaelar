"""A tap on the music card's transport is seen at once, sent once, and its LAST intent wins (node 4.640).

Measured on a phone over a slow link: every play/pause tap reached the engine in milliseconds, but the state that moves
the page player came back seconds late. Nothing on the button moved, so he tapped play six times; the late revisions
then landed in a burst and the player walked through each of them — a «previous» and a «next» loaded the song in
between and came back. Now: the button shows the tap (`pending`, his intent on the play/pause face), a transport call
is never re-sent while one is in flight, taps made meanwhile collapse into the last intent, a call that fails or never
answers says so on the card, a revision older than one already drawn is dropped, and data landing in a burst is
applied once, as the newest. Disarmed (named) → red.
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


def _data(vid="VID00000001", rev=1, **yt):
    y = {"videoId": vid, "title": "Dai Dai", "artist": "Someone", "paused": False, "cmd_seq": rev, "art": "", "volume": 70}
    y.update(yt)
    return {"connected": True, "mode": "youtube", "now_playing": None, "yt": y, "local": {}, "playlists": [],
            "recent": [], "counts": {}, "top": [], "fav_current": False, "fav": {"id": "", "name": "Favoritos"},
            "modes": {"shuffle": False, "repeat": "off", "supported": True}, "volume": {"level": 70, "muted": False},
            "queue": {"items": [], "editable": True, "source": "youtube"}, "browse": {},
            "view": {"kind": "home", "id": ""}, "_rev": {"epoch": "e1", "rev": rev}}


def _mount(page, data, answer="hold"):
    """The real card. `answer`: "hold" = every transport call stays in flight until `window.__release(result)`."""
    port = page._hb_port
    page.goto(f"http://127.0.0.1:{port}/widgets/musica/")
    page.set_content("<div style='width:760px;height:520px;display:flex;flex-direction:column'><div id='w'></div></div>")
    page.evaluate(
        """async ([src, data, answer]) => {
             window.__calls = []; window.__holds = [];
             window.__release = (r) => { const h = window.__holds.shift(); if (h) h(r); };
             const mod = await import(src);
             window.__mod = mod;
             window.__ctrl = await import(src.replace('widget.js', 'js/controls.js'));
             window.__ctrl.tx.busy = ''; window.__ctrl.tx.want = ''; window.__ctrl.tx.err = '';
             window.__ctrl.tx.timeoutMs = 8000;
             const tx = ['pause', 'resume', 'previous', 'next'];
             window.__ctx = {action: (n, p) => { window.__calls.push(n);
                                if (!tx.includes(n)) return Promise.resolve({ok: true});
                                if (answer === 'null') return Promise.resolve(null);
                                return new Promise((res) => window.__holds.push(res)); },
                             state: () => Promise.resolve([]), running: true};
             mod.render(document.getElementById('w'), data, window.__ctx);
           }""", [f"http://127.0.0.1:{port}/widgets/musica/widget.js", data, answer])


def _tap_main(page, times=1):
    for _ in range(times):
        page.locator(".hb-mus2-cbtn.main").first.click()


def _calls(page):
    return page.evaluate("() => window.__calls.filter(n => ['pause', 'resume', 'previous', 'next'].includes(n))")


def test_six_taps_while_the_first_is_in_flight_send_one_and_show_it(_page):
    _mount(_page, _data())
    _tap_main(_page, 6)
    assert _calls(_page) == ["resume"], "a tap re-sent while its call was still on its way"
    main = _page.locator(".hb-mus2-cbtn.main").first
    assert "pending" in (main.get_attribute("class") or ""), "the tap showed nothing on the button"
    _page.evaluate("() => window.__release({ok: true})")
    _page.wait_for_timeout(50)
    # six taps from «play»: resume, pause, resume, pause, resume, pause → his last intent is pause, sent once
    assert _calls(_page) == ["resume", "pause"], _calls(_page)
    _page.evaluate("() => window.__release({ok: true})")
    _page.wait_for_timeout(50)
    assert _calls(_page) == ["resume", "pause"], "a stale toggle was replayed after the last intent"
    assert "pending" not in (_page.locator(".hb-mus2-cbtn.main").first.get_attribute("class") or "")


def test_a_last_intent_equal_to_what_is_on_its_way_sends_nothing_more(_page):
    _mount(_page, _data())
    _tap_main(_page, 3)                       # resume, pause, resume → the last intent IS the call in flight
    _page.evaluate("() => window.__release({ok: true})")
    _page.wait_for_timeout(50)
    assert _calls(_page) == ["resume"], _calls(_page)


def test_a_call_that_fails_or_never_answers_says_so_on_the_card(_page):
    _mount(_page, _data(), answer="null")
    _tap_main(_page)
    _page.wait_for_timeout(50)
    assert _page.locator(".hb-mus2-taperr").count() >= 1, "a failed call left the card silent"
    _mount(_page, _data())
    _page.evaluate("() => { window.__ctrl.tx.timeoutMs = 200; }")
    _tap_main(_page)
    _page.wait_for_timeout(400)
    assert _page.locator(".hb-mus2-taperr").count() >= 1, "a call that never answered left the card silent"
    _tap_main(_page)
    assert _calls(_page)[-1] == "resume", "after a timeout the button is free again"


def test_an_older_revision_is_dropped_and_a_burst_is_applied_once_as_its_newest(_page):
    _mount(_page, _data(rev=5))
    _page.evaluate("""() => { const host = document.querySelector('.hb-mus2-audio');
        window.__srcs = []; new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => {
          if (n.tagName === 'IFRAME') window.__srcs.push(n.src); }))).observe(host, {childList: true}); }""")
    _page.wait_for_timeout(300)
    _page.evaluate("(d) => window.__mod.render(document.getElementById('w'), d, window.__ctx)",
                   _data(vid="VIDOLDER0001", rev=4))
    _page.wait_for_timeout(400)
    assert _page.evaluate("() => window.__srcs") == [], "an older revision loaded its song over the newer one"
    for vid, rev in (("VIDPREVIOUS1", 6), ("VIDNEXTSONG1", 7)):
        _page.evaluate("(d) => window.__mod.render(document.getElementById('w'), d, window.__ctx)", _data(vid=vid, rev=rev))
    _page.wait_for_timeout(500)
    srcs = _page.evaluate("() => window.__srcs")
    assert len(srcs) == 1 and "VIDNEXTSONG1" in srcs[0], f"the burst walked through every step: {srcs}"
