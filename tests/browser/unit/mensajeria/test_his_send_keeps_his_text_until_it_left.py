"""The card's Send keeps his text until the message LEFT, and says why when it did not (RENDERED, V2-819, V2-955 M4).

Measured on a hosted engine (2026-10-27): in a WhatsApp chat, Send emptied the box and the message never reached
WhatsApp. The box was emptied the moment the order was queued — before anything was known — and the send was two
actions, the second of which sent «the most recent draft». The button fires ONE order with the box's text and its
conversation. Since V2-955 M4 the message is IN THE THREAD at once, as the apps he uses draw it: a bubble with a
pending mark, reconciled by the order's outbox row — «sent» drops it (the connector's echo is the message), a failure
or a refusal keeps it in the thread with the reason, «Reintentar» and «Editar» (back to the box). His text is never
gone without a word. The server side is held in `tests/connectors/unit/messaging/test_a_send_from_his_hand_is_answered.py`.
"""
from __future__ import annotations

import pathlib
import socket
import subprocess
import sys

import pytest
from tests.waiting import port_listening

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

_ENGINE = pathlib.Path(__file__).resolve().parents[4]
_HOST = """<!doctype html><html><head><meta charset="utf-8"></head><body>
  <div style="width:620px;height:560px;display:flex;flex-direction:column"><div style="flex:1;min-height:0;overflow:auto">
  <div id="w"></div></div></div></body></html>"""
_A = "34600000001@s.whatsapp.net"
_KEY = "c:whatsapp:" + _A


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
            page = browser.new_page(viewport={"width": 760, "height": 700})
            page._hb_widget_url = f"http://127.0.0.1:{port}/widgets/mensajeria/widget.js"
            page._hb_origin = f"http://127.0.0.1:{port}/widgets/mensajeria/"
            yield page
            browser.close()
    finally:
        srv.terminate()


def _data(outbox=None):
    return {"platforms": {"whatsapp": {"status": "connected"}}, "items": [], "chats": [],
            "active_chat": {"platform": "whatsapp", "chatId": _A},
            "active_items": [{"platform": "whatsapp", "chatId": _A, "messageId": "W1", "from": "Marta",
                              "dir": "in", "body": "¿Vienes?", "ts": 1761500000}],
            "thread_meta": {"count": 1, "complete": True, "isGroup": False, "name": "Marta"},
            "muted_channels": [], "draft": None, "drafts": {}, "sent": [], "outbox": outbox or []}


def _mount(page, answer):
    """`answer` is what the action door gives back: the backed route's queued ack, a refusal, or nothing."""
    page.goto(page._hb_origin)
    page.set_content(_HOST)
    page.evaluate(
        """async ([src, data, answer]) => {
             window.__calls = [];
             window.__mod = await import(src);
             window.__ctx = { action: (name, payload) => { window.__calls.push([name, payload || {}]);
                                                            return Promise.resolve(answer); },
                              top: () => {}, openConnector: () => {}, running: true };
             window.__mod.render(document.getElementById('w'), data, window.__ctx);
           }""",
        [page._hb_widget_url, _data(), answer],
    )


def _repaint(page, data):
    page.evaluate("data => window.__mod.render(document.getElementById('w'), data, window.__ctx)", data)


def _send(page, text):
    box = page.locator(".mxpill textarea")
    box.click()
    box.fill(text)
    page.locator(".mxgo").click()


def _sends(page):
    return [c[1] for c in page.evaluate("window.__calls") if c[0] == "send_draft"]


def _pend(page):
    return page.locator(".mxmsgs .mxb.pend")


def test_one_order_names_the_conversation_and_the_message_waits_in_the_thread(_page):
    _mount(_page, {"ok": True, "queued": True})
    _send(_page, "Sí, voy")
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'send_draft')", timeout=5000)
    (order,) = _sends(_page)
    assert order["text"] == "Sí, voy" and order["chat"] == {"platform": "whatsapp", "chatId": _A}, order
    assert order["ref"] and order["box_key"] == _KEY
    assert not [c for c in _page.evaluate("window.__calls") if c[0] == "draft"], "one order, not draft + send"
    assert _page.locator(".mxpill textarea").input_value() == "", "the box is free for the next message"
    assert _pend(_page).count() == 1 and "Sí, voy" in _pend(_page).inner_text() and "Enviando" in _pend(_page).inner_text()
    _repaint(_page, _data(outbox=[{"ref": order["ref"], "state": "sent", "platform": "whatsapp", "key": _KEY}]))
    assert _pend(_page).count() == 0, "it left: the echo is the message, the pending bubble goes"


def test_a_connector_failure_stays_in_the_thread_with_the_reason_and_a_retry(_page):
    _mount(_page, {"ok": True, "queued": True})
    _send(_page, "Sí, voy")
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'send_draft')", timeout=5000)
    ref = _sends(_page)[0]["ref"]
    _repaint(_page, _data(outbox=[{"ref": ref, "state": "failed", "platform": "whatsapp", "key": _KEY,
                                   "text": "Sí, voy", "reason": "Not connected to WhatsApp"}]))
    b = _pend(_page)
    assert b.count() == 1 and "Not connected to WhatsApp" in b.inner_text() and "Sí, voy" in b.inner_text()
    b.locator("button", has_text="Reintentar").click()
    _page.wait_for_function("() => window.__calls.filter(c => c[0] === 'send_draft').length === 2", timeout=5000)
    again = _sends(_page)[1]
    assert again["text"] == "Sí, voy" and again["ref"] != ref and again["chat"] == {"platform": "whatsapp", "chatId": _A}


def test_a_refusal_keeps_the_text_in_the_thread_and_edit_puts_it_back_in_the_box(_page):
    _mount(_page, {"ok": False, "error": "not_connected", "message": "x"})
    _send(_page, "Sí, voy")
    _page.wait_for_selector(".mxb.pend.failed", timeout=5000)
    assert "WhatsApp" in _pend(_page).inner_text()
    _pend(_page).locator("button", has_text="Editar").click()
    assert _page.locator(".mxpill textarea").input_value() == "Sí, voy" and _pend(_page).count() == 0


def test_an_agent_that_does_not_answer_is_not_a_send(_page):
    _mount(_page, None)
    _send(_page, "Sí, voy")
    _page.wait_for_selector(".mxb.pend.failed", timeout=5000)
    assert "Sí, voy" in _pend(_page).inner_text()


def test_an_unconfirmed_send_says_so_and_offers_no_retry(_page):
    """It may have left: a second order could send it twice, so only «Editar»."""
    _mount(_page, {"ok": True, "queued": True})
    _send(_page, "Sí, voy")
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'send_draft')", timeout=5000)
    ref = _sends(_page)[0]["ref"]
    _repaint(_page, _data(outbox=[{"ref": ref, "state": "unconfirmed", "platform": "whatsapp", "key": _KEY}]))
    b = _pend(_page)
    assert "confirmado" in b.inner_text() and b.locator("button", has_text="Reintentar").count() == 0


def test_a_failed_send_from_before_a_reload_is_still_in_the_thread(_page):
    _mount(_page, {"ok": True})
    _repaint(_page, _data(outbox=[{"ref": "old1", "state": "failed", "platform": "whatsapp", "key": _KEY,
                                   "text": "Lo de ayer", "reason": "timeout"}]))
    assert "Lo de ayer" in _pend(_page).inner_text()
