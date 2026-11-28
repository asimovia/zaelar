"""The composer of a chat, RENDERED (V2-955 M4): clip · field · mic↔send, the clip's sheet and a send for later.

The operator: the composer works like the apps he already uses — the clip offers gallery, camera, file, paste and
schedule; an empty box offers the microphone and text turns it into send; a screenshot pasted in the field is an
attachment; a message can leave later, and what waits shows over the box with a way to cancel it.

  · the clip's sheet offers the five, in that order;
  · a paste that carries a file uploads it and rides in the draft (one door with the clip);
  · an empty box shows the microphone; a recorded note is uploaded and sent as the box's one order;
  · «Programar» sends the box's one order with `at` (local ISO), and the box is free once the card says it waits;
  · the strip over the box lists what this chat has waiting, and «Cancelar» is `cancel_send` with its ref.
"""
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
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.1)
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


def _mount(page, data: dict, replies: dict | None = None, mic: bool = True):
    page.goto(page._hb_origin)
    page.set_content("<div id='w' style='position:relative;height:740px'></div>")
    page.evaluate(
        """async ([src, data, replies, mic]) => {
             window.__calls = []; window.__uploads = [];
             if(mic){
               // A microphone that records one chunk: enough to see the note leave as a file.
               class FakeRec { constructor(){ this.state = "inactive"; this.mimeType = "audio/ogg;codecs=opus"; }
                 static isTypeSupported(t){ return t.startsWith("audio/ogg"); }
                 start(){ this.state = "recording"; }
                 stop(){ this.state = "inactive";
                   this.ondataavailable({data: new Blob(["opus"], {type: "audio/ogg"})}); setTimeout(() => this.onstop(), 0); } }
               window.MediaRecorder = FakeRec;
               Object.defineProperty(navigator, "mediaDevices", {configurable: true,
                 value: {getUserMedia: async () => ({getTracks: () => [{stop(){}}]})}});
             } else { delete window.MediaRecorder; }
             const mod = await import(src);
             window.__ctx = { action: (name, payload) => {
                                window.__calls.push([name, payload || {}]);
                                return Promise.resolve((replies || {})[name] || {ok: true});
                              },
                              upload: async (file) => { window.__uploads.push([file.name, file.type]);
                                return {name: "up_1_" + file.name, url: "/x/" + file.name, type: "document", original: file.name}; },
                              top: () => {}, running: true };
             mod.render(document.getElementById('w'), data, window.__ctx);
           }""",
        [page._hb_widget_url, data, replies or {}, mic],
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
    assert not _page.locator(".mxgo").is_disabled() and not _page.locator(".mxgo.mic").count(), "a file turns mic into send"


def test_an_empty_box_offers_the_mic_and_text_turns_it_into_send(_page):
    _mount(_page, _base())
    assert _page.locator(".mxgo.mic").count() == 1 and not _page.locator(".mxgo").is_disabled()
    _page.locator(".mxpill textarea").fill("hola")
    assert _page.locator(".mxgo.mic").count() == 0
    _page.locator(".mxpill textarea").fill("")
    assert _page.locator(".mxgo.mic").count() == 1


def test_with_no_microphone_an_empty_box_has_a_disabled_send(_page):
    _mount(_page, _base(), mic=False)
    assert _page.locator(".mxgo.mic").count() == 0 and _page.locator(".mxgo").is_disabled()


def test_a_recorded_note_is_uploaded_and_sent_as_the_boxs_one_order(_page):
    _mount(_page, _base())
    _page.locator(".mxgo.mic").click()
    _page.wait_for_selector(".mxpill .mxrec", timeout=5000)
    _page.locator(".mxgo").click()                                     # send stops the recording and sends it
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'send_draft')", timeout=5000)
    assert _page.evaluate("() => window.__uploads") == [["nota-de-voz.ogg", "audio/ogg"]]
    send = _calls(_page, "send_draft")[-1]
    assert send["files"] == ["up_1_nota-de-voz.ogg"] and send["chat"] == _ACTIVE, send


def test_a_discarded_recording_sends_nothing(_page):
    _mount(_page, _base())
    _page.locator(".mxgo.mic").click()
    _page.wait_for_selector(".mxpill .mxrec", timeout=5000)
    _page.locator(".mxbar .mxib").first.click()                        # the bin where the clip was
    assert _page.locator(".mxpill .mxrec").count() == 0 and _page.locator(".mxpill textarea").count() == 1
    assert not _calls(_page, "send_draft") and not _page.evaluate("() => window.__uploads")


def test_schedule_sends_the_boxs_order_with_a_local_time_and_frees_the_box(_page):
    _mount(_page, _base(), replies={"send_draft": {"ok": True, "ref": "r", "scheduled_for": 1900000000}})
    _page.locator(".mxpill textarea").fill("feliz cumple")
    _page.locator(".mxcmp .attbtn").click()
    _page.locator(".mxsheet .mxopt[aria-label='Programar']").click()
    _page.locator(".mxsheet .mxtab", has_text="Mañana 9:00").click()
    _page.locator(".mxsheet .mxwide").click()
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'send_draft')", timeout=5000)
    send = _calls(_page, "send_draft")[-1]
    assert send["text"] == "feliz cumple" and send["at"].endswith("T09:00") and send["chat"] == _ACTIVE, send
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
