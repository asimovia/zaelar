# The Canales face, RENDERED (V2-952 final design, 2026-12-10): his subscriptions as ROWS (face, name, subscribers
# and videos, a «Siguiendo» pill that unfollows with an undo line), a tap opens the channel's PAGE — crumb back to
# Canales, its face and pill, its sections, a grid of videos with nothing over the picture and ONE «Guardar en…» —
# refreshed on every visit with a loader that says so. The Canales icon always shows the index. A channel's playlist
# opens as a read-only list page. The data half is tested without a browser in
# test_a_channel_page_is_read_without_an_account.py.
from __future__ import annotations

import pathlib
import socket
import subprocess
import sys
import time

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

_ENGINE = pathlib.Path(__file__).resolve().parents[4]

_GIF = bytes.fromhex("47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002020401003b")


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _data(**over):
    d = {"videoId": "", "title": "", "channel": "", "published": "", "volume": 70, "muted": True,
         "captions": False, "paused": True, "last_cmd": "", "cmd_seq": 0, "loading": False,
         "loading_query": "", "list": [], "player_error": "", "pos": -1, "adding": "", "list_filter": "",
         "list_name": "", "blocked_channels": [], "platforms": [], "platforms_at": 0, "connect_focus": None,
         "suggested": [], "suggested_at": 0, "suggested_channels": 0, "suggesting": False,
         "search_results": [], "search_query": "", "searched_at": 0, "channels": [], "history": [],
         "prefs": {}, "prefs_notes": [], "lists": [], "quality": 0, "platforms_stale": False,
         "accounts_enabled": False,
         "connector_shelf": [
             {"id": "youtube", "label": "YouTube", "state": "planned", "connected": False,
              "note": "falta registrar el cliente OAuth"},
             {"id": "vimeo", "label": "Vimeo", "state": "planned", "connected": False,
              "note": "aún no construido"}]}
    d.update(over)
    return d



_CARDS = [{"name": "José Luis Cárpatos", "id": "UCx", "handle": "@cárpatos", "avatar": "https://yt3.example/a.jpg",
           "subscribers": 77200, "videos": 10000, "resolved": True, "tried": True},
          {"name": "Canal Sin Datos", "id": "", "handle": "", "avatar": "", "subscribers": 0, "videos": 0,
           "resolved": False, "tried": False}]


def _items(now):
    return [{"id": "AAAAAAAAAA1", "kind": "video", "title": "Hace una hora", "views": 2300, "ts": now - 3600,
             "live": False, "duration": "14:56"},
            {"id": "AAAAAAAAAA2", "kind": "video", "title": "Hace dos días", "views": 15000, "ts": now - 2 * 86400,
             "live": False, "duration": "3:59"},
            {"id": "AAAAAAAAAA3", "kind": "video", "title": "Hace una semana", "views": 9000, "ts": now - 7 * 86400,
             "live": False, "duration": "1:21:18"},
            {"id": "AAAAAAAAAA4", "kind": "live", "title": "En directo ahora", "views": 120, "ts": 0,
             "live": True, "duration": ""}]


def _page_data(now, **over):
    pg = {"id": "UCx", "name": "José Luis Cárpatos", "tab": "videos",
          "tabs": ["videos", "streams", "shorts", "playlists"],
          "meta": {"title": "José Luis Cárpatos", "avatar": "https://yt3.example/a.jpg", "handle": "@cárpatos",
                   "subscribers": 77200, "videos": 10000},
          "items": _items(now), "total": 4, "has_more": True, "loaded": True, "refreshed_at": now - 60,
          "new_ids": ["AAAAAAAAAA1"], "rev": 1}
    pg.update(over)
    return {"channel_cards": _CARDS, "channel_page": pg, "channels": [{"name": c["name"]} for c in _CARDS]}


@pytest.fixture(scope="module")
def _page():
    port = _free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=_ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    from tests.waiting import port_listening
    port_listening(port)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.route("**://i.ytimg.com/**", lambda r: r.fulfill(status=200, content_type="image/gif",
                                                                  body=_GIF))
            page.route("**://www.youtube.com/**", lambda r: r.fulfill(status=200, content_type="text/html",
                                                                      body="<html></html>"))
            page._hb_url = f"http://127.0.0.1:{port}/widgets/youtube/widget.js"
            page._hb_origin = f"http://127.0.0.1:{port}/widgets/youtube/"
            yield page
            browser.close()
    finally:
        srv.terminate()


def _mount(page, data, width=900):
    """Fresh document per mount. Actions named in window.__hold stay PENDING until window.__release(),
    so a loader can be seen while its request is in flight. A channel page arrives as `open_channel` brings it: with
    its `goto_tab` order (the Canales icon itself would close it)."""
    if (data.get("channel_page") or {}).get("id"):
        data = dict(data, goto_tab={"tab": "subs", "seq": 1})
    page.goto(page._hb_origin)
    page.set_content(f"<div id='w' style='width:{width}px;height:800px'></div>")
    page.evaluate(
        """async ([src, data]) => {
             window.__calls = []; window.__hold = window.__hold || []; window.__pending = []; window.__saved = [];
             window.__release = () => { window.__pending.splice(0).forEach((f) => f({ok: true})); };
             const mod = await import(src);
             window.__mod = mod;
             window.__ctx = { action: (n, p) => { window.__calls.push([n, p || {}]);
                                if(window.__hold.includes(n)) return new Promise((r) => window.__pending.push(r));
                                return Promise.resolve({ok: true}); },
                              top: () => {}, running: true, lang: "es" };
             const w = document.getElementById('w');
             w.addEventListener('hb-yt-saveto', (e) => window.__saved.push(e.detail.videoId));
             mod.render(w, data, window.__ctx);
           }""",
        [page._hb_url, data])
    if not (data.get("channel_page") or {}).get("id"):
        page.click(".hb-yt-tab[data-tab=subs]")


def _names(page):
    return [c[0] for c in page.evaluate("window.__calls")]


def test_the_subscriptions_are_rows_with_face_counts_and_a_following_pill(_page):
    _mount(_page, {"channel_cards": _CARDS, "channels": [{"name": c["name"]} for c in _CARDS]})
    rows = _page.locator(".hb-yt-crow")
    assert rows.count() == 2
    first = rows.nth(0).inner_text()
    assert "José Luis Cárpatos" in first and "77,2" in first and "suscriptores" in first and "vídeos" in first, first
    assert rows.nth(0).locator("img.hb-yt-av").get_attribute("src") == "https://yt3.example/a.jpg"
    assert rows.nth(0).locator("img.hb-yt-av").evaluate("e => e.getBoundingClientRect().width") == 40
    assert rows.nth(1).locator(".hb-yt-av").inner_text() == "C", "no picture yet: its initial, never a hole"
    assert "Buscando datos del canal" in rows.nth(1).inner_text()
    assert rows.nth(0).locator(".hb-yt-follow.on").inner_text() == "Siguiendo"
    assert _page.locator(".hb-yt-sect").inner_text() == "Tus suscripciones · 2"
    assert _page.locator(".hb-yt-subs .hb-yt-chip").count() == 0, "no «vídeos → cola» chip replaces the queue"
    assert "sync_channels" in _names(_page), "a row without its facts asks for them"


def test_the_pill_unfollows_with_an_undo_and_a_row_opens_the_channel(_page):
    _mount(_page, {"channel_cards": _CARDS, "channels": []})
    _page.locator(".hb-yt-crow").nth(0).locator(".hb-yt-follow").click()
    assert _page.evaluate("window.__calls").count(["unfollow_channel", {"channel": "José Luis Cárpatos", "channel_id": "UCx"}]) == 1
    assert "open_channel" not in _names(_page), "the pill's tap never opens the row"
    _page.locator(".hb-yt-undob").click()
    assert ["follow_channel", {"channel": "José Luis Cárpatos", "channel_id": "UCx"}] in _page.evaluate("window.__calls")
    assert _page.locator(".hb-yt-undo").count() == 0
    _page.locator(".hb-yt-crow").nth(0).click()
    assert ["open_channel", {"channel": "José Luis Cárpatos", "channel_id": "UCx", "hl": "es"}] in _page.evaluate("window.__calls")


def test_the_canales_icon_shows_the_index_even_with_a_channel_page_stored(_page):
    now = int(time.time())
    _mount(_page, _page_data(now))
    assert _page.locator(".hb-yt-chpage").count() == 1
    _page.click(".hb-yt-tab[data-tab=subs]")
    assert _page.locator(".hb-yt-chpage").count() == 0 and _page.locator(".hb-yt-crow").count() == 2
    assert "close_channel" in _names(_page)
    # a repaint with the page still stored (the close not yet answered) keeps the index
    _page.evaluate("(d) => window.__mod.render(document.getElementById('w'), d, window.__ctx)", _page_data(now))
    assert _page.locator(".hb-yt-chpage").count() == 0
    # another channel opened (a new revision) shows its page again
    _page.evaluate("(d) => window.__mod.render(document.getElementById('w'), d, window.__ctx)", _page_data(now, rev=2))
    assert _page.locator(".hb-yt-chpage").count() == 1


def test_walking_into_a_channel_refreshes_it_ONCE_with_its_loader_up(_page):
    now = int(time.time())
    _mount(_page, _page_data(now))
    _page.wait_for_function("window.__calls.some(c => c[0] === 'refresh_channel')")
    assert _names(_page).count("refresh_channel") == 1
    _page.evaluate("(d) => window.__mod.render(document.getElementById('w'), d, window.__ctx)", _page_data(now))
    assert _names(_page).count("refresh_channel") == 1, "a repaint of the same page does not refresh again"


def test_the_channel_page_head_crumb_and_the_last_24h_and_72h(_page):
    now = int(time.time())
    _mount(_page, _page_data(now))
    assert _page.locator(".hb-yt-crumb").inner_text().strip() == "Canales"
    head = _page.locator(".hb-yt-chhead")
    assert "José Luis Cárpatos" in head.inner_text() and "77,2" in head.inner_text()
    assert head.locator(".hb-yt-av").evaluate("e => e.getBoundingClientRect().width") == 56
    assert head.locator(".hb-yt-follow.on").count() == 1, "a followed channel says Siguiendo"
    tiles = _page.locator(".hb-yt-vgrid .hb-yt-tile")
    assert tiles.nth(0).locator(".hb-yt-flag.d1").inner_text() == "24 h"
    assert tiles.nth(1).locator(".hb-yt-flag.d3").inner_text() == "72 h"
    assert tiles.nth(2).locator(".hb-yt-flag").count() == 0, "a week old is not new"
    assert tiles.nth(3).locator(".hb-yt-flag.live").count() == 1
    assert "14:56" in tiles.nth(0).inner_text()
    _page.locator(".hb-yt-crumb").click()
    assert "close_channel" in _names(_page)


def test_the_grid_has_no_button_over_a_picture_and_fits_a_phone(_page):
    now = int(time.time())
    _mount(_page, _page_data(now), width=390)
    assert _page.locator(".hb-yt-thumb button").count() == 0
    assert _page.locator(".hb-yt-radd").count() == 0
    assert _page.locator(".hb-yt-tile .hb-yt-gsave").count() == 4, "ONE «Guardar en…» per video, at the text's end"
    over = _page.evaluate("""() => { const b = document.querySelector('.hb-yt-body');
                                     return b.scrollWidth - b.clientWidth; }""")
    assert over <= 0, f"the channel page scrolls sideways by {over}px at 390"
    cols = _page.evaluate("getComputedStyle(document.querySelector('.hb-yt-vgrid')).gridTemplateColumns.split(' ').length")
    assert cols == 2, cols
    _page.locator(".hb-yt-tile .hb-yt-gsave").nth(1).click()
    assert _page.evaluate("window.__saved") == ["AAAAAAAAAA2"]
    assert "load" not in _names(_page), "saving never plays"


def test_sections_more_play_and_a_playlist_opens_read_only(_page):
    now = int(time.time())
    _mount(_page, _page_data(now))
    labels = _page.locator(".hb-yt-subtab").all_inner_texts()
    assert labels == ["Vídeos", "Directos", "Shorts", "Listas"]
    _page.locator(".hb-yt-subtab[data-section=playlists]").click()
    assert ["channel_tab", {"tab": "playlists", "hl": "es"}] in _page.evaluate("window.__calls")
    _mount(_page, _page_data(now))
    _page.locator(".hb-yt-more").click()
    assert "channel_more" in _names(_page)
    _page.locator(".hb-yt-vgrid .hb-yt-tile").nth(0).click()
    assert ["load", {"videoId": "AAAAAAAAAA1", "title": "Hace una hora"}] in _page.evaluate("window.__calls")
    assert "hb-yt-t-player" in _page.evaluate("document.querySelector('.hb-yt').className")
    _mount(_page, _page_data(now, tab="playlists", items=[{"id": "PL1", "kind": "playlist", "title": "Mi lista",
                                                         "count": 6, "thumb": ""}], has_more=False))
    assert "6 vídeos" in _page.locator(".hb-yt-vgrid").inner_text()
    _page.locator(".hb-yt-vgrid .hb-yt-tile").nth(0).click()
    assert ["channel_playlist", {"playlist": "PL1", "title": "Mi lista", "hl": "es"}] in _page.evaluate("window.__calls")
    _mount(_page, _page_data(now, playlist={"id": "PL1", "title": "Mi lista"}))
    assert _page.locator(".hb-yt-lpage .hb-yt-ltitle").inner_text() == "Mi lista"
    assert _page.locator(".hb-yt-lpage .hb-yt-grip").count() == 0, "a channel's playlist is read-only"
    assert _page.locator(".hb-yt-lpage .hb-yt-lsave").count() == 4, "each video can only be saved to one of his"
    assert _page.locator(".hb-yt-crumb").inner_text().strip() == "José Luis Cárpatos"
    _page.locator(".hb-yt-crumb").click()
    assert ["channel_playlist", {"playlist": "", "hl": "es"}] in _page.evaluate("window.__calls")


def test_an_empty_section_says_so(_page):
    now = int(time.time())
    _mount(_page, _page_data(now, items=[], has_more=False, tab="streams"))
    _page.wait_for_function("!document.querySelector('.hb-yt-chmsg .hb-yt-spin')")
    assert "no tiene nada" in _page.locator(".hb-yt-chmsg").inner_text()
