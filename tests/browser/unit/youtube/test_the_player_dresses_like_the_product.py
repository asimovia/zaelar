# V2-636 — the video widget dresses like the product: a defined tab BAND (since 2026-09-29 the house bar:
# no brand of its own, the accent chip, sources + plug flush right, no frame inside the window), title and
# date sharing ONE line, icon controls
# in a bar that is pinned and VISIBLE at any card size (the operator grew the card with the mouse and the
# buttons were clipped under its bottom edge), and the voice hint only over an empty player. None of this
# is testable from source — every case renders the real widget.js, and the clipping case mounts it inside
# the REAL card structure (.hb-win > .hb-scroll > root, rules copied verbatim — the V2-608 fixture lesson:
# a harness whose DOM differs from the product's measures a different product).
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
         "accounts_enabled": False, "connector_shelf": [], "blocked_videos": [], "blocked_notice": {},
         "pick_explicit": False, "last_query": ""}
    d.update(over)
    return d


_VID = _data(videoId="dQw4w9WgXcQ", title="Un vídeo con un título francamente largo para forzar la elipsis",
             channel="Canal Real", published="2026-01-05", paused=True)


# The card chrome around the widget, copied VERBATIM from frontend/app/widgets/desktop.js: the card is a
# flex column, .hb-scroll is its only scroller, and the widget root is .hb-scroll's direct child (render
# overwrites the .hb-body div's className).
_CARD_CSS = """
  .hb-win{position:fixed;left:20px;top:20px;display:flex;flex-direction:column;
          padding:30px 16px 16px;overflow:hidden;box-sizing:border-box;background:#fff}
  .hb-scroll{flex:1 1 auto;min-height:0;overflow:auto;padding:16px}
"""


@pytest.fixture(scope="module")
def _page():
    port = _free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=_ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.1)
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


# The house stylesheet both shells load: the bar's grid (V2-882) lives there, not in the widget.
_KIT = "<link rel='stylesheet' href='/frontend/app/core/components.css'>"


def _mount(page, data, *, card_w=660, card_h=0):
    """Fresh document per mount; card_h > 0 mounts inside the real card chrome at that fixed size."""
    page.goto(page._hb_origin)
    if card_h:
        page.set_content(
            f"{_KIT}<style>{_CARD_CSS}</style>"
            f"<div class='hb-win' style='width:{card_w}px;height:{card_h}px'>"
            f"<div class='hb-scroll'><div id='w'></div></div></div>")
    else:
        page.set_content(f"{_KIT}<div id='w' style='width:{card_w}px'></div>")
    page.evaluate(
        """async ([src, data]) => {
             window.__calls = [];
             const mod = await import(src);
             window.__mod = mod; window.__data = data;
             window.__ctx = { action: (n, p) => { window.__calls.push([n, p || {}]);
                                                  return Promise.resolve({ok: true}); },
                              top: () => {}, running: true };
             mod.render(document.getElementById('w'), data, window.__ctx);
           }""",
        [page._hb_url, data])


def _remount(page, data):
    page.evaluate("(d) => window.__mod.render(document.getElementById('w'), d, window.__ctx)", data)


# ── the tab band ─────────────────────────────────────────────────────────────────────────────────────────

def test_the_bar_has_no_brand_of_its_own_and_the_active_tab_is_the_house_chip(_page):
    """2026-09-29: the window header already says «YouTube» with its mark, so the red mark that led the
    strip is gone; the lit tab is the product-wide accent chip (V2-690), not an inverted pill."""
    _mount(_page, _VID)
    assert _page.locator(".hb-yt-brand").count() == 0, "the brand is the window's, never said twice"
    assert _page.locator(".hb-yt-tab.on").count() == 0, "the player is a page, not a destination: nothing lit"
    _page.evaluate("() => document.getElementById('w')._hbYtSelectTab('cola')")
    assert _page.locator(".hb-yt-tab.on").count() == 1
    # V2-952 final design: the lit destination is ink on the soft ground with an ACCENT line under its icon
    line = _page.evaluate("getComputedStyle(document.querySelector('.hb-yt-tab.on'), '::after').height")
    assert line == "2px", "selection wears the accent line"
    off = _page.evaluate(
        "getComputedStyle(document.querySelector('.hb-yt-tab:not(.on)')).backgroundColor")
    assert off in ("rgba(0, 0, 0, 0)", "transparent"), "inactive tabs stay quiet — one chip is lit"
    band = _page.evaluate(
        "getComputedStyle(document.querySelector('.hb-yt-nav')).borderBottomWidth")
    assert band == "1px", "the strip is a DEFINED horizontal band, separated from the content below"


def test_the_sources_and_the_plug_are_pinned_to_the_RIGHT_edge(_page):
    """The header standard: tabs left, then the source icons and the plug — the SAME plug every connector
    widget wears — on the right. V2-885 (operator, 2026-11-11): the SEARCH closes the bar at the right edge,
    with ~30 px between it and the connector icons."""
    _mount(_page, {**_VID, "accounts_enabled": True,
                   "platforms": [{"id": "youtube", "label": "YouTube", "connected": False}]}, card_w=900)
    geo = _page.evaluate(
        """() => { const r = (s) => document.querySelector(s).getBoundingClientRect();
                   return {nav: r('.hb-yt-nav'), plug: r('.hb-yt-plug'), icon: r('.hb-yt-picon'),
                           tabs: r('.hb-yt-tab:last-child'), find: r('.hb-yt-find')}; }""")   # the last tab: the lead box fills its column
    assert geo["nav"]["right"] - geo["find"]["right"] <= 16, "the search closes the bar at its right edge"
    assert 28 <= geo["find"]["left"] - geo["plug"]["right"] <= 36, "~30 px between the plug and the search"
    assert 0 <= geo["plug"]["left"] - geo["icon"]["right"] <= 12, "the source icon sits right beside the plug"
    assert geo["icon"]["left"] > geo["tabs"]["right"] + 40, "…with the free space BETWEEN tabs and sources"
    assert _page.locator(".hb-yt-plug svg").count() == 1
    assert _page.locator(".hb-yt-plug").inner_text().strip() == "", "an icon, no word and no emoji"


def test_the_widget_draws_no_frame_inside_the_window(_page):
    """«un marco que tiene la ventana y dentro otro espacio como de premarco» — the root paints nothing
    and takes the host's inset away, so the bar is flush with the window's edges."""
    _mount(_page, _VID, card_w=700, card_h=500)
    st = _page.evaluate(
        """() => { const r = getComputedStyle(document.querySelector('.hb-yt'));
                   const sc = getComputedStyle(document.querySelector('.hb-scroll'));
                   return [r.borderTopWidth, r.borderTopLeftRadius, r.paddingTop, r.backgroundColor,
                           sc.paddingTop, sc.paddingLeft]; }""")
    assert st[:3] == ["0px", "0px", "0px"], st
    assert st[3] in ("rgba(0, 0, 0, 0)", "transparent"), st
    assert st[4:] == ["0px", "0px"], "the host's inset is switched off for this card"
    geo = _page.evaluate(
        """() => { const s = document.querySelector('.hb-scroll').getBoundingClientRect();
                   const n = document.querySelector('.hb-yt-nav').getBoundingClientRect();
                   const f = document.querySelector('.hb-yt-frame').getBoundingClientRect();
                   return {s, n, f}; }""")
    assert abs(geo["n"]["left"] - geo["s"]["left"]) < 1 and abs(geo["n"]["top"] - geo["s"]["top"]) < 1
    assert abs(geo["f"]["width"] - geo["s"]["width"]) < 1, "the video runs edge to edge"


def test_the_destinations_are_icons_named_beside_only_where_there_is_room(_page):
    """V2-952: an icon each (no ASCII glyphs), its name in aria-label always and beside it only from 600px of card."""
    _mount(_page, _VID)
    labels = _page.eval_on_selector_all(".hb-yt-tab", "els => els.map(e => e.getAttribute('aria-label'))")
    assert labels[:3] == ["Inicio", "Canales", "Listas"] and labels[3].startswith("Cola"), labels
    assert _page.locator(".hb-yt-tab svg").count() == 4
    assert _page.locator(".hb-yt-tab").all_inner_texts() == ["Inicio", "Canales", "Listas", "Cola"], "660px: the names show"
    _mount(_page, _VID, card_w=560)
    assert [t.strip() for t in _page.locator(".hb-yt-tab").all_inner_texts()] == ["", "", "", ""], "560px: icons only"


# ── one header line ──────────────────────────────────────────────────────────────────────────────────────

def test_the_title_sits_over_one_channel_row_with_a_32px_follow_pill(_page):
    """V2-952 final design: the title (two lines at most), then ONE row — the channel's face, its name, Seguir."""
    _mount(_page, _VID)
    assert _page.locator(".hb-yt-tline").is_visible()
    g = _page.evaluate(
        """() => { const r = s => document.querySelector(s).getBoundingClientRect();
                   const lh = parseFloat(getComputedStyle(document.querySelector('.hb-yt-title')).lineHeight);
                   return {t: r('.hb-yt-title'), m: r('.hb-yt-meta'), f: r('.hb-yt-follow'), a: r('.hb-yt-wface'), lh,
                           pill: getComputedStyle(document.querySelector('.hb-yt-follow'), '::before').height}; }""")
    assert g["m"]["top"] >= g["t"]["bottom"] - 1 and g["t"]["height"] <= 2 * g["lh"] + 1, g
    assert abs(g["a"]["top"] + g["a"]["height"] / 2 - (g["f"]["top"] + g["f"]["height"] / 2)) < 3, "one row"
    assert g["pill"] == "32px", g
    assert "Canal Real" in _page.locator(".hb-yt-meta").inner_text()


# ── icon controls ────────────────────────────────────────────────────────────────────────────────────────

def test_the_controls_are_icon_buttons_and_the_main_toggle_follows_the_player(_page):
    _mount(_page, _VID)
    btns = _page.locator(".hb-yt-ctrls .hb-yt-cbtn")
    assert btns.count() == 5                      # prev · play/pause · next · sound · full screen (V2-952)
    assert _page.locator(".hb-yt-ctrls .hb-yt-cbtn svg").count() == 5
    assert _page.locator(".hb-yt-ctrls").inner_text().strip() == "—", \
        "no button carries prose — the only text in the bar is the volume readout (— while muted)"
    _remount(_page, _data(**{**_VID, "muted": False}))
    assert _page.locator(".hb-yt-ctrls").inner_text().strip() == "—", "the order is not the player's sound (INI-042 #53)"
    _page.evaluate("() => window.postMessage(JSON.stringify({event: 'infoDelivery', id: 'hb-youtube', info: {muted: false, volume: 70}}), '*')")
    _page.wait_for_timeout(150)
    assert _page.locator(".hb-yt-ctrls").inner_text().strip() == "70%"
    main = _page.locator(".hb-yt-cbtn.main")
    assert main.get_attribute("aria-label") == "Play"   # paused → the face says what a click will DO
    main.click()
    assert _page.evaluate("window.__calls.pop()") == ["play", {}]
    _remount(_page, _data(**{**_VID, "paused": False}))
    assert main.get_attribute("aria-label") == "Play", "ordered to play, the player has not said it plays"
    _page.evaluate("() => window.postMessage(JSON.stringify({event: 'onStateChange', id: 'hb-youtube', info: 1}), '*')")
    _page.wait_for_timeout(150)
    assert main.get_attribute("aria-label") == "Pausa"
    main.click()
    assert _page.evaluate("window.__calls.pop()") == ["pause", {}]


def test_the_voice_hint_only_teaches_over_an_empty_player(_page):
    _mount(_page, _VID)
    assert not _page.locator(".hb-yt-hint").is_visible(), "beside a filled bar the hint is noise"
    _mount(_page, _data())
    _page.evaluate("() => document.getElementById('w')._hbYtSelectTab('player')")     # empty store opens on Inicio; the hint lives on the player
    assert _page.locator(".hb-yt-hint").is_visible()


# ── the clipping bug: the bar stays visible at ANY card size ─────────────────────────────────────────────

def test_grown_card_keeps_the_control_bar_visible_and_the_video_fills_the_rest(_page):
    _mount(_page, _VID, card_w=900, card_h=620)
    geo = _page.evaluate(
        """() => { const card = document.querySelector('.hb-win').getBoundingClientRect();
                   const bar = document.querySelector('.hb-yt-ctrls').getBoundingClientRect();
                   const frame = document.querySelector('.hb-yt-frame').getBoundingClientRect();
                   const sc = document.querySelector('.hb-scroll');
                   return {card, bar, frame, overflow: getComputedStyle(sc).overflowY}; }""")
    assert geo["bar"]["bottom"] <= geo["card"]["bottom"] + 1, \
        "the operator grew the app and the buttons were clipped under its edge — never again"
    assert geo["bar"]["height"] > 0
    assert geo["frame"]["height"] <= geo["frame"]["width"] * 9 / 16 + 1 and geo["frame"]["height"] > 300, \
        "the video is 16:9 at most, capped to the card so the controls stay in it (V2-952)"
    assert geo["overflow"] == "hidden", "the player tab fills; it does not scroll its bar out of view"


def test_a_small_card_still_shows_the_whole_bar(_page):
    _mount(_page, _VID, card_w=420, card_h=360)
    geo = _page.evaluate(
        """() => { const card = document.querySelector('.hb-win').getBoundingClientRect();
                   const bar = document.querySelector('.hb-yt-ctrls').getBoundingClientRect();
                   return {card, bar}; }""")
    assert geo["bar"]["bottom"] <= geo["card"]["bottom"] + 1
    assert geo["bar"]["top"] >= geo["card"]["top"]


def test_other_tabs_keep_their_scroll(_page):
    rows = [{"videoId": "AAAAAAAAAA%d" % i, "title": "V%d" % i, "channel": "C", "url": "",
             "thumb": ""} for i in range(1, 30)]
    _mount(_page, _data(**{**_VID, "list": rows}), card_w=520, card_h=380)
    _page.click(".hb-yt-down")                         # a narrow watch page's bar is ⌄ and the search (V2-952)
    _page.click(".hb-yt-tab[data-tab=cola]")
    st = _page.evaluate(
        """() => { const b = document.querySelector('.hb-yt-body');
                   return [getComputedStyle(b).overflowY, b.scrollHeight > b.clientHeight]; }""")
    assert st == ["auto", True], "the fill rule is the PLAYER tab's; a long queue must still scroll"


# ── the playing row is pinned and tinted (V2-952 T7: the tint is the accent, red is the progress only) ─────────

def test_the_playing_row_is_pinned_and_tinted(_page):
    rows = [{"videoId": "dQw4w9WgXcQ", "title": "Sonando", "channel": "C", "url": "", "thumb": ""},
            {"videoId": "AAAAAAAAAA2", "title": "Siguiente", "channel": "C", "url": "", "thumb": ""}]
    _mount(_page, _data(**{**_VID, "list": rows, "pos": 0}))
    _page.click(".hb-yt-tab[data-tab=cola]")
    now = _page.evaluate("""() => { const r = document.querySelector('.hb-yt-list .hb-yt-mrow');
        return [r.classList.contains('now'), getComputedStyle(r).backgroundColor, r.innerText]; }""")
    assert now[0] and now[1] not in ("rgba(0, 0, 0, 0)", "transparent") and "Sonando" in now[2], now
