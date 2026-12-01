"""A voice note holds the agent's ear and mouth while he records it, and gives them back on every way it ends (V2-955 M4b).

The agent listens on the same microphone. While he records «dile a Rowan que llego tarde», those words must not reach
the agent as an order, and the agent must not speak into the recording. The hold is taken BEFORE the microphone opens
(`ctx.voiceHold`, one more reason for the existing tap park and the voice element's volume — `services/voice-hold.js`)
and released when the note is sent, discarded, fails to start, when the card leaves the page or the page is hidden.
A tap records locked; holding records while held and sends on release. The note is uploaded asking for the
platform's voice-note format, and a note that could not be converted says it leaves as audio.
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
_ACTIVE = {"platform": "telegram", "chatId": "777"}
_ITEM = {"n": 2, "platform": "telegram", "chatId": "777", "messageId": "t1", "from": "Rowan", "dir": "in",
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
            page._hb = f"http://127.0.0.1:{port}"
            yield page
            browser.close()
    finally:
        srv.terminate()


def _mount(page, mic="ok", upload=None, types=("audio/webm",)):
    page.goto(page._hb + "/widgets/mensajeria/")
    page.set_content("<div id='w' style='position:relative;height:740px'></div>")
    data = {"platforms": {"telegram": {"status": "connected"}}, "items": [_ITEM], "chats": [], "active_chat": _ACTIVE,
            "active_items": [_ITEM], "sent": [], "outbox": [], "muted_channels": [], "draft": None}
    page.evaluate(
        """async ([src, data, mic, upload, types]) => {
             window.__calls = []; window.__uploads = []; window.__holds = 0; window.__released = 0; window.__order = [];
             class FakeRec { constructor(s, o){ this.state = "inactive"; this.mimeType = (o && o.mimeType) || "audio/webm"; }
               static isTypeSupported(t){ return types.some(x => t.startsWith(x)); }
               start(){ this.state = "recording"; }
               stop(){ this.state = "inactive";
                 this.ondataavailable({data: new Blob(["opus"], {type: this.mimeType})}); setTimeout(() => this.onstop(), 0); } }
             window.MediaRecorder = FakeRec;
             Object.defineProperty(navigator, "mediaDevices", {configurable: true, value: {getUserMedia: async () => {
               window.__order.push("mic");
               if(mic === "denied") throw new DOMException("no", "NotAllowedError");
               return {getTracks: () => [{stop(){}}], getAudioTracks: () => []}; }}});
             const mod = await import(src);
             window.__mod = mod;
             window.__ctx = { action: (name, payload) => { window.__calls.push([name, payload || {}]); return Promise.resolve({ok: true}); },
                              upload: async (file, o) => { window.__uploads.push([file.name, file.type, (o || {}).voice_note || null]);
                                if(o && o.onProgress) o.onProgress(1);
                                return upload || {name: "up_1_voice-note.ogg", url: "/x", type: "audio", voice_note: true}; },
                              voiceHold: (why) => { window.__holds++; window.__order.push("hold:" + why);
                                let done = false; return () => { if(!done){ done = true; window.__released++; } }; },
                              top: () => {}, running: true };
             mod.render(document.getElementById('w'), data, window.__ctx);
           }""",
        [page._hb + "/widgets/mensajeria/widget.js", data, mic, upload, list(types)])


def _calls(page, name):
    return [c[1] for c in page.evaluate("() => window.__calls") if c[0] == name]


def _held(page):
    return page.evaluate("() => [window.__holds, window.__released]")


def _tap(page, busy_ms: int = 0) -> None:
    """A tap on the microphone as the INPUT says it: press and release 60 ms apart by their own timestamps, however
    long the runner (or a busy page, `busy_ms`) takes between sending the two. A plain `.click()` leaves that gap to
    the machine's load, and past the tap window it is honestly a hold."""
    import time
    box = page.locator(".mxgo.mic").bounding_box()
    at = {"x": box["x"] + 20, "y": box["y"] + 20, "button": "left", "clickCount": 1}
    cdp = page.context.new_cdp_session(page)
    t = time.time()
    cdp.send("Input.dispatchMouseEvent", {"type": "mousePressed", "timestamp": t, **at})
    if busy_ms:
        page.evaluate("ms => { const end = performance.now() + ms; while (performance.now() < end) {} }", busy_ms)
    cdp.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "timestamp": t + 0.06, **at})
    cdp.detach()


def test_a_tap_records_locked_with_the_ear_held_before_the_mic_opens_and_send_gives_it_back(_page):
    _mount(_page)
    _tap(_page)
    _page.wait_for_selector(".mxpill .mxrec", timeout=5000)
    assert _page.evaluate("() => window.__order") == ["hold:voice-note", "mic"], "the ear is held BEFORE the mic opens"
    assert _held(_page) == [1, 0]
    rec = _page.locator(".mxpill .mxrec")
    assert "Grabando" in rec.inner_text() and rec.locator(".lk").get_attribute("aria-label") == "Bloqueada"
    assert rec.locator("canvas.wave").count() == 1 and rec.get_attribute("role") == "status"
    _page.locator(".mxgo").click()
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'send_draft')", timeout=5000)
    assert _held(_page) == [1, 1]
    assert _page.evaluate("() => window.__uploads") == [["voice-note.weba", "audio/webm", "telegram"]]
    assert _calls(_page, "send_draft")[-1]["files"] == ["up_1_voice-note.ogg"]


def test_a_quick_tap_handled_late_is_still_a_tap(_page):
    """How long he pressed is read off the EVENTS' own times, not off the clock when the page got round to them.
    Seen once in a loaded run: the release of a tap was handled more than the tap window after its press, the tap was
    read as a hold, and the note left as he lifted his finger — a voice note of nothing, sent. Here the press and the
    release are 60 ms apart by their own timestamps, and the page is kept busy for 600 ms in between."""
    _mount(_page)
    _tap(_page, busy_ms=600)
    _page.wait_for_selector(".mxpill .mxrec", timeout=5000)
    _page.wait_for_timeout(300)
    assert _page.locator(".mxpill .mxrec .lk").get_attribute("aria-label") == "Bloqueada", "a tap records locked"
    assert not _calls(_page, "send_draft") and _held(_page) == [1, 0], "nothing left: it waits for his Send"
    _page.locator(".mxbar .mxib[aria-label='Descartar']").click()


def test_holding_the_mic_records_while_held_and_sends_on_release(_page):
    _mount(_page)
    box = _page.locator(".mxgo.mic").bounding_box()
    _page.mouse.move(box["x"] + 20, box["y"] + 20)
    _page.mouse.down()
    _page.wait_for_selector(".mxpill .mxrec", timeout=5000)
    _page.wait_for_timeout(500)
    _page.mouse.up()
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'send_draft')", timeout=5000)
    assert _held(_page) == [1, 1]


def test_discarding_gives_the_ear_back_and_sends_nothing(_page):
    _mount(_page)
    _tap(_page)
    _page.wait_for_selector(".mxpill .mxrec", timeout=5000)
    _page.locator(".mxbar .mxib[aria-label='Descartar']").click()
    assert _held(_page) == [1, 1] and not _calls(_page, "send_draft") and not _page.evaluate("() => window.__uploads")
    assert _page.locator(".mxpill textarea").count() == 1 and _page.locator(".mxgo.mic").count() == 1


def test_a_microphone_that_refuses_gives_the_ear_back_and_says_so(_page):
    _mount(_page, mic="denied")
    _tap(_page)
    _page.wait_for_selector(".mxcmp .mxerr", timeout=5000)
    assert _held(_page) == [1, 1] and "micrófono" in _page.locator(".mxcmp .mxerr").inner_text()


def test_the_card_leaving_the_page_gives_the_ear_back(_page):
    _mount(_page)
    _tap(_page)
    _page.wait_for_selector(".mxpill .mxrec", timeout=5000)
    _page.evaluate("() => document.getElementById('w').replaceChildren()")
    _page.wait_for_function("() => window.__released === 1", timeout=3000)


def test_the_page_hidden_gives_the_ear_back(_page):
    _mount(_page)
    _tap(_page)
    _page.wait_for_selector(".mxpill .mxrec", timeout=5000)
    _page.evaluate("() => window.dispatchEvent(new Event('pagehide'))")
    assert _held(_page) == [1, 1] and not _calls(_page, "send_draft")


def test_a_note_that_could_not_be_converted_leaves_as_audio_and_says_so(_page):
    _mount(_page, upload={"name": "up_1_voice-note.weba", "url": "/x", "type": "audio", "voice_note": False})
    _tap(_page)
    _page.wait_for_selector(".mxpill .mxrec", timeout=5000)
    _page.locator(".mxgo").click()
    _page.wait_for_function("() => window.__calls.some(c => c[0] === 'send_draft')", timeout=5000)
    _page.wait_for_selector(".mxcmp .mxerr", timeout=5000)
    assert "audio" in _page.locator(".mxcmp .mxerr").inner_text()


def test_a_host_with_no_voice_hold_offers_no_microphone(_page):
    """Recording without the hold is the defect this closes: no hold, no mic."""
    _mount(_page)
    _page.evaluate("() => { delete window.__ctx.voiceHold; window.__mod.render(document.getElementById('w'),"
                   " {platforms: {telegram: {status: 'connected'}}, items: [], chats: [], active_chat: {platform: 'telegram', chatId: '778'},"
                   " active_items: [], sent: [], outbox: [], muted_channels: [], draft: null}, window.__ctx); }")
    assert _page.locator(".mxgo.mic").count() == 0


def test_a_browser_that_records_mp4_and_webm_records_mp4(_page):
    """With no conversion the original leaves as an audio file: an .m4a phones play, before a .weba they may not."""
    _mount(_page, types=("audio/mp4", "audio/webm"))
    _tap(_page)
    _page.wait_for_selector(".mxpill .mxrec", timeout=5000)
    _page.locator(".mxgo").click()
    _page.wait_for_function("() => window.__uploads.length === 1", timeout=5000)
    assert _page.evaluate("() => window.__uploads")[0][:2] == ["voice-note.m4a", "audio/mp4"]
