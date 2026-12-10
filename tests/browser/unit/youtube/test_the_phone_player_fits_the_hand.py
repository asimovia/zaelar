# V2-876 P-24 + V2-877 #6 — the video card on the phone, measured at 393x852 inside the phone shell's scroller. The audit
# (TMP/phone-audit 7a) found the Home tab a dead end («No video loaded» over a video that was playing), the tabs in a
# sideways scroller cut at «Subscriptio…», the player stretched to fill instead of 16:9, controls under 44 pt, the
# «blocked by its owner» notice amber-on-amber, and the embed's own «Watch on YouTube» in another language. The last
# test pins the desktop card's geometry: the phone rules live under `.zm-scroll` and must not move it.
from __future__ import annotations

import pathlib
import socket
import subprocess
import sys

import pytest
from tests.waiting import port_listening

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

from tests.browser.unit.youtube.test_the_player_wears_tabs_and_a_dashboard import _RESULTS, _data

_ENGINE = pathlib.Path(__file__).resolve().parents[4]
_GIF = bytes.fromhex("47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002020401003b")
_SHELL = """<meta name='viewport' content='width=device-width,initial-scale=1'>
<style>body{margin:0;background:#1b1f27}.zm-card{position:absolute;inset:0;bottom:110px;display:flex;flex-direction:column}
.zm-head{height:48px;flex:0 0 auto}.zm-scroll{flex:1 1 auto;min-height:0;overflow:auto;display:flex;flex-direction:column}
.zm-scroll > *{padding:12px 12px 40px;margin-block:0;min-height:100%;box-sizing:border-box}</style>
<div class='zm-card'><div class='zm-head'></div><div class='zm-scroll'><div id='w'></div></div></div>"""
_TITLE = "Golden Gate Bridge: The Structure that Defined an Era | FD Engineering"


def _playing(**over):
    d = _data(videoId="GGGGGGGGGG1", title=_TITLE, channel="Free Documentary", paused=False, muted=False,
              search_results=_RESULTS, search_query="golden gate",
              blocked_notice={"kind": "swapped", "from": "Colossal Construction of the Golden Gate Bridge",
                              "to": _TITLE, "code": "150"})
    d.update(over)
    return d


@pytest.fixture(scope="module")
def _browser():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=_ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port_listening(port)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            b._hb_port = port
            yield b
            b.close()
    finally:
        srv.terminate()


def _open(browser, phone=True):
    ctx = browser.new_context(viewport={"width": 393, "height": 852} if phone else {"width": 1000, "height": 900},
                              has_touch=phone, is_mobile=phone)
    page = ctx.new_page()
    page.route("**://i.ytimg.com/**", lambda r: r.fulfill(status=200, content_type="image/gif", body=_GIF))
    page.route("**://www.youtube.com/**", lambda r: r.fulfill(status=200, content_type="text/html", body="<html></html>"))
    page._hb_port = browser._hb_port
    return page


def _mount(page, data, desk=False):
    port = page._hb_port
    page.goto(f"http://127.0.0.1:{port}/widgets/youtube/")
    kit = "<link rel='stylesheet' href='/frontend/app/core/components.css'>"   # the house bar's grid (V2-882), as both shells
    page.set_content(kit + ("<div id='w' style='width:660px;height:600px'></div>" if desk else _SHELL))
    page.evaluate(
        """async ([src, data]) => {
             window.__calls = [];
             const mod = await import(src);
             // the host's i18n door: a key reads back as itself, so the test sees WHICH key each label used
             window.__ctx = {action: (n, p) => { window.__calls.push([n, p || {}]); return Promise.resolve({ok: true}); },
                             top: () => {}, running: true, lang: 'en',
                             t: (k) => k === 'widgets.youtube.tab_subs_short' ? 'Channels' : k};
             mod.render(document.getElementById('w'), data, window.__ctx);
           }""", [f"http://127.0.0.1:{port}/widgets/youtube/widget.js", data])


@pytest.fixture()
def phone(_browser):
    page = _open(_browser)
    yield page
    page.context.close()


def test_the_sections_are_four_44_point_icons_that_fit_and_the_watch_page_has_its_way_back(phone):
    """V2-952 final design (2026-12-10): Inicio · Canales · Listas · Cola as 44pt ICONS in ONE row that fits at 393px —
    nothing scrolls sideways, no ⋯ — the 🔍 at its right. The player is not a destination: on its page the bar is ⌄
    (back to the section he came from) and the search."""
    _mount(phone, _playing(search_results=[], search_query=""))   # a live search turns the bar into its field
    phone.evaluate("() => document.getElementById('w')._hbYtSelectTab('inicio')")
    geo = phone.evaluate("""() => { const s = document.querySelector('.hb-yt-tabs'), n = document.querySelector('.hb-yt-nav');
        const vis = (e) => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
        const tabs = [...document.querySelectorAll('.hb-yt-tab')].filter(vis).map(t => { const r = t.getBoundingClientRect();
            return {id: t.dataset.tab, h: r.height, w: r.width, top: r.top, right: r.right, label: t.getAttribute('aria-label'),
                    icon: !!t.querySelector('svg'), text: t.innerText.replace(/[0-9]/g, '').trim()}; });
        const f = document.querySelector('.hb-yt-find').getBoundingClientRect();
        return {sideways: s.scrollWidth > s.clientWidth + 1 || n.scrollWidth > n.clientWidth + 1, tabs, navRight: n.getBoundingClientRect().right,
                find: {h: f.height, top: f.top, right: f.right}, more: vis(document.querySelector('.hb-bar-more')),
                plug: vis(document.querySelector('.hb-yt-plug'))}; }""")
    assert not geo["sideways"], "the bar fits: nothing scrolls sideways"
    assert [t["id"] for t in geo["tabs"]] == ["inicio", "subs", "listas", "cola"], geo["tabs"]
    assert all(t["h"] >= 44 and t["w"] >= 44 and t["icon"] and t["label"] and not t["text"]
               and abs(t["top"] - geo["find"]["top"]) < 8 for t in geo["tabs"]), geo
    assert geo["find"]["h"] >= 44 and geo["find"]["right"] <= geo["navRight"] + 1 and not geo["more"], geo
    assert not geo["plug"], "the connector is not a phone control (rule 5)"
    phone.tap(".hb-yt-tab[data-tab=cola]")
    phone.tap(".hb-yt-mini .hb-yt-minfo")
    assert "hb-yt-t-player" in phone.get_attribute(".hb-yt", "class")
    bar = phone.evaluate("""() => [...document.querySelectorAll('.hb-yt-nav button')].filter(b => b.getClientRects().length
        && getComputedStyle(b).visibility !== 'hidden' && getComputedStyle(b.parentNode).visibility !== 'hidden').map(b => b.className.split(' ')[0])""")
    assert bar == ["hb-yt-down", "hb-yt-find"], bar
    phone.tap(".hb-yt-down")
    assert "hb-yt-t-cola" in phone.get_attribute(".hb-yt", "class"), "⌄ goes back to where he was"


def test_one_inset_the_stage_is_flush_and_the_actions_fit_in_one_row(phone):
    """V2-952: the deck's padding is not added to the body's — the body owns the 16px side inset, the stage bleeds to
    the card's edges right under the bar, and the six action icons fit one row at 393px."""
    _mount(phone, _playing(blocked_notice={}))
    g = phone.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect();
        const row = document.querySelector('.hb-yt-wchips'), acts = [...row.querySelectorAll('.hb-yt-wchip')].map(b => b.getBoundingClientRect());
        return {root: r('.hb-yt'), nav: r('.hb-yt-nav'), stage: r('.hb-yt-stage'), title: r('.hb-yt-title'),
                bg: getComputedStyle(document.querySelector('.hb-yt-stage')).backgroundColor,
                n: acts.length, oneRow: acts.every(a => Math.abs(a.top - acts[0].top) < 2), fits: row.scrollWidth <= row.clientWidth + 1,
                small: acts.filter(a => a.width < 44 || a.height < 44).length,
                labels: [...row.querySelectorAll('.hb-yt-wchip')].map(b => b.getAttribute('aria-label'))}; }""")
    assert g["stage"]["left"] == g["root"]["left"] and g["stage"]["width"] == g["root"]["width"], g
    assert abs(g["stage"]["top"] - g["nav"]["bottom"]) < 1 and g["bg"] == "rgb(0, 0, 0)", g
    assert abs(g["title"]["left"] - g["root"]["left"] - 16) < 1, "ONE inset: 16px, not the deck's 12 plus the body's 16"
    assert g["n"] == 6 and g["oneRow"] and g["fits"] and g["small"] == 0 and all(g["labels"]), g


def test_home_is_reachable_and_shows_what_plays(phone):
    _mount(phone, _playing(search_results=[], search_query=""))
    phone.tap(".hb-yt-down")
    assert "hb-yt-t-inicio" in phone.get_attribute(".hb-yt", "class")
    assert "No hay ningún vídeo" not in phone.inner_text(".hb-yt-home"), "never «No video loaded» over a video that is loaded"
    # V2-885: what plays is the mini-player at the foot, not a tile in Home
    assert phone.is_visible(".hb-yt-mini") and "Golden Gate" in phone.inner_text(".hb-yt-mini")
    phone.tap(".hb-yt-mini .hb-yt-minfo")
    assert "hb-yt-t-player" in phone.get_attribute(".hb-yt", "class"), "and the way back to the player is one tap"


def test_the_player_is_16_9_with_44_point_controls(phone):
    _mount(phone, _playing())
    geo = phone.evaluate("""() => { const f = document.querySelector('.hb-yt-frame').getBoundingClientRect();
        const shown = [...document.querySelectorAll('.hb-yt-ctrls button')].filter(b => b.getClientRects().length);
        const small = shown.filter(b => { const r = b.getBoundingClientRect(); return r.width < 44 || r.height < 44; }).length;
        return {ar: f.width / f.height, small, n: shown.length,
                home: document.querySelector('.hb-yt-down').getBoundingClientRect().top}; }""")
    assert abs(geo["ar"] - 16 / 9) < 0.02, geo
    assert geo["small"] == 0 and geo["n"] == 5, \
        "prev · play/pause · next · sound · full screen (where the page can): vol−/vol+/% are the wide card's"
    assert 0 <= geo["home"] < 200, "«back to the catalog» — the ⌄ — is on screen above the video"


def test_the_notice_is_legible_and_only_for_the_video_it_swapped_to(phone):
    _mount(phone, _playing())
    c = phone.evaluate("""() => [getComputedStyle(document.querySelector('.hb-yt-blockmsg')).color,
                                 getComputedStyle(document.querySelector('.hb-yt-title')).color]""")
    assert c[0] == c[1], f"the notice reads in the card's ink, not amber on amber: {c}"
    assert phone.is_visible(".hb-yt-blockmsg")
    _mount(phone, _playing(title="Golden Gate timelapse 4K", videoId="TTTTTTTTTT1"))
    assert not phone.is_visible(".hb-yt-blockmsg"), "another video plays now: the swap happened to nothing on screen"


def test_the_embed_speaks_the_cards_language(phone):
    _mount(phone, _playing())
    assert "hl=en" in phone.get_attribute(".hb-yt-frame iframe", "src")


# Desktop: geometry of the card at 660x600 on the player tab with no notice. Re-measured 2026-12-10 for the V2-952 final
# design: the bar is the four 40px icons (57 px tall), the stage sits flush under it — the video 16:9 of the card's
# width (371 px; it used to stretch to fill), the seek bar, the controls with their 48px red play — and the title,
# the actions and «A continuación» scroll under it.
_DESK = {".hb-yt-nav": [8, 8, 660, 57], ".hb-yt-frame": [8, 65, 660, 371], ".hb-yt-ctrls": [8, 456, 660, 64]}


def test_the_desktop_card_is_unchanged(_browser):
    page = _open(_browser, phone=False)
    _mount(page, _playing(blocked_notice={}), desk=True)
    got = page.evaluate("""(sels) => Object.fromEntries(sels.map(s => { const r = document.querySelector(s).getBoundingClientRect();
        return [s, [r.left, r.top, r.width, r.height].map(Math.round)]; }))""", list(_DESK))
    page.context.close()
    assert got == _DESK
    assert abs(got[".hb-yt-frame"][2] / got[".hb-yt-frame"][3] - 16 / 9) < 0.01 and \
        got[".hb-yt-ctrls"][1] + got[".hb-yt-ctrls"][3] <= 8 + 600, "a 16:9 video, its controls in the card"
