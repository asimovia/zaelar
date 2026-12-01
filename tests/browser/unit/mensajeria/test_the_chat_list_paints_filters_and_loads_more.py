"""The chat list of a platform PAINTS: rows, the kind filter, the name search, «Cargar más» and opening a chat.

Verified by RENDERING the widget — the lens is chosen by a pushed view, and a list that the data carries but a
`return` above never draws is invisible to any source-level check (the V2-544 shape).
"""
from __future__ import annotations

import pathlib
import time

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

from tests.browser import widget_client


_ENGINE = pathlib.Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def page():
    with widget_client.serve() as port, sync_playwright() as pw:
        browser = pw.chromium.launch()
        pg = browser.new_page()
        pg._hb_url = f"http://127.0.0.1:{port}/widgets/mensajeria/widget.js"
        pg.goto(f"http://127.0.0.1:{port}/widgets/mensajeria/")
        yield pg
        browser.close()

def _mount(page, data):
    page.set_content("<div id='w'></div>")
    page.evaluate(
        """async ([src, data]) => {
             window.__calls = [];
             const mod = await import(src + '?v=' + Math.random());
             window.__ctx = { action: (name, payload) => { window.__calls.push([name, payload || {}]); },
                              top: () => {}, openConnector: () => {}, running: true };
             mod.render(document.getElementById('w'), data, window.__ctx);
           }""",
        [page._hb_url, data])


def _inbox(rows, platform="telegram"):
    """The one inbox the server builds from these rows (`views/inbox.py`): one conversation per chat here."""
    return [{"key": f"c:{platform}|{r['chatId']}", "kind": r.get("kind") or "person", "name": r["name"],
             "chats": [{"platform": platform, "chatId": r["chatId"]}], "platforms": [platform],
             "unread": int(r.get("unread") or 0), "ts": r["ts"], "muted": False,
             "last": {"platform": platform, "chatId": r["chatId"], "ts": r["ts"], "preview": r.get("preview") or "",
                      "fromMe": bool(r.get("fromMe")), "mediaType": ""}} for r in rows]


def _data(rows, **v):
    now = time.time()
    return {"platforms": {"telegram": {"status": "connected"}}, "items": [], "chats": [], "inbox": _inbox(rows),
            "abilities": {"telegram": {"kinds": ["person", "group", "channel"]}},     # the catalogue's declaration
            "view": {"platform": "telegram", "n": 1, "at": now},
            "chat_list": {"telegram": {"rows": rows, "recent_h": 72, "total": len(rows), "more": True,
                                       "complete": False, "loading": False, "asked": True, "error": "", **v}}}


_ROWS = [
    {"chatId": "1", "name": "Marta", "kind": "person", "unread": 2, "ts": time.time() - 60, "preview": "¿hoy?"},
    {"chatId": "2", "name": "Viaje Lisboa", "kind": "group", "ts": time.time() - 3600, "preview": "vuelos",
     "fromMe": True},
    {"chatId": "3", "name": "Noticias", "kind": "channel", "ts": time.time() - 7200, "preview": "titular"},
]


def _names(page):
    return page.locator(".mxrows .mxrow b").all_inner_texts()      # the one inbox's rows (V2-955 M3)


def test_the_list_paints_every_chat_newest_first(page):
    _mount(page, _data(_ROWS))
    assert _names(page) == ["Marta", "Viaje Lisboa", "Noticias"]
    assert "Tú: vuelos" in page.locator(".mxrows").inner_text()


def test_the_kind_filter_is_the_declared_act_and_the_search_narrows_it_without_a_round_trip(page):
    """A chip paints at once AND takes the act his voice takes (`show_view {kind}`): the model can do what the hand does."""
    _mount(page, _data(_ROWS))
    page.locator(".mxtab", has_text="Grupos").click()
    assert _names(page) == ["Viaje Lisboa"]
    page.locator(".mxtab", has_text="No leídos").click()
    assert _names(page) == ["Marta"]
    page.locator(".mxtab", has_text="Todos").click()
    page.locator(".mxtab.ic").click()
    page.locator(".mxsearch input").fill("noti")
    assert _names(page) == ["Noticias"]
    assert page.evaluate("window.__calls") == [["show_view", {"platform": "telegram", "kind": k}]
                                               for k in ("group", "unread", "all")], "the search box stays local"


def test_load_more_and_opening_a_chat_are_the_declared_actions(page):
    _mount(page, _data(_ROWS))
    page.locator(".mxmore").click()
    page.locator(".mxrow").first.click()
    assert page.evaluate("window.__calls") == [["chats_more", {"platform": "telegram"}],
                                               ["open", {"platform": "telegram", "chatId": "1"}]]


def test_while_the_first_page_travels_the_list_says_so(page):
    _mount(page, _data([], loading=True, asked=True))
    assert "Cargando" in page.locator(".mxrows").inner_text()


def test_the_media_window_is_chosen_in_settings(page):
    _mount(page, {**_data(_ROWS), "media_days": 14})
    page.locator(".mxmark[aria-label='Más']").click()
    active = page.locator(".settings .segbtn.active").all_inner_texts()
    assert "14 días" in active
    page.locator(".settings .segbtn", has_text="30 días").click()
    assert page.evaluate("window.__calls")[-1] == ["set_media_days", {"days": 30}]


def _mount_with_upload(page, data):
    page.set_content("<div id='w'></div>")
    page.evaluate(
        """async ([src, data]) => {
             window.__calls = [];
             const mod = await import(src + '?v=' + Math.random());
             window.__ctx = { action: async (name, payload) => { window.__calls.push([name, payload || {}]); return {ok: true}; },
                              upload: async (file) => ({name: 'up_x1_' + file.name, url: '/widgets/mensajeria/asset/up_x1_' + file.name,
                                                        type: 'image', original: file.name}),
                              top: () => {}, openConnector: () => {}, running: true };
             window.__paint = d => mod.render(document.getElementById('w'), d, window.__ctx);
             window.__paint(data);
           }""",
        [page._hb_url, data])


def test_new_chat_and_new_group_use_the_same_doors_as_the_voice(page):
    """The pencil opens «Nuevo chat» by the declared act (`show_view {new}`, V2-955 M5c-2c-2); a row of the face it is
    then painted with opens that person (`open`, by the row); «Nuevo grupo» leaves the face for the group form."""
    _mount_with_upload(page, _data(_ROWS))
    page.locator("[aria-label='Nuevo chat']:visible").first.click()   # the new-chat pencil (V2-955 M3)
    page.wait_for_function("window.__calls.length >= 1")
    assert page.evaluate("window.__calls")[-1] == ["show_view", {"new": "chat"}]
    face = {"mode": "chat", "q": "", "total": 1, "matched": None, "more": False, "unreachable": 0,
            "rows": [{"id": "c1", "name": "Marta", "platforms": ["telegram"], "sub": "@w_marta"}]}
    page.evaluate("d => window.__paint(d)", {**_data(_ROWS), "new_chat": face})
    page.locator(".mxrows .mxrow").first.click()
    assert page.evaluate("window.__calls")[-1] == ["open", {"_contactId": "c1"}]
    page.locator(".mxnewgrp").click()
    assert page.evaluate("window.__calls")[-1] == ["show_view", {"new": ""}]
    page.evaluate("d => window.__paint(d)", _data(_ROWS))             # the face is left: the list again, on the group form
    inputs = page.locator(".newform input")
    inputs.nth(0).fill("Viaje")
    inputs.nth(1).fill("Ana, Luis")
    page.locator(".newform .bt-primary").click()
    page.wait_for_function("window.__calls.some(c => c[0] === 'create_group')")
    assert page.evaluate("window.__calls")[-1] == ["create_group", {"platform": "telegram", "name": "Viaje",
                                                                    "members": ["Ana", "Luis"], "text": "", "files": []}]


def test_a_file_attached_in_a_conversation_rides_in_its_draft(page):
    data = {**_data(_ROWS), "active_chat": {"platform": "telegram", "chatId": "1"},
            "active_items": [{"messageId": "1:5", "chatId": "1", "platform": "telegram", "from": "Marta",
                              "body": "¿me pasas la foto?", "ts": 1}], "thread_meta": {"count": 1}}
    _mount_with_upload(page, data)
    page.locator(".mxcmp input[type=file]").set_input_files(
        files=[{"name": "foto.jpg", "mimeType": "image/jpeg", "buffer": b"\xff\xd8x"}])
    page.wait_for_function("window.__calls.some(c => c[0] === 'draft')")
    draft = [c for c in page.evaluate("window.__calls") if c[0] == "draft"][-1][1]
    assert draft["files"] == ["up_x1_foto.jpg"]
    assert page.locator(".attchip").count() == 1
    assert not page.locator(".mxgo").is_disabled(), "a photo alone can be sent"


def test_a_criterion_narrows_the_list_and_never_hides_the_tabs(page):
    """A `window_h` set by voice is a chip with its ✕ over the SAME list: the tabs stay, the list keeps the chats that
    moved in the window, and the ✕ is the declared act that clears it (live 2026-11-22: a 1 h criterion had replaced
    the whole list with one row and no tabs)."""
    paco = {"chatId": "9", "name": "Paco", "kind": "person", "unread": 1, "ts": time.time() - 30, "preview": "ya voy"}
    data = {**_data([paco] + _ROWS), "lens_criteria": {"telegram": {"window_h": 1.5}}, "activity_chats": [
        {"platform": "telegram", "chatId": "9", "name": "Paco", "isGroup": False, "lastTs": time.time() - 30,
         "lastFrom": "Paco", "lastBody": "ya voy", "unread": 1}]}
    _mount(page, data)
    assert page.locator(".mxtab:not(.ic)").count() == 5, "Todos · Para ti · No leídos · Grupos · Canales stay on screen"
    assert _names(page) == ["Paco", "Marta", "Viaje Lisboa"], "the 2 h old channel is outside the 1.5 h window"
    assert "Actividad" in page.locator(".critrow").inner_text()
    page.locator(".critrow .critoff").click()
    assert page.evaluate("window.__calls")[-1] == ["show_view", {"platform": "telegram", "window_h": 0}]
