# The Listas face, RENDERED (V2-952 final design, 2026-12-10): an index of his lists — «＋ Nueva lista» that names a
# new (even empty) list in place, then a row per list with its mosaic and count — and ONE list's page: crumb back to
# Listas, its name (editable when it is his), Reproducir · Aleatorio · delete in two taps, and its rows. His own list
# is reordered by the grip (one drop = ONE `move_in_list`, 1-based) and its rows removed; an imported list is
# read-only and each row can only be saved to one of his. The Listas icon always shows the index. The data half is
# test_a_saved_list_is_a_collection_with_its_own_page.py.
from __future__ import annotations

import pathlib
import socket
import subprocess
import sys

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


_IDX = [{"id": "l1", "name": "Fotografía", "origin": "mine", "count": 3, "updated": 1, "thumb": "https://i.ytimg.com/vi/A/mqdefault.jpg"},
        {"id": "l2", "name": "Mercados", "origin": "imported", "count": 2, "updated": 1, "thumb": ""}]


def _open(origin):
    ids = ["AAAAAAAAAA1", "AAAAAAAAAA2", "AAAAAAAAAA3"] if origin == "mine" else ["BBBBBBBBBB1", "BBBBBBBBBB2"]
    return {"id": "l1" if origin == "mine" else "l2", "name": "Fotografía" if origin == "mine" else "Mercados",
            "origin": origin, "updated": 1,
            "items": [{"videoId": v, "title": "Vídeo " + v[-1], "channel": "Canal", "duration": "3:00"} for v in ids]}


def _mount(page, data, width=390):
    if (data.get("list_open") or {}).get("id"):
        data = dict(data, goto_tab={"tab": "listas", "seq": 1})     # as `open_list` brings it
    page.goto(page._hb_origin)
    page.set_content(f"<div id='w' style='width:{width}px;height:800px'></div>")
    page.evaluate(
        """async ([src, data]) => {
             window.__calls = []; window.__saved = [];
             const mod = await import(src);
             window.__mod = mod;
             window.__ctx = { action: (n, p) => { window.__calls.push([n, p || {}]); return Promise.resolve({ok: true}); },
                              top: () => {}, running: true, lang: "es" };
             const w = document.getElementById('w');
             w.addEventListener('hb-yt-saveto', (e) => window.__saved.push(e.detail.videoId));
             mod.render(w, data, window.__ctx);
           }""",
        [page._hb_url, data])
    if not (data.get("list_open") or {}).get("id"):
        page.click(".hb-yt-tab[data-tab=listas]")


def _calls(page):
    return page.evaluate("window.__calls")


def test_the_index_is_a_new_list_row_then_one_row_per_list(_page):
    _mount(_page, {"lists_index": _IDX})
    assert _page.locator(".hb-yt-mylists .hb-yt-lnew").count() == 1
    rows = _page.locator(".hb-yt-lrow")
    assert rows.count() == 2
    assert rows.nth(0).locator(".hb-yt-moscount").inner_text() == "3"
    assert rows.nth(0).locator(".hb-yt-mos").evaluate("e => e.getBoundingClientRect().width") == 112
    assert "3 vídeos · mía" in rows.nth(0).inner_text() and "2 vídeos · importada" in rows.nth(1).inner_text()
    rows.nth(1).click()
    assert ["open_list", {"list": "l2"}] in _calls(_page)


def test_a_new_list_is_named_in_place_even_empty(_page):
    _mount(_page, {"lists_index": []})
    _page.locator(".hb-yt-lnew").click()
    _page.locator(".hb-yt-lname").fill("Recetas")
    _page.evaluate("(d) => window.__mod.render(document.getElementById('w'), d, window.__ctx)", {"lists_index": []})
    assert _page.locator(".hb-yt-lname").input_value() == "Recetas", "a repaint never eats what he types"
    _page.locator(".hb-yt-lname").press("Enter")
    assert ["create_list", {"name": "Recetas"}] in _calls(_page)


def test_his_list_drags_into_ONE_move_and_removes_and_plays(_page):
    _mount(_page, {"lists_index": _IDX, "list_open": _open("mine")})
    assert _page.locator(".hb-yt-crumb").inner_text().strip() == "Listas"
    assert "3 vídeos · mía" in _page.locator(".hb-yt-lsub").inner_text()
    grips = _page.locator(".hb-yt-lrows .hb-yt-grip")
    assert grips.count() == 3
    g = grips.nth(0).bounding_box()
    h = _page.locator(".hb-yt-lrows .hb-yt-mrow").nth(0).bounding_box()["height"]
    _page.mouse.move(g["x"] + g["width"] / 2, g["y"] + g["height"] / 2)
    _page.mouse.down()
    for k in range(1, 11):
        _page.mouse.move(g["x"] + g["width"] / 2, g["y"] + g["height"] / 2 + k * (2 * h + 8) / 10)
    _page.mouse.up()
    moves = [c for c in _calls(_page) if c[0] == "move_in_list"]
    assert moves == [["move_in_list", {"list": "l1", "videoId": "AAAAAAAAAA1", "to": 3}]], moves
    assert not any(c[0] == "load" for c in _calls(_page)), "a drop never plays"
    _page.locator(".hb-yt-lrows .hb-yt-lrm").nth(1).click()
    assert ["remove_from_list", {"list": "l1", "videoId": "AAAAAAAAAA2"}] in _calls(_page)
    _page.locator(".hb-yt-lpill.primary").click()
    assert ["play_list", {"list": "l1"}] in _calls(_page)
    _mount(_page, {"lists_index": _IDX, "list_open": _open("mine")})
    _page.locator(".hb-yt-lpill.ghost").click()
    assert ["play_list", {"list": "l1", "shuffle": True}] in _calls(_page)


def test_his_list_is_renamed_inline_and_deleted_in_two_taps(_page):
    _mount(_page, {"lists_index": _IDX, "list_open": _open("mine")})
    _page.locator("button.hb-yt-ltitle").click()
    _page.locator(".hb-yt-lname").fill("Foto")
    _page.locator(".hb-yt-lname").press("Enter")
    assert ["rename_list", {"list": "l1", "name": "Foto"}] in _calls(_page)
    _page.locator(".hb-yt-ldel").click()
    assert not any(c[0] == "delete_list" for c in _calls(_page)), "one tap only asks for a second"
    _page.locator(".hb-yt-ldel").click()
    assert ["delete_list", {"list": "l1"}] in _calls(_page)


def test_an_imported_list_has_no_grip_and_its_rows_save_to_his(_page):
    _mount(_page, {"lists_index": _IDX, "list_open": _open("imported")})
    assert _page.locator(".hb-yt-lpage .hb-yt-grip").count() == 0
    assert _page.locator(".hb-yt-lpage .hb-yt-lrm").count() == 0
    assert _page.locator("button.hb-yt-ltitle").count() == 0, "its name is not his to change"
    _page.locator(".hb-yt-lpage .hb-yt-lsave").nth(1).click()
    assert _page.evaluate("window.__saved") == ["BBBBBBBBBB2"]


def test_the_listas_icon_shows_the_index_even_with_a_list_open(_page):
    _mount(_page, {"lists_index": _IDX, "list_open": _open("mine")})
    assert _page.locator(".hb-yt-lpage").count() == 1
    _page.click(".hb-yt-tab[data-tab=listas]")
    assert _page.locator(".hb-yt-lpage").count() == 0 and _page.locator(".hb-yt-lrow").count() == 2
    assert ["close_list", {}] in _calls(_page)
    over = _page.evaluate("() => { const b = document.querySelector('.hb-yt-body'); return b.scrollWidth - b.clientWidth; }")
    assert over <= 0
