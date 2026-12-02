"""The video player shows ONE progress bar and one set of controls (2026-12-02).

His screenshots: the YouTube embed drew its own bar, play button, captions and settings over the video, and the card
drew its seek bar and buttons under it — two bars and two play buttons at once, in the small card and maximized; a
library file did the same with the browser's native bar. Now the card's are the only ones: the embed is built with
`controls=0` (its keyboard and annotations off too), our <video> without its native bar, and the seek bar and the
buttons stay under the video in every full screen — the maximized card and the stage's own. Where a page cannot put
an element in full screen (an iPhone) the player keeps ITS controls and the card's seek bar goes instead: one bar
either way. Rendered: what an iframe is built with, what is displayed and what a click asks of the page only exist
once the widget has painted. The reused harness is the three-sources test's.
"""
from __future__ import annotations

import pytest

from tests.browser.unit.youtube.test_the_player_mounts_a_video_for_local_sources import (   # noqa: F401 — the fixture
    _LOCAL_B, _data, _local, _mount, _page, _remount)

_SHOWN = """() => { const vis = s => { const e = document.querySelector(s); return !!e && getComputedStyle(e).display !== 'none'; };
  const f = document.querySelector('.hb-yt-frame iframe'), v = document.querySelector('.hb-yt-video');
  return {src: f ? f.src : '', native: v ? v.controls : null, seek: vis('.hb-yt-seek'), ctrls: vis('.hb-yt-ctrls'),
          bars: (v && v.controls ? 1 : 0) + (f && !/[?&]controls=0/.test(f.src) ? 1 : 0) + (vis('.hb-yt-seek') ? 1 : 0)}; }"""
_NO_ELEMENT_FULLSCREEN = """() => { Object.defineProperty(document, 'fullscreenEnabled', {get: () => false, configurable: true});
  Object.defineProperty(document, 'webkitFullscreenEnabled', {get: () => false, configurable: true}); }"""


def _embed(**over):
    return _data(**{"videoId": "abcdefghijk", "title": "W_a video", "paused": False, **over})


def test_the_embed_is_built_without_its_own_controls_and_ours_are_shown(_page):
    _mount(_page, _embed())
    seen = _page.evaluate(_SHOWN)
    for param in ("controls=0", "disablekb=1", "iv_load_policy=3", "rel=0", "playsinline=1", "enablejsapi=1"):
        assert param in seen["src"], (param, seen["src"])
    assert seen["seek"] and seen["ctrls"] and seen["bars"] == 1, seen


@pytest.mark.parametrize("row", [_local(), _data(source="torrent", src="/api/torrent/stream/HASH", title="W_download")],
                         ids=["a_library_file", "a_torrent"])
def test_our_own_video_has_no_native_bar_and_the_cards_controls_drive_it(_page, row):
    _mount(_page, row)
    seen = _page.evaluate(_SHOWN)
    assert seen["native"] is False and seen["seek"] and seen["ctrls"] and seen["bars"] == 1, seen
    asked = _page.evaluate("""() => { const v = document.querySelector('.hb-yt-video'); let played = 0;
        v.play = () => { played++; return Promise.resolve(); };
        document.querySelector('.hb-yt-cbtn.main').click(); return played; }""")
    assert asked == 1, "with no native bar, the card's play button is what starts it"


def test_a_page_that_cannot_go_full_screen_keeps_the_players_controls_and_drops_our_bar(_page):
    """Disarm: build the embed with `controls=0` whatever the page can do → a phone has no way into full screen."""
    for first, then in ((_embed(), _embed(videoId="zzzzzzzzzzz")), (_local(), _local(src=_LOCAL_B))):
        _mount(_page, first)
        _page.evaluate(_NO_ELEMENT_FULLSCREEN)             # this document only: the next mount loads a new one
        _remount(_page, then)                              # another video: the player is built again
        seen = _page.evaluate(_SHOWN)
        assert seen["bars"] == 1 and not seen["seek"] and seen["ctrls"], seen
        assert seen["native"] is True or "controls=1" in seen["src"], seen


def test_full_screen_takes_the_stage_with_our_bar_and_buttons_in_it(_page):
    _mount(_page, _embed())
    _page.evaluate("() => { window.__who = null; Element.prototype.requestFullscreen = function(){ window.__who = this; return Promise.resolve(); }; }")
    _remount(_page, _embed())                              # the button reads what the page offers on each paint
    got = _page.evaluate("""() => { let who = null;
        const fs = [...document.querySelectorAll('.hb-yt-ctrls .hb-yt-cbtn')].pop(); fs.click(); who = window.__who;
        return who ? {cls: who.className, seek: !!who.querySelector('.hb-yt-seek'), ctrls: !!who.querySelector('.hb-yt-ctrls'),
                      frame: !!who.querySelector('.hb-yt-frame')} : null; }""")
    assert got and "hb-yt-stage" in got["cls"] and got["seek"] and got["ctrls"] and got["frame"], got


def test_a_maximized_card_keeps_our_bar_and_buttons_under_the_video(_page):
    """The cinema layout hid every control of the card: the embed's own were the only ones there."""
    _mount(_page, _embed())
    _page.evaluate("""() => { const w = document.getElementById('w'); const win = document.createElement('div');
        win.className = 'hb-win hb-cinema'; w.parentNode.insertBefore(win, w); win.appendChild(w); }""")
    seen = _page.evaluate(_SHOWN)
    assert seen["seek"] and seen["ctrls"] and seen["bars"] == 1, seen
