#
# The /events → desktop channel must live as long as the APPLICATION does, not as long as the voice session does.
#
# REAL BUG (2026-08-09, found while live-testing the proposals sheet with Playwright). `openSSE` was called
# ONLY during voice-session startup, and `stop()` CLOSED it. The two consequences were silent:
#   · without a microphone (the browser denies it, or in a headless environment), voice does not start → the desktop received
#     NO widget event: an open card froze on the snapshot from its first render;
#   · when voice was stopped MANUALLY (⏻ / store.powerOff, which the operator deliberately uses since chat and voice are
#     independent), the same thing happened, and `stop()` also killed any stream that was already open.
# This is the opposite of what this surface is supposed to provide —seeing the report fill up LIVE while a worker
# finds proposals— and it produced no symptom: the screen simply did not know.
#
# It is tested through TEXT because this repo does not execute JS in tests (the frontend consists of unbuilt ES modules). These are
# deliberately crude assertions: they catch the typical regression (tying the stream back to voice) without pretending to
# understand the JS.
#
# ⚠️ FILE TRAP (bit us during the fix): with the LiveKit engine, `server/livekit_api.py` serves
# `session-lk.js` AT the URL for `session.js`. Editing `session.js` changes nothing at runtime. That is why the test
# checks BOTH files: the one running today and the one that would run if we switched back to the Pipecat engine.
#
import re
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[4]
APP = ENGINE / "frontend" / "app"
MAIN = APP / "main.js"
SSE = APP / "services" / "sse.js"
SESSIONS = [APP / "services" / "session-lk.js",   # the one SERVED by the LiveKit engine (the one running today)
            APP / "services" / "session.js"]      # the Pipecat one (same contract, cannot diverge)


def _txt(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _code_lines(p: Path):
    """CODE lines (without line comments): a comment mentioning `closeSSE` and explaining why it is no longer
    called must not make the test fail — otherwise documenting the fix would break it."""
    for raw in _txt(p).splitlines():
        s = raw.strip()
        if s and not s.startswith("//"):
            yield s


def test_the_app_opens_the_event_stream_at_boot():
    """`main.js` (app startup), not the voice session, is what opens the channel."""
    code = list(_code_lines(MAIN))
    assert any("openSSE(" in l for l in code), "main.js debe abrir el stream de /events en el arranque"
    assert any(re.search(r"import\s*\{[^}]*\bopenSSE\b", l) for l in code), "…y por tanto importarlo"


def test_opening_the_stream_twice_does_not_kill_the_live_one():
    """`session.start()` still calls `openSSE` (it is a free retry if startup failed). If that second
    call CLOSED and reopened it, it would kill the live stream and in-flight events would be lost."""
    body = _txt(SSE)
    m = re.search(r"export function openSSE\([^)]*\)\s*\{(.*?)\n\}", body, re.S)
    assert m, "no encuentro openSSE en sse.js"
    head = m.group(1).strip().splitlines()[0]
    assert "return" in head and "es.close" not in head, (
        "openSSE debe ser IDEMPOTENTE (salir si ya hay stream), no cerrar y reabrir: " + head)


@pytest.mark.parametrize("path", SESSIONS, ids=lambda p: p.name)
def test_stopping_the_voice_does_not_close_the_event_stream(path):
    """The case that froze the screen. Stopping voice (or having it fail because there is no microphone) must NOT cut off widget
    events: this is the channel through which the operator sees results arrive."""
    assert not any("closeSSE(" in l for l in _code_lines(path)), (
        f"{path.name} vuelve a cerrar el stream de /events al parar la voz — la pantalla se queda congelada "
        "(un worker puede seguir empujando resultados y no se verán)")


# ── NEW SESSION on reset (2026-08-10) ────────────────────────────────────────────────────────────────────────
# The backend rotates the id and resets its observability (voice/observer.py::rotate_session), but the observability
# column renders its rows MANUALLY (it does not re-render from data), so it must be notified or it keeps showing
# the history of a session that no longer exists. `clearDebugBuffer()` —which the reset already called— empties the RING, not
# the DOM: it was exactly half the job.
STORE = APP / "core" / "store.js"


def test_the_store_exposes_a_new_session_signal():
    code = list(_code_lines(STORE))
    assert any("sessionEpoch" in l for l in code)
    assert any("newSession" in l for l in code)


def test_a_reset_announces_the_new_session_to_the_ui():
    code = list(_code_lines(SSE))
    assert any("newSession()" in l for l in code), (
        "el handler de session/RESET debe avisar de la sesión nueva; sin eso la observabilidad se queda con las "
        "filas de la sesión anterior")
