"""A card's recording holds the agent's EAR and MOUTH through the doors that already exist (V2-955 M4b).

`services/voice-hold.js` is one more reason for the tap park (`session-lk.js` → `zaelar-tap {parked}` →
`voice/mic_input.feeds_stt` false — the door «Train my voice» parks) and for the voice element's volume
(`volume.js`: zero while held, his 🔊 never written). The state machine: a release is idempotent; a second hold is
not released by the first one's release; a hold releases itself after its maximum life, so a page that stalls never
leaves the agent deaf; with no voice session it is a harmless hold that still returns its release. The engine side:
a new voice session starts unparked (`mic_input.use_input`).

Not verified here: a second microphone capture while LiveKit holds it on iPhone (PWA and the native shell) and
Android, and the native wake ear of the iOS shell, which this hold may not reach.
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
            b = pw.chromium.launch()
            pg = b.new_page()
            pg.goto(f"http://127.0.0.1:{port}/frontend/app/")
            pg._base = f"http://127.0.0.1:{port}/frontend/app/services/"
            yield pg
            b.close()
    finally:
        srv.terminate()


def test_the_hold_state_machine(page):
    got = page.evaluate("""async (base) => {
        const vh = await import(base + "voice-hold.js?v=1");
        const out = [];
        const a = vh.hold("card:a"), b = vh.hold("card:b");
        out.push(vh.held());
        a(); a();                                    // idempotent: twice is once
        out.push(vh.held(), vh.holders().join(","));
        b(); out.push(vh.held());
        const c = vh.hold("card:c", 50);             // its own maximum life
        await new Promise(r => setTimeout(r, 120));
        out.push(vh.held());
        c();                                         // a late release after the timeout is harmless
        out.push(vh.held());
        return out; }""", page._base)
    assert got == [True, True, "card:b", False, False, False], got


def test_the_voice_element_is_silent_while_held_and_his_switch_is_untouched(page):
    got = page.evaluate("""async (base) => {
        const vh = await import(base + "voice-hold.js?v=1");
        const vol = await import(base + "volume.js?v=1");
        const store = await import("/frontend/app/core/store.js?v=2");
        const before = vol.out(), release = vh.hold("card:t");
        const during = vol.out(), switched = store.botMuted();
        release();
        return [before > 0, during, switched, vol.out() === before]; }""", page._base)
    assert got == [True, 0, False, True], got


def test_the_tap_park_reads_the_hold_and_tells_the_engine_when_it_changes():
    src = (_ENGINE / "frontend/app/services/session-lk.js").read_text(encoding="utf-8")
    assert re.search(r'_publish\("zaelar-tap", \{ parked: [^}]*vol\.voiceHeld\(\)', src), "the park ignores a hold"
    assert "createEffect(() => { vol.voiceHeld(); _sendTap(); })" in src, "a hold waits for the next beat"


def test_a_new_voice_session_starts_unparked():
    """A tab that crashed mid-recording ends its session; the next one is never born deaf."""
    from voice import mic_input
    mic_input.set_parked(True)
    sink = lambda on: None  # noqa: E731
    try:
        mic_input.use_input(sink)
        assert mic_input._tap["parked"] is False
    finally:
        mic_input.clear_input(sink)


def test_only_the_ear_and_the_mouth_read_the_hold():
    """A line the agent says while held is not heard but stays in the chat column: nothing else reads the hold, so
    the wall, the captions and the transcript are untouched."""
    readers = sorted(str(p.relative_to(_ENGINE)) for p in (_ENGINE / "frontend").rglob("*.js")
                     if "vendor" not in p.parts and p.name != "voice-hold.js"
                     and "voice-hold.js" in p.read_text(encoding="utf-8"))
    assert readers == ["frontend/app/services/volume.js", "frontend/app/widgets/card-upload.js"], readers
    lk = (_ENGINE / "frontend/app/services/session-lk.js").read_text(encoding="utf-8")
    assert lk.count("vol.voiceHeld()") == 2, "the session reads the hold only for the tap park"
