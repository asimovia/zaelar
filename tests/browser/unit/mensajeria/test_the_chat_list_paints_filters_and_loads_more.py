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
    assert page.evaluate("window.__calls")[-1] == ["show_view", {"new": "group"}]


def _group_face(*rows):
    return {"mode": "group", "q": "", "total": len(rows), "matched": None, "more": False, "unreachable": 0,
            "rows": [{"id": i, "name": n, "platforms": list(p), "sub": ""} for i, n, p in rows]}


def _seen_group(page):
    return page.evaluate("""() => ({
        chips: [...document.querySelectorAll('.mxpickc')].map(c => c.textContent),
        where: (document.querySelector('.mxnewplat') || {}).textContent || '', choice: !!document.querySelector('button.mxnewplat'),
        max: (document.querySelector('.mxnewmax') || {}).textContent || '', over: !!document.querySelector('.mxnewmax.over'),
        warn: [...document.querySelectorAll('.mxnewwarn')].map(w => w.textContent).filter(Boolean),
        ready: !document.querySelector('.mxnewgo').disabled,
        ticked: [...document.querySelectorAll('.mxrows .mxrow[aria-checked=true] b')].map(b => b.textContent)})""")


def test_a_new_group_is_made_where_all_the_chosen_can_be_and_whoever_cannot_is_named(page):
    """The platform is DERIVED from what the people ticked share (a choice only when more than one fits), whoever
    lacks it is named before «Crear», and how many it holds is the platform's declared value (V2-955 M5c-2c-3)."""
    data = {**_data(_ROWS), "new_chat": _group_face(("c1", "Ana", ["telegram", "whatsapp"]), ("c2", "Luis", ["telegram"]),
                                                    ("c3", "Mar", ["whatsapp"]), ("c4", "Noa", ["telegram"])),
            "abilities": {"telegram": {"group": {"max_members": 3}}, "whatsapp": {"group": {"max_members": 1025}}}}
    _mount_with_upload(page, data)
    rows = page.locator(".mxrows .mxrow")
    assert not _seen_group(page)["ready"], "nobody chosen, no name: nothing to create"
    rows.nth(0).click()
    one = _seen_group(page)
    assert one["chips"] == ["Ana"] and one["choice"] and "Telegram" in one["where"] and one["ticked"] == ["Ana"], one
    page.locator("button.mxnewplat").click()
    assert "WhatsApp" in _seen_group(page)["where"], "two platforms fit Ana alone: his choice"
    page.locator(".mxrows .mxrow").nth(1).click()
    two = _seen_group(page)
    assert two["chips"] == ["Ana", "Luis"] and not two["choice"] and "Telegram" in two["where"], f"only one fits both: {two}"
    assert two["max"] == "3 de 3 personas" and not two["over"] and not two["ready"], "a name is still missing"
    page.locator(".mxnewname").fill("Viaje")
    assert _seen_group(page)["ready"]
    page.locator(".mxrows .mxrow").nth(2).click()
    three = _seen_group(page)
    assert three["warn"] == ["Sin Telegram: Mar"] and not three["ready"], f"whoever lacks it is named, and it is not created: {three}"
    page.locator(".mxpickc", has_text="Mar").click()
    page.locator(".mxrows .mxrow").nth(3).click()
    over = _seen_group(page)
    assert over["over"] and over["max"] == "4 de 3 personas" and not over["ready"], f"past what the platform declares it holds: {over}"
    page.locator(".mxpickc", has_text="Noa").click()
    assert page.locator(".mxnewname").input_value() == "Viaje", "his typing survives every tick"
    page.locator(".mxnewgo").click()
    page.wait_for_function("window.__calls.some(c => c[0] === 'create_group')")
    calls = page.evaluate("window.__calls")
    assert ["create_group", {"platform": "telegram", "name": "Viaje", "members": ["c1", "c2"], "_open": True}] in calls, "the people by their ids"
    assert not [c for c in calls if c[0] == "show_view"], "he stays on the face until the platform answers"
    # asked of the platform: he waits here; refused: the face is as he left it, with the reason
    face = data["new_chat"]
    page.evaluate("d => window.__paint(d)", {**data, "new_chat": {**face, "creating": {"ref": "r1", "state": "queued", "reason": ""}}})
    waiting = page.evaluate("() => [document.querySelector('.mxnewgo').textContent, document.querySelector('.mxnewgo').disabled]")
    assert waiting == ["Creando el grupo…", True], waiting
    page.evaluate("d => window.__paint(d)", {**data, "new_chat": {**face, "creating": {"ref": "r1", "state": "failed", "reason": "Telegram refused to create it"}}})
    back = _seen_group(page)
    assert back["warn"] == ["Telegram refused to create it"] and back["chips"] == ["Ana", "Luis"] and back["ready"], f"his ticks and the reason: {back}"
    assert page.locator(".mxnewname").input_value() == "Viaje"
    # nothing ever answers: the wait has ONE end, after which he is told and may try again
    page.evaluate("d => window.__paint(d)", {**data, "new_chat": {**face, "creating": {"ref": "r1", "state": "queued", "reason": "", "wait_s": 0.2}}})
    page.wait_for_function("() => !document.querySelector('.mxnewgo').disabled", timeout=5000)
    over = _seen_group(page)
    assert page.evaluate("() => document.querySelector('.mxnewgo').textContent") == "Reintentar"
    assert len(over["warn"]) == 1 and "no ha confirmado" in over["warn"][0] and over["chips"] == ["Ana", "Luis"], over
    page.evaluate("d => window.__paint(d)", {**data, "new_chat": {**face, "creating": {"ref": "r1", "state": "unconfirmed", "reason": ""}}})
    assert "no ha confirmado" in _seen_group(page)["warn"][0], "and the server says the same once its own wait has passed"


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
