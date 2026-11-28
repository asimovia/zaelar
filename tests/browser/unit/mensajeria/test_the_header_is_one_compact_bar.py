"""The messaging card's header is ONE compact bar, the same for every channel, and the chat list's tools share a row.

V2-831 T-04 (the header standard, `.meshkore/docs/conventions/zaelar-widget-header-standard.md`): the operator found
the WhatsApp screen spending four rows before the first chat (new chat · new group · the kind filters · a full-width
search), a plug drawn as an emoji that disappears on the dark ground, and a settings glyph a size smaller than every
icon beside it. RENDERED at the card's default size, on the WhatsApp lens and the mail lens, because every one of those
is a fact about layout that no source-level check can see.
"""
from __future__ import annotations

import pathlib
import socket
import subprocess
import sys
import time

import pytest
from tests.waiting import port_listening

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

_ENGINE = pathlib.Path(__file__).resolve().parents[4]

# The canvas card at the manifest's default size (760 x 640), with the real palette so the plug is judged on the
# ground it is actually drawn on.
_HOST = """<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="/frontend/app/core/palette.css">
<link rel="stylesheet" href="/frontend/app/core/components.css">
<style>body{margin:0;padding:0;background:var(--canvas)}
  .hb-win{background:var(--hb-bg);display:flex;flex-direction:column;width:760px;height:640px;box-sizing:border-box}
  .hb-scroll{flex:1 1 auto;min-height:0;overflow:auto;padding:16px}</style></head><body>
  <div class="hb-win"><div class="hb-scroll"><div id="w"></div></div></div></body></html>"""

# The standard's bar: one row of icon targets plus its padding and hairline. A second row of controls can never fit.
_BAR_MAX = 48


def _tokens(page):
    """The design-system values the card must be drawn with (frontend/app/core/palette.css), read from the page —
    the test asserts the TOKENS, so a component that types its own size fails even if it happens to match today."""
    t = page.evaluate("""() => { const c = getComputedStyle(document.documentElement);
        return ['--hb-icon-h', '--hb-ctl-h-sm', '--sp-3'].map(k => parseFloat(c.getPropertyValue(k))); }""")
    icon, ctl_sm, sp3 = t
    assert icon and ctl_sm and sp3, f"the palette did not load: {t}"
    return {"icon": round(icon), "ctl_sm": round(ctl_sm), "glyph": round(icon - sp3)}


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="module")
def page():
    port = _free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=_ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port_listening(port)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            pg = browser.new_page(viewport={"width": 800, "height": 700})
            pg._hb_base = f"http://127.0.0.1:{port}"
            yield pg
            browser.close()
    finally:
        srv.terminate()


def _data(platform):
    now = time.time()
    rows = [{"chatId": str(i), "name": f"Chat {i}", "kind": k, "unread": i % 2, "ts": now - i * 600, "preview": "hola"}
            for i, k in enumerate(("person", "group", "channel", "person"))]
    mail = [{"uid": str(90 - i), "from": f"p{i}@example.com", "fromName": f"Sender {i}", "subject": "Hello",
             "ts": now - i * 3600, "seen": bool(i)} for i in range(3)]
    return {"platforms": {p: {"status": "connected"} for p in ("whatsapp", "telegram", "email")},
            "items": [{"n": 1, "platform": "whatsapp", "chatId": "0", "from": "Chat 0", "body": "hola",
                       "highlight": True}],
            "chats": [], "active_chat": None, "active_items": [], "muted_channels": [], "drafts": {}, "sent": [],
            "view": {"platform": platform, "n": 1, "at": now},
            "chat_list": {"whatsapp": {"rows": rows, "recent_h": 72, "total": 4, "more": False, "complete": True,
                                       "loading": False, "asked": True, "error": ""}},
            "mailbox": {"folders": [{"name": "INBOX", "role": "inbox", "label": "INBOX"}], "folder": "INBOX",
                        "role": "inbox", "rows": mail, "loading": False, "asked": True, "more": False, "error": "",
                        "open": None, "draft": None}}


def _mount(page, platform):
    page.goto(page._hb_base + "/widgets/mensajeria/")
    page.set_content(_HOST)
    page.evaluate(
        """async ([src, data]) => {
             const mod = await import(src + '?v=' + Math.random());
             mod.render(document.getElementById('w'), data,
                        {action: () => {}, top: () => {}, openConnector: () => {}, running: true});
           }""",
        [page._hb_base + "/widgets/mensajeria/widget.js", _data(platform)])
    page.wait_for_selector(".hb-msg .hd, .hb-msg .mxband")


def _boxes(page, sel):
    return page.evaluate("""s => [...document.querySelectorAll(s)].map(e => {
        const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height), Math.round(r.top)]; })""",
                         sel)


# The chats wear the one band of V2-955 M3 (views · brand marks · plug · ⋯); the mail section keeps its own header bar
# until the mail card takes it. Both are ONE bar of icons the same size, each carrying its word in aria-label.
_BAR = {"whatsapp": (".hb-msg .mxband", ".hb-msg .mxband .mxmark"), "email": (".hb-msg .hd", None)}
_BAND_MAX = 56


@pytest.mark.parametrize("platform", ["whatsapp", "email"])
def test_the_header_is_one_bar_no_taller_than_the_standard(page, platform):
    _mount(page, platform)
    (w, h, _), = _boxes(page, _BAR[platform][0])
    assert h <= (_BAND_MAX if platform != "email" else _BAR_MAX), f"{platform}: the bar is {h}px tall — a second row crept in"


def test_every_control_of_the_chats_band_shares_one_size_on_one_line(page):
    _mount(page, "whatsapp")
    marks = _boxes(page, ".hb-msg .mxband .mxmark")
    glyphs = _boxes(page, ".hb-msg .mxband .mxmark svg")
    assert len(marks) >= 3, marks                       # the chat platforms · plug · more
    assert len({(w, h) for w, h, _ in marks}) == 1, f"the band's controls are not one size: {marks}"
    assert len(glyphs) == len(marks), "a control is drawn without a stroke icon or a brand mark"
    assert len({t for _, _, t in marks}) == 1, f"the band wrapped onto two lines {marks}"


def test_every_header_control_of_the_mail_section_shares_one_icon_size(page):
    _mount(page, "email")
    targets = _boxes(page, ".hb-msg .hd .homebtn, .hb-msg .hd .picon, .hb-msg .hd .hdactions > button")
    glyphs = _boxes(page, ".hb-msg .hd .homebtn svg, .hb-msg .hd .picon svg, .hb-msg .hd .hdactions > button svg")
    tk = _tokens(page)
    assert len(targets) >= 6, targets
    assert {(w, h) for w, h, _ in targets} == {(tk["icon"], tk["icon"])}, f"targets {targets} vs {tk}"
    assert len(glyphs) == len(targets), "a control is drawn without a stroke icon (an emoji or a text glyph)"
    assert {(w, h) for w, h, _ in glyphs} == {(tk["glyph"], tk["glyph"])}, f"glyphs {glyphs} vs {tk}"
    assert len({t for _, _, t in targets}) == 1, f"the header controls wrapped onto two lines {targets}"


@pytest.mark.parametrize("platform", ["whatsapp", "email"])
def test_the_plug_and_settings_are_labelled_icons_not_emoji(page, platform):
    _mount(page, platform)
    sel = ".hb-msg .mxband .mxmark" if platform != "email" else ".hb-msg .hd .hdactions > button"
    texts = page.evaluate("""s => [...document.querySelectorAll(s)]
        .map(b => [b.textContent.trim(), b.getAttribute('aria-label') || b.getAttribute('title') || ''])""", sel)
    assert texts and all(t == "" and label for t, label in texts), \
        f"every action is an icon carrying its word, never a glyph in the text: {texts}"


def test_the_views_are_one_line_and_the_search_opens_under_the_band(page):
    """The views scroll on ONE line under a fade; the search is a field that opens under the band, never a banner."""
    _mount(page, "whatsapp")
    tabs = _boxes(page, ".hb-msg .mxband .mxtab")
    assert len(tabs) >= 3 and len({t + h // 2 for _, h, t in tabs}) == 1, f"the views wrapped: {tabs}"
    page.locator(".mxtab.ic").click()
    (_, bh, btop), = _boxes(page, ".hb-msg .mxband")
    (_, sh, stop), = _boxes(page, ".hb-msg .mxsearch")
    assert btop + bh <= stop, "band, then the search"
