#
# The operator's live report, 2026-09-18: inside an open thread, below each
# message sits "an okay flag, then an x, then a subwoofer-looking symbol" that
# makes no sense. Root cause: the per-message action buttons were emoji TEXT
# (check / cross / filing-cabinet / trash / muted-speaker), so each machine's
# glyph font drew them differently. The fix renders the same five actions, in
# the same order, as inline SVG. This test pins that: every action button must
# carry an SVG icon and no emoji text, and clicking must still fire the same
# store action.
#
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

_EMOJI = ["✓", "✕", "🔇", "🗄", "🗑", "…"]

_WA = {"messageId": "w1", "chatId": "111", "platform": "whatsapp", "from": "Francisco",
       "group": "Francisco", "body": "hola", "ts": 1, "n": 1}
_MAIL = {"messageId": "m1", "chatId": "222", "platform": "email", "from": "carwow@example.com",
         "group": "carwow@example.com", "body": "offer", "ts": 2, "n": 2}


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="module")
def _page():
    # A REAL http origin: a module cannot be dynamically imported from `about:blank`/`file:`.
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
            page._hb_widget_url = f"http://127.0.0.1:{port}/widgets/mensajeria/widget.js"
            page._hb_origin = f"http://127.0.0.1:{port}/widgets/mensajeria/"
            yield page
            browser.close()
    finally:
        srv.terminate()


def _mount(page, data: dict, profile: str):
    """Mount the card with a chosen profile. The profile is read from localStorage at MODULE LOAD."""
    page.goto(page._hb_origin)
    page.evaluate("p => localStorage.setItem('hb-msg-profile', p)", profile)
    page.goto(page._hb_origin)          # fresh document → the module reads the profile we just stored
    page.set_content("<div id='w'></div>")
    page.evaluate(
        """async ([src, data]) => {
             window.__calls = [];
             const mod = await import(src + '?v=' + Math.random());
             window.__ctx = { action: (name, payload) => { window.__calls.push([name, payload || {}]); },
                              top: () => {}, running: true };
             mod.render(document.getElementById('w'), data, window.__ctx);
           }""",
        [page._hb_widget_url, data],
    )


def _data(items, active=None):
    return {"platforms": {"whatsapp": {"status": "connected"}, "email": {"status": "connected"}},
            "items": items,
            "chats": [{"n": 1, "name": "Francisco", "platform": "whatsapp", "count": 1, "chatId": "111"}],
            "active_chat": active,
            "active_items": items if active else []}


def _assert_no_emoji_buttons(page, scope: str):
    buttons = page.locator(f"{scope} button")
    assert buttons.count() > 0, f"{scope}: no action buttons painted at all"
    for i in range(buttons.count()):
        text = buttons.nth(i).inner_text()
        for glyph in _EMOJI:
            assert glyph not in text, f"{scope} button {i} still carries emoji text {glyph!r}"
        assert buttons.nth(i).locator("svg").count() == 1, \
            f"{scope} button {i} has no inline SVG icon"


def test_a_chat_bubble_carries_no_button_row_and_its_menu_is_svg_icons(_page):
    """V2-955 M3: a chat's bubbles carry no row of buttons (the operator's «looks cheap»); the acts are in the
    bubble's menu, each a stroke icon with its word."""
    _mount(_page, _data([_WA, _MAIL], {"platform": "whatsapp", "chatId": "111"}), "simple")
    assert _page.locator(".mxb button, .tacts").count() == 0, "a row of buttons under the bubbles came back"
    _page.locator(".mxb").first.click(button="right")
    _assert_no_emoji_buttons(_page, ".mxpop")


def test_the_email_thread_offers_archive_and_trash_as_icons(_page):
    _mount(_page, _data([_MAIL], {"platform": "email", "chatId": "222"}), "simple")
    buttons = _page.locator(".tacts button")
    assert buttons.count() == 5, \
        f"email thread must offer check/close/archive/trash/mute, found {buttons.count()}"
    _assert_no_emoji_buttons(_page, ".tacts")


def test_the_menus_fire_the_same_declared_actions(_page):
    """The acts of the old row are the menus' now, the same declared acts: «ocultar solo aquí» is `dismiss` of that
    message, and the chat's ⋮ marks it read (`readchat`) or silences it (`hide`) — the open chat, no number needed; a message by its stable id (V2-965)."""
    _mount(_page, _data([_WA], {"platform": "whatsapp", "chatId": "111"}), "simple")
    _page.locator(".mxb").first.click(button="right")
    _page.locator(".mxpop .mxmi", has_text="Ocultar solo aquí").click()
    _page.locator(".mxhd .mxib[title='Más']").click()
    _page.locator(".mxpop .mxmi", has_text="Silenciar este chat").click()
    _page.locator(".mxhd .mxib[title='Más']").click()
    _page.locator(".mxpop .mxmi", has_text="Marcar como leído").click()
    calls = _page.evaluate("() => window.__calls")
    assert ["dismiss", {"messageId": "whatsapp|111|w1"}] in calls and ["hide", {}] in calls and ["readchat", {}] in calls, calls
