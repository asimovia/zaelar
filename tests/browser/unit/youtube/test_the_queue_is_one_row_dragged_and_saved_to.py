# V2-952 T7 — the queue and «Save to…», the approved design (2026-12-10). The queue face is ONE row component
# (row.js): a grip that drags (one `move` per drop), the picture that plays it NOW at the head, one action at the end;
# «Up next · N | Played» at its top, autoplay and «empty the queue» (two taps) under it, never a header «Lista».
# «Save to…» is the one sheet left: the queue next or at the end, his own lists with a check, a new list.
# Every case RENDERS the real widget.js inside the phone shell's scroller (393×852).
from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.browser.unit.youtube.test_the_phone_player_fits_the_hand import _browser, _mount, phone  # noqa: F401

_Q = [{"videoId": "QQQQQQQQQQ%d" % i, "title": "Clip %d with a title long enough to wrap onto a second line" % i,
       "channel": "Solo Fonseca", "duration": "12:0%d" % i} for i in range(1, 6)]
_LISTS = [{"id": "L1", "name": "Watch later", "origin": "mine", "items": [{"videoId": "QQQQQQQQQQ1"}]},
          {"id": "L2", "name": "Photography", "origin": "mine", "items": []},
          {"id": "L3", "name": "Their mix", "origin": "channel", "items": []}]


def _data(**kw):
    d = {"videoId": "QQQQQQQQQQ1", "title": _Q[0]["title"], "list": _Q, "pos": 0, "autoplay": True,
         "lists": _LISTS, "lists_index": [{k: L[k] for k in ("id", "name", "origin")} for L in _LISTS]}
    d.update(kw)
    return d


def _calls(page):
    return page.evaluate("window.__calls")


def _cola(page, data=None):
    _mount(page, data or _data())
    page.evaluate("document.getElementById('w')._hbYtSelectTab('cola')")
    page.evaluate("window.__calls = []")


def test_up_next_is_the_rows_after_the_playing_one_under_a_header_that_never_says_lista(phone):
    _cola(phone, _data(list_name="Lista del lunes"))
    text = phone.inner_text(".hb-yt-list")
    assert "Lista" not in text, text
    assert phone.inner_text(".hb-yt-seg button.on").startswith("A continuación · 4")
    assert phone.locator(".hb-yt-list .hb-yt-mrow.now").count() == 1, "the playing row is pinned on top"
    assert phone.locator(".hb-yt-mrow.now .hb-yt-grip").count() == 0
    rows = phone.locator(".hb-yt-qnext .hb-yt-mrow")
    assert rows.count() == 4 and "Clip 2" in rows.nth(0).inner_text()
    assert phone.locator(".hb-yt-qnext .hb-yt-grip").count() == 4
    assert phone.locator(".hb-yt-more3, .hb-yt-qmore").count() == 0, "no ⋮ anywhere"


def test_a_drop_is_one_move_with_the_queues_own_places(phone):
    _cola(phone)
    g = phone.locator(".hb-yt-qnext .hb-yt-grip").nth(0).bounding_box()
    h = phone.locator(".hb-yt-qnext .hb-yt-mrow").nth(0).bounding_box()["height"]
    x, y = g["x"] + g["width"] / 2, g["y"] + g["height"] / 2
    phone.mouse.move(x, y)
    phone.mouse.down()
    phone.mouse.move(x, y + h, steps=4)
    phone.evaluate("""async () => {
        const {render} = await import('/widgets/youtube/widget.js');
        const root = document.querySelector('#w');
        render(root, {...root._hbYtData, watch: {QQQQQQQQQQ2: {p: 40, d: 60}}}, window.__ctx);
    }""")
    assert phone.locator(".hb-yt-qnext .drag").count() == 1
    phone.mouse.move(x, y + 2 * h + 6, steps=4)
    phone.mouse.up()
    assert _calls(phone) == [["move", {"videoId": "QQQQQQQQQQ2", "to": "4"}]], "Clip 2 (queue row 2) lands two rows down"


def test_tapping_a_queued_picture_plays_it_now_at_the_head(phone):
    _cola(phone)
    phone.locator(".hb-yt-qnext .hb-yt-mrpic").nth(2).tap()          # Clip 4, queue row 4
    phone.wait_for_function("window.__calls.length >= 2")
    assert _calls(phone) == [["move", {"videoId": "QQQQQQQQQQ4", "to": "2"}], ["play_item", {"videoId": "QQQQQQQQQQ4"}]]
    assert "hb-yt-t-player" in phone.get_attribute(".hb-yt", "class")
    _cola(phone)
    phone.locator(".hb-yt-qnext .hb-yt-mrpic").nth(0).tap()          # already at the head: no move
    phone.wait_for_function("window.__calls.length >= 1")
    assert _calls(phone) == [["play_item", {"videoId": "QQQQQQQQQQ2"}]]


def test_emptying_the_queue_needs_a_second_tap_and_the_trash_removes_one(phone):
    _cola(phone)
    phone.tap(".hb-yt-qclear")
    assert _calls(phone) == []
    phone.tap(".hb-yt-qclear")
    assert _calls(phone) == [["clear_list", {}]]
    phone.evaluate("window.__calls = []")
    phone.locator(".hb-yt-qnext .hb-yt-mract").nth(1).tap()
    assert _calls(phone) == [["remove", {"videoId": "QQQQQQQQQQ3"}]]
    phone.tap(".hb-yt-qauto")
    assert _calls(phone)[-1] == ["set_preference", {"key": "autoplay", "value": "off"}]


def test_played_is_the_history_face_by_day_with_add_to_queue(phone):
    import time
    hist = [{"videoId": "HHHHHHHHHH%d" % i, "title": "Seen %d" % i, "channel": "C", "played_at": int(time.time()) - i * 90000}
            for i in range(3)]
    _mount(phone, _data(history=hist))
    phone.evaluate("document.getElementById('w')._hbYtSelectTab('historial')")
    assert phone.locator(".hb-yt-tab[data-tab=cola].on").count() == 1, "the Cola icon owns the played face"
    assert phone.inner_text(".hb-yt-seg button.on") == "Reproducidos"
    assert phone.locator(".hb-yt-list .hb-yt-dayh").count() == 3
    assert phone.locator(".hb-yt-list .hb-yt-grip").count() == 0
    phone.evaluate("window.__calls = []")
    phone.locator(".hb-yt-list .hb-yt-mract").nth(0).tap()
    assert _calls(phone) == [["add", {"url": "https://www.youtube.com/watch?v=HHHHHHHHHH0"}]]
    phone.tap(".hb-yt-seg [data-face=cola]")
    assert "hb-yt-t-cola" in phone.get_attribute(".hb-yt", "class")


def test_save_to_lists_his_own_lists_with_their_checks_and_sends_add_to_list(phone):
    _mount(phone, _data())
    phone.evaluate("""() => document.getElementById('w').dispatchEvent(
        new CustomEvent('hb-yt-saveto', {bubbles: true, detail: {videoId: 'QQQQQQQQQQ1'}}))""")
    geo = phone.evaluate("""() => { const s = document.querySelector('.hb-yt-sheet'), c = document.querySelector('.hb-yt').getBoundingClientRect();
        const r = s.getBoundingClientRect(), cs = getComputedStyle(s);
        return {pos: cs.position, z: +cs.zIndex, inCard: r.left >= c.left - 1 && r.right <= c.right + 1, scrim: !!document.querySelector('.hb-yt .hb-yt-scrim')}; }""")
    assert geo["pos"] == "absolute" and geo["z"] <= 5 and geo["inCard"] and geo["scrim"], geo
    names = phone.eval_on_selector_all(".hb-yt-sheetlist", "els => els.map(e => [e.dataset.list, e.getAttribute('aria-checked')])")
    assert names == [["L1", "true"], ["L2", "false"]], "his lists only, a check where the video already is"
    phone.evaluate("window.__calls = []")
    phone.tap(".hb-yt-sheetlist[data-list=L2]")
    phone.tap(".hb-yt-sheetlist[data-list=L1]")
    assert _calls(phone) == [["add_to_list", {"list": "L2", "videoId": "QQQQQQQQQQ1"}],
                             ["remove_from_list", {"list": "L1", "videoId": "QQQQQQQQQQ1"}]]
    phone.evaluate("() => { window.__calls = []; window.__ctx.action = (n, p) => { window.__calls.push([n, p || {}]); return Promise.resolve(n === 'create_list' ? {ok: true, id: 'L9'} : {ok: true}); }; }")
    phone.tap(".hb-yt-sheetadd")
    phone.fill(".hb-yt-sheetform input", "Sailing")
    phone.press(".hb-yt-sheetform input", "Enter")
    phone.wait_for_function("window.__calls.length >= 2")
    assert _calls(phone) == [["create_list", {"name": "Sailing"}], ["add_to_list", {"list": "L9", "videoId": "QQQQQQQQQQ1"}]]
    assert phone.locator(".hb-yt-sheet").count() == 0


def test_save_to_the_queue_next_is_its_add_then_its_move_after_the_playing_row(phone):
    _mount(phone, _data())
    phone.evaluate("() => { window.__ctx.action = (n, p) => { window.__calls.push([n, p || {}]); return Promise.resolve(n === 'add' ? {ok: true, position: 6} : {ok: true}); }; }")
    phone.locator(".hb-yt-upnext .hb-yt-mract").nth(0).tap()          # «Save to…» on the watch page's next row
    phone.evaluate("window.__calls = []")
    phone.tap(".hb-yt-sheet [data-opt=next]")
    phone.wait_for_function("window.__calls.length >= 2")
    assert _calls(phone) == [["add", {"url": "https://www.youtube.com/watch?v=QQQQQQQQQQ2"}], ["move", {"videoId": "QQQQQQQQQQ2", "to": "2"}]]


def test_nothing_overflows_a_390px_phone(phone):
    phone.set_viewport_size({"width": 390, "height": 852})
    for face in ("cola", "historial"):
        _mount(phone, _data(history=[{"videoId": "HHHHHHHHHH0", "title": "x" * 300, "channel": "C", "played_at": 1}]))
        phone.evaluate("(t) => document.getElementById('w')._hbYtSelectTab(t)", face)
        bad = phone.evaluate("""() => [...document.querySelectorAll('.hb-yt-list, .hb-yt-list *')]
            .filter(e => e.getBoundingClientRect().right > document.querySelector('.hb-yt').getBoundingClientRect().right + 1)
            .map(e => e.className)""")
        assert bad == [], (face, bad)
