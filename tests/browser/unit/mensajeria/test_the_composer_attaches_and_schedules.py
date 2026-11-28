"""The composer of a chat, RENDERED (V2-955 M4): clip · field · send, the clip's sheet and a send for later.

The operator: the composer works like the apps he already uses — the clip offers gallery, camera, file, paste and
schedule; a screenshot pasted in the field or a file dropped on the conversation is an attachment; a message can leave
later, and what waits shows over the box with a way to cancel it. The voice note is M4b: it needs the agent's ear and
mouth held while it records (the agent listens on the same microphone).

  · the clip's sheet offers the five, in that order — «Pegar» only where the clipboard can be read;
  · a paste or a drop that carries a file uploads it and rides in the draft (one door with the clip), and a file over
    the upload door's cap is refused before a byte leaves;
  · «Programar» sends the box's one order with `at` — the instant he meant, with his offset, read the same by an
    engine in another zone — and the box is free once the card says it waits;
  · the strip over the box lists what this chat has waiting, and «Cancelar» is `cancel_send` with its ref.
"""
from __future__ import annotations

import pathlib
import re
import socket
import subprocess
import sys

import pytest
from tests.waiting import port_listening

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

_ENGINE = pathlib.Path(__file__).resolve().parents[4]
_ACTIVE = {"platform": "whatsapp", "chatId": "111"}
_ITEM = {"n": 2, "platform": "whatsapp", "chatId": "111", "messageId": "wa1", "from": "Marta", "dir": "in",
         "ts": 1700000000, "body": "¿Vienes?"}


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
    port_listening(port)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 375, "height": 760})
            page._hb_widget_url = f"http://127.0.0.1:{port}/widgets/mensajeria/widget.js"
            page._hb_origin = f"http://127.0.0.1:{port}/widgets/mensajeria/"
            yield page
            browser.close()
    finally:
        srv.terminate()


def _mount(page, data: dict, replies: dict | None = None):
    page.goto(page._hb_origin)
    page.set_content("<div id='w' style='position:relative;height:740px'></div>")
    page.evaluate(
        """async ([src, data, replies]) => {
             window.__calls = []; window.__uploads = [];
             const mod = await import(src);
             window.__ctx = { action: (name, payload) => {
                                window.__calls.push([name, payload || {}]);
                                return Promise.resolve((replies || {})[name] || {ok: true});
                              },
                              cancelLater: async (id) => { window.__calls.push(["cancelLater", {id}]); return {ok: true}; },
                              upload: async (file) => { window.__uploads.push([file.name, file.type]);
                                return {name: "up_1_" + file.name, url: "/x/" + file.name, type: "document", original: file.name}; },
                              top: () => {}, running: true };
             mod.render(document.getElementById('w'), data, window.__ctx);
           }""",
        [page._hb_widget_url, data, replies or {}],
    )


def _base(**extra):
    d = {"platforms": {"whatsapp": {"status": "connected"}, "telegram": {"status": "connected"}},
         "items": [_ITEM], "chats": [], "active_chat": _ACTIVE, "active_items": [_ITEM], "sent": [],
         "muted_channels": [], "connect_focus": None, "draft": None}
    d.update(extra)
    return d


def _calls(page, name):
    return [c[1] for c in page.evaluate("() => window.__calls") if c[0] == name]


def test_the_clip_offers_gallery_camera_file_paste_and_schedule_in_that_order(_page):
    _mount(_page, _base())
    _page.locator(".mxcmp .attbtn").click()
    labels = _page.locator(".mxsheet .mxopt").evaluate_all("bs => bs.map(b => b.getAttribute('aria-label'))")
    assert labels == ["Galería", "Cámara", "Archivo", "Pegar", "Programar"], labels


def test_a_pasted_file_is_an_attachment_that_rides_in_the_draft(_page):
    _mount(_page, _base())
    _page.locator(".mxpill textarea").evaluate(
        """box => { const dt = new DataTransfer(); dt.items.add(new File(["png"], "captura.png", {type: "image/png"}));
                    box.dispatchEvent(new ClipboardEvent("paste", {clipboardData: dt, bubbles: true, cancelable: true})); }""")
    _page.wait_for_function("() => window.__uploads.length === 1", timeout=5000)
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'draft')", timeout=5000)
    assert _calls(_page, "draft")[-1]["files"] == ["up_1_captura.png"]
    assert not _page.locator(".mxgo").is_disabled(), "a file alone is something to send"


def test_an_empty_box_has_a_disabled_send_and_text_enables_it(_page):
    """The voice note waits for M4b (with the agent's ear held while it records): an empty box is send, disabled."""
    _mount(_page, _base())
    assert _page.locator(".mxgo.mic").count() == 0 and _page.locator(".mxgo").is_disabled()
    _page.locator(".mxpill textarea").fill("hola")
    assert not _page.locator(".mxgo").is_disabled()


def test_schedule_sends_the_boxs_order_with_a_local_time_and_frees_the_box(_page):
    _mount(_page, _base(), replies={"send_draft": {"ok": True, "scheduled": True, "result": {"task": "later-1", "at": 1900000000}}})
    _page.locator(".mxpill textarea").fill("feliz cumple")
    _page.locator(".mxcmp .attbtn").click()
    _page.locator(".mxsheet .mxopt[aria-label='Programar']").click()
    _page.locator(".mxsheet .mxtab", has_text="Mañana 9:00").click()
    _page.locator(".mxsheet .mxwide").click()
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'send_draft')", timeout=5000)
    send = _calls(_page, "send_draft")[-1]
    assert send["text"] == "feliz cumple" and send["chat"] == _ACTIVE and "at" not in send, send
    assert re.search(r"T09:00[+-]\d\d:\d\d$", send["run_at"]), "the time travels with his offset: " + send["run_at"]
    _page.wait_for_function("() => document.querySelector('.mxpill textarea') && "
                            "!document.querySelector('.mxpill textarea').readOnly", timeout=5000)
    assert _page.locator(".mxpill textarea").input_value() == "", "a send for later kept the box busy"


def test_what_waits_shows_over_the_box_and_cancel_is_its_ref(_page):
    later = {"id": "ref-77", "platform": "whatsapp", "chatId": "111", "name": "Marta", "body": "feliz cumple",
             "ts": 1700000000, "queued": True, "scheduled_for": 1900000000}
    other = {**later, "id": "ref-88", "chatId": "999", "body": "de otro chat"}
    _mount(_page, _base(sent=[later, other]))
    strip = _page.locator(".mxcmp .mxlater")
    assert strip.count() == 1 and "1 envío programado" in strip.inner_text()
    strip.locator("button", has_text="Ver").click()
    rows = strip.locator(".mxlaterrow")
    assert rows.count() == 1 and "feliz cumple" in rows.inner_text()
    rows.locator("button").click()
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'cancel_send')", timeout=5000)
    assert _calls(_page, "cancel_send")[-1] == {"ref": "ref-77"}


def test_files_dropped_on_the_conversation_attach_like_the_clip(_page):
    _mount(_page, _base())
    _page.locator(".mxthread").evaluate(
        """pane => { const dt = new DataTransfer(); dt.items.add(new File(["pdf"], "plano.pdf", {type: "application/pdf"}));
                     pane.dispatchEvent(new DragEvent("drop", {dataTransfer: dt, bubbles: true, cancelable: true})); }""")
    _page.wait_for_function("() => window.__uploads.length === 1", timeout=5000)
    assert _page.evaluate("() => window.__uploads") == [["plano.pdf", "application/pdf"]]


def test_paste_is_offered_only_where_the_clipboard_can_be_read(_page):
    _mount(_page, _base())
    _page.evaluate("() => { Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {}}); }")
    _page.locator(".mxcmp .attbtn").click()
    labels = _page.locator(".mxsheet .mxopt").evaluate_all("bs => bs.map(b => b.getAttribute('aria-label'))")
    assert "Pegar" not in labels and labels[-1] == "Programar", labels


def test_a_file_over_the_door_cap_is_refused_before_a_byte_leaves(_page):
    _mount(_page, _base())
    _page.locator(".mxpill textarea").evaluate(
        """box => { const big = new File([new Uint8Array(64 * 1024 * 1024 + 1)], "video.mov", {type: "video/quicktime"});
                    const dt = new DataTransfer(); dt.items.add(big);
                    box.dispatchEvent(new ClipboardEvent("paste", {clipboardData: dt, bubbles: true, cancelable: true})); }""")
    _page.wait_for_selector(".mxcmp .mxerr", timeout=5000)
    assert "video.mov" in _page.locator(".mxcmp .mxerr").inner_text() and not _page.evaluate("() => window.__uploads")


def test_the_composers_cap_is_the_upload_doors_cap():
    from widgets import uploads
    js = (_ENGINE / "widgets/mensajeria/js/compose.js").read_text()
    m = re.search(r"UPLOAD_MAX_BYTES = (\d+) \* (\d+) \* (\d+)", js)
    assert m and int(m[1]) * int(m[2]) * int(m[3]) == uploads.UPLOAD_MAX_BYTES, "the two caps drifted apart"


def test_a_time_with_his_offset_is_the_instant_he_meant():
    from datetime import datetime, timedelta, timezone
    from widgets.messages import held
    now = datetime(2026, 11, 28, 20, 0, tzinfo=timezone.utc).timestamp()
    ts, err = held.when({"at": "2026-11-29T09:00+01:00"}, now=now)
    assert not err and ts == datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc).timestamp()
    ts2, _ = held.when({"at": "2026-11-29T09:00-05:00"}, now=now)
    assert ts2 - ts == timedelta(hours=6).total_seconds()


def test_a_browser_in_another_zone_sends_the_instant_he_meant(_page):
    """He is in New York, the engine runs in Madrid: «Mañana 9:00» is 9:00 HIS time, so the order carries -05:00."""
    browser = _page.context.browser
    ctx = browser.new_context(timezone_id="America/New_York", viewport={"width": 375, "height": 760})
    page = ctx.new_page()
    page._hb_widget_url, page._hb_origin = _page._hb_widget_url, _page._hb_origin
    try:
        _mount(page, _base(), replies={"send_draft": {"ok": True, "scheduled": True, "result": {"task": "later-1", "at": 1900000000}}})
        page.locator(".mxpill textarea").fill("buenos días")
        page.locator(".mxcmp .attbtn").click()
        page.locator(".mxsheet .mxopt[aria-label='Programar']").click()
        page.locator(".mxsheet .mxtab", has_text="Mañana 9:00").click()
        page.locator(".mxsheet .mxwide").click()
        page.wait_for_function("() => window.__calls.some(c => c[0] === 'send_draft')", timeout=5000)
        at = _calls(page, "send_draft")[-1]["run_at"]
        assert re.search(r"T09:00-0[45]:00$", at), at
    finally:
        ctx.close()


def test_a_group_where_only_admins_write_shows_the_bar_instead_of_the_box(_page):
    """V2-955 M5a: `can_write: false` (an admins-only group, a channel he reads) — the bar, never a box to type in."""
    _mount(_page, _base(thread_meta={"count": 1, "isGroup": True, "name": "Vecinos", "can_write": False}))
    assert _page.locator(".mxro").count() == 1 and _page.locator(".mxpill textarea").count() == 0


def test_the_strip_reads_his_tasks_for_later_and_cancel_is_the_boards(_page):
    """V2-953 #6: the card's own tasks for later (`_later`, the board's rows) are what the strip shows — this chat's only,
    a row that needs him says so — and Cancelar ends the row through the board's one door (`ctx.cancelLater`)."""
    later = [{"id": "later-a", "at": 1900000000, "title": "Marta (WhatsApp) · «feliz cumple»", "action": "send_draft",
              "payload": {"chat": _ACTIVE, "text": "feliz cumple"}, "state": "waiting", "why": ""},
             {"id": "later-b", "at": 1900003600, "title": "x", "action": "send_draft",
              "payload": {"chat": {"platform": "whatsapp", "chatId": "999"}, "text": "de otro chat"}, "state": "waiting"},
             {"id": "later-c", "at": 1800000000, "title": "y", "action": "send_draft",
              "payload": {"chat": _ACTIVE, "text": "lo de ayer"}, "state": "needs_you", "why": "late 90"}]
    _mount(_page, _base(_later=later))
    strip = _page.locator(".mxcmp .mxlater")
    assert strip.count() == 1 and "2 envío" in strip.inner_text() and "needs" in (strip.get_attribute("class") or "")
    strip.locator("button", has_text="Ver").click()
    rows = strip.locator(".mxlaterrow")
    assert rows.count() == 2 and "de otro chat" not in strip.inner_text()
    assert "late 90" in rows.nth(0).inner_text() and "feliz cumple" in rows.nth(1).inner_text()
    rows.nth(1).locator("button").click()
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'cancelLater')", timeout=5000)
    assert _calls(_page, "cancelLater")[-1] == {"id": "later-a"} and not _calls(_page, "cancel_send")


def test_a_time_it_cannot_keep_keeps_his_text_and_says_why_and_no_bubble_is_sent(_page):
    _mount(_page, _base(), replies={"send_draft": {"ok": False, "error": "`run_at` is not a time I can keep (past)"}})
    _page.locator(".mxpill textarea").fill("buenos días")
    _page.locator(".mxcmp .attbtn").click()
    _page.locator(".mxsheet .mxopt[aria-label='Programar']").click()
    _page.locator(".mxsheet .mxwide").click()
    _page.wait_for_selector(".mxcmp .mxerr", timeout=5000)
    assert _page.locator(".mxpill textarea").input_value() == "buenos días"
    assert _page.locator(".mxmsgs .mxb.pend").count() == 0, "a send for later is never an «Enviando…» bubble"
