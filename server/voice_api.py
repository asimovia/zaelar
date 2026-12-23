"""Voice HTTP API (LiveKit engine).

The WebRTC transport, ICE/TURN negotiation and the audio pipeline are owned by the LiveKit engine now
(voice/engine/ + the embedded worker + server/livekit_api.py). This module keeps only the engine-agnostic
HTTP surface the front still needs: user name, the SSE event stream (observer), debug/status panels,
the ⚙ settings + voice catalog, and client-log ingestion. No Pipecat, no /api/offer, no /api/ice-servers.
"""
import asyncio
import json
import os
import re
import time

from fastapi import APIRouter, Request
from loguru import logger
from fastapi.responses import JSONResponse, StreamingResponse
from voice.observer import (
    clear_log,
    debug_events,
    emit,
    rotate_session,
    session_info,
    subscribe,
    unsubscribe,
)

from . import reset_api as _reset_api
from . import run_api as _run_api
from . import state as S
from .canvas_api import (  # noqa: E402,F401 — V2-778 F1: moved, imported back under their names
    _live_canvas_instances, _prune_ghost_sheets, _sheet_ids_on_disk, canvas_arrange, canvas_layout, canvas_state)
from .run_api import mic_switch  # noqa: F401 — moved, imported back under its name

router = APIRouter()


def _told_on_return(dev: str, since: float) -> None:
    """A surface back after every one was gone: the return digest (`pulse/notice_return`), off the caller's thread."""
    import threading

    from nucleo.pulse import notice_return
    threading.Thread(target=notice_return.back, args=(dev, since), daemon=True, name="return-digest").start()


def _install_return() -> None:
    from voice import screens as _scr
    _scr.on_back(_told_on_return)


_install_return()
router.include_router(_run_api.router)      # /api/run*, /api/mic, /api/energy, /api/desktop/epoch
router.include_router(_reset_api.router)    # /reset, /reset/hard, /api/reset/full


@router.post("/user")
async def set_user(payload: dict):
    S.STATE["user_name"] = (payload.get("name") or "").strip()[:40]
    return JSONResponse({"name": S.STATE["user_name"]})


@router.get("/api/voices")
async def voices():
    """Voices of the CURRENT TTS provider for the active language, and the one that speaks now (`voice`, its id;
    `current`, its row). A surface changes it by saving `assistant_voice` (`POST /api/settings`), never by index.
    `rows` is what the picker draws: the name, where it is native to («Español (España)») and its gender; its header
    reads `provider_name` · `language` («Inworld · Español (España)»)."""
    from voice.engine.speech.voices import (current_voice, describe_voice, language_label, provider_name, tts_provider,
                                            voices_for)
    vs = voices_for()
    cur = current_voice()
    idx = next((i for i, v in enumerate(vs) if v["voice"] == cur), 0)
    rows = [{"voice": v["voice"], "name": v["label"], "gender": v.get("gender", ""),
             "where": describe_voice(v).removeprefix(v["label"]).strip(" ·♂♀")} for v in vs]
    return JSONResponse({"provider": tts_provider(), "voices": [v["label"] for v in vs], "current": idx, "voice": cur,
                         "ids": [v["voice"] for v in vs], "genders": [v.get("gender", "") for v in vs], "rows": rows,
                         "provider_name": provider_name(), "language": language_label()})


PREVIEW_CAP = 10   # samples a device may have SYNTHESISED per hour; a cached one is free and never counts
_previews: dict[str, list[float]] = {}


@router.post("/api/test-voice")
async def test_voice(payload: dict):
    """▶ in the voice picker: the active language's fixed short phrase in `voice` (a voice the configured provider
    offers), as WAV. Served from the phrase cache whenever it exists (`speech/ready_word.py`, one file per
    provider·voice·phrase); a miss is synthesised once by a TTS of its own, never the live session's (so never inside
    a voice turn), capped per device (`dev`), and its characters go through the metering hook, as a turn's do."""
    from fastapi.responses import FileResponse
    from i18n import runtime as _rt
    from nucleo.energy import meter_report
    import voice.engine.speech.voices as voices
    prov, voice = voices.tts_provider(), str(payload.get("voice") or "").strip()
    if not any(v["voice"] == voice for v in voices.voices_for(prov)):
        return JSONResponse({"error": "unknown voice"}, status_code=404)
    text = _rt.text("voice.preview.phrase", "Hi! This is how I sound.")
    path = voices.cached_sample(voice, text)
    if path is None:
        dev, now = str(payload.get("dev") or "?")[:80], time.monotonic()
        recent = [t for t in _previews.get(dev, []) if now - t < 3600]
        if len(recent) >= PREVIEW_CAP:
            return JSONResponse({"error": "too many samples, try again later"}, status_code=429)
        _previews[dev] = recent + [now]
        path = await voices.make_sample(voice, text)
        if path is None:
            return JSONResponse({"error": "this voice service cannot play a sample"}, status_code=502)
        meter_report.report_tts_usage(characters=len(text), provider=prov)   # the metering hook, explicit
    return FileResponse(path, media_type="audio/wav")


@router.get("/events")
async def events(dev: str = "", wake: str = "", tz: str = "", client: str = "", auto: str = "", at: str = "",
                 tab: str = "", ui: str = "", b: str = "", shell: str = "", mode: str = ""):
    # V2-792 — the stream says WHICH SCREEN it feeds (`?dev=`, the frontend's `api.js::DEVICE`). It is how the server
    # knows a second screen is open; the events themselves stay the same for every surface (each one filters).
    # INI-042 #54 — and the zone that screen lives in (`?tz=`, IANA): his time zone, for every local time the engine says;
    # kept only from his own screen — never from one a harness tag (`?client=`) or a program (`?auto=1`) opened.
    from config import settings as _settings
    from voice import screens as _screens
    _settings.note_zone(tz, client=client, automated=auto == "1")   # never raises: a zone it cannot read changes nothing
    from update import client as _ui   # INI-102-T21: what this screen says it runs, at open or reconnect — or nothing
    _ui.declared(at=at, dev=dev, tab=tab, ui=ui, b=b, shell=shell, mode=mode)
    q = subscribe()

    async def gen():
        _screens.attach(dev)          # inside the generator, so the `finally` that detaches is guaranteed to pair it
        if wake == "1":
            _screens.touched(dev)     # V2-872: the tab reopened on a gesture — a person, so the idle stop counts it as input
        try:
            # V2-969: the hello brings his timeout (0 = this engine never sleeps): how long a touch keeps it awake.
            from nucleo import idle_stop as _idle
            hello = {'kind': 'session', 'label': 'SSE', 'voice_dev': _screens.holder(), 'idle_min': _idle.window_min()}
            yield f"data: {json.dumps(hello)}\n\n"
            try:
                from nucleo.pulse import notices as _notices   # V2-796: what no channel could take is shown here
                _notices.drain_to_screen(dev)
            except Exception as e:  # noqa: BLE001 — a ledger hiccup never costs the stream
                logger.warning(f"events: owed notices not drained: {e!r}")
            while True:
                ev = await q.get()
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        finally:
            unsubscribe(q)
            _screens.detach(dev)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/api/debug")
async def debug(kind: str = "", limit: int = 0):
    """Everything that happened this session: voice/turn edges, transcripts, brain prompts/replies, latencies,
    silences, TTS, errors. Filter with ?kind=brain|transcript|error|… and tail with ?limit=N."""
    return JSONResponse({"session": session_info(), "events": debug_events(kind, limit)})


@router.get("/api/debug/stacks")
async def debug_stacks():
    """Every thread's stack + every asyncio task (with await stack) of each registered loop — the question
    «where exactly is this coroutine parked?» answered by the live process itself. Born for the 2026-08-31
    playout wedge (speech synthesized, never played, no exception); see `voice/debug_stacks.py`."""
    from voice import debug_stacks as _stacks
    return JSONResponse(_stacks.collect())


@router.get("/api/debug/loop")
async def debug_loop():
    """The body's own event loop as it measures itself (`nucleo/pulse/loop_lag`): the last reading, the worst, the
    last stall and the seconds lost to stalls — «was it the host that stopped?» answered by the process (E0)."""
    from nucleo.pulse import loop_lag as _loop_lag
    from memory import api as _memory
    return JSONResponse({**_loop_lag.status(), "db_lock": _memory.lock_status()})


@router.get("/api/debug/conversation/{session}")
async def debug_conversation(session: str):
    """The proof of a session switched to the conversation manager (V2-941): who opened its turns, and the exit gate
    over it. Reads only — and reads nothing while no session is switched on: the manager's host is not loaded."""
    import sys
    proof = sys.modules.get("nucleo.conversation_host.proof")
    if proof is None:
        return JSONResponse({"session": session, "on": False})
    if session == "me":                     # this installation's account; resolving it may read the database
        import asyncio
        from nucleo.conversation_host import boot
        session = await asyncio.to_thread(boot.account)
    return JSONResponse(proof.report(session))


@router.post("/api/debug/conversation/reset")
async def debug_conversation_reset():
    """A disposable engine's reset between two isolated test conversations (`conversation_host.sandbox`). Refused
    unless this engine is a sandbox: on a real account the conversation goes on across sessions, as it should. The
    conversation is closed, then the memory's queue drains, so a write of the case before cannot land after its reset."""
    import asyncio
    from nucleo.conversation_host import sandbox
    if not sandbox.is_sandbox():
        return JSONResponse({"ok": False, "reason": "not a sandbox"}, status_code=403)
    from memory import api as _memory
    await asyncio.to_thread(sandbox.close)              # the conversation stopped, THEN its last writes drain
    if not await _memory.drain(10.0):
        return JSONResponse({"ok": False, "reason": "the memory queue did not drain"}, status_code=503)
    return JSONResponse({"ok": True, **await asyncio.to_thread(sandbox.reset)})


@router.get("/api/status")
async def status():
    """SYSTEM STATUS for the ⓘ panel: is the brain up, is voice live, are the external APIs (LLM/STT/TTS) healthy or
    out of credit, is the cluster connected. Each item is {key,label,state,detail}; `state` ∈ ok|warn|error|off.
    `overall` is the worst of them (drives the top icon: green/amber/red-blink). Credit/outage errors come from the
    reactive health guard (voice/health_state.py) — we can't poll a balance, so we surface the LAST real failure.
    Voice data (STT/TTS provider) now comes from the LiveKit engine (voice/engine/core/config.py SETTINGS)."""
    from voice import health_state
    from voice.engine.core.config import SETTINGS
    from . import active

    def has(*keys):
        return any(os.getenv(k) for k in keys)

    # A network error is re-checked against the network before anything reads it (see `nucleo/net_probe.py`).
    try:
        from nucleo import net_probe
        await asyncio.to_thread(health_state.revalidate_network, net_probe.back)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"status: network revalidation skipped: {e}")

    # V2-778 F1 — the brain, the voice and its providers in the status live in `server/voice_status.py`.
    _blk = await _vstatus.brain_and_voice(
        SETTINGS=SETTINGS,
        active=active,
        has=has,
        health_state=health_state,
    )
    if 'brain' in _blk:
        brain = _blk['brain']
    if 'items' in _blk:
        items = _blk['items']

    # ── Memory · write HEART (V2-066, operator request: no banner, only the status ◉) ─────────────────────────
    # V2-778 F1 — the rest of the status and its overall light live in `server/voice_status.py`.
    _blk = await _vstatus.the_rest_and_the_light(
        SETTINGS=SETTINGS,
        brain=brain,
        has=has,
        health_state=health_state,
        items=items,
    )
    if 'overall' in _blk:
        overall = _blk['overall']
    return JSONResponse({"overall": overall, "items": items})


@router.get("/api/settings")
async def get_settings():
    """The ⚙ config panel: current values + option lists for the swappable knobs (STT/TTS/voice/language/brain)."""
    from config.settings import effective
    return JSONResponse(effective())


@router.post("/api/settings")
async def post_settings(payload: dict):
    """Set knobs BY HAND (no file editing). Persists overrides + applies to env; tells the front what to reconnect."""
    from config.settings import update
    return JSONResponse(update(payload or {}))


@router.get("/api/stt-mode")
async def stt_mode():
    """On the LiveKit engine, STT is ALWAYS server-side (no browser Web Speech path). The front keeps the endpoint
    for compatibility; it now always reports mode=server + the configured language."""
    from voice.engine.core.config import SETTINGS
    lang = SETTINGS.language or os.getenv("ZAELAR_LANGUAGE", "en")
    return JSONResponse({"mode": "server", "lang": lang})


_KIND = re.compile(r"[a-z0-9_:.+-]{1,40}")


def trace_row(row) -> dict:
    """A row of the client audio trace (`frontend/app/services/audio-trace.js`) as it may be kept: kind-named fields
    holding a number, a boolean or a short lowercase kind — anything else (a device's name above all) is dropped."""
    ok = lambda v: (isinstance(v, (bool, int, float)) and v == v and abs(v) < 1e15) or (isinstance(v, str) and _KIND.fullmatch(v))
    return {k: v for k, v in list(row.items())[:40] if _KIND.fullmatch(str(k)) and ok(v)} if isinstance(row, dict) else {}


@router.post("/api/client-log")
async def client_log(payload: dict):
    """Browser-side diagnostics into the SAME debug stream (so /debug shows the mic device, muted state and the
    measured browser-side RMS). This is how we tell apart 'mic captures silence in the browser' from server issues."""
    label = str(payload.get("label", "client"))[:80]
    text = str(payload.get("text", ""))[:300]
    extra = {k: payload[k] for k in ("device", "muted", "enabled", "state", "rms", "raw", "dev", "verdict", "cos", "dur",
                                     "ms", "calib", "peak_rms", "start_floor", "ready_ms") if k in payload}
    if "trace" in payload:                    # the client's audio row, under its own field: `trace` is the flow's id
        extra["audio"] = trace_row(payload["trace"])
    return JSONResponse(emit("client", label, text=text, extra=extra))


@router.post("/api/ui-event")
async def ui_event(payload: dict):
    """V2-039 — AUDIT of what happens in the frontend, on the SAME timeline as FlashBrain and worker orders. Two
    different things enter here and are distinguished by `src`:

    - **`src="user"`** (default): what the operator DOES — taps on orb/TopBar icons (kind="ui") and manual widget
      geometry (move/resize, kind="widget").
    - **`src="frontend"`** (2026-08-10): STATE TRANSITIONS from the client itself — the agent moves to
      `live`/`stalled`, the mic analyzer opens/releases, the bot audio track attaches/detaches, the tab goes to the
      background. They are not activity, they are state: few events and only when something really changes. Without
      them, a DOWN agent painted as live, a zombie speaker, or a mic that is not released leave no line at all (the
      log only had the operator INTENTION, `orb:power`, not reality).

    - **`kind="ui_box"`** (2026-11-24): what the screen DREW in a box of its own on the chat wall or on a task's
      entry — a task's question put, changed, closed, or turned into its receipt once he answered — with `where`,
      `task`, `ask`, `op`, `outcome` and the box's words. Its own kind so the visor and the Master can hide it.

    Best-effort: this can never break the frontend reporting it."""
    kind = str((payload or {}).get("kind") or "ui")
    if kind not in ("ui", "widget", "ui_box"):
        kind = "ui"
    label = str((payload or {}).get("action") or (payload or {}).get("label") or "")[:60]
    src = str((payload or {}).get("src") or "user")
    extra = {"src": src if src in ("user", "frontend") else "user"}
    wid = (payload or {}).get("id")
    if wid:
        extra["id"] = str(wid).split("::", 1)[0].strip().lower()
    # `prev`/`reason`/`cause` make a transition READABLE: which state it came from and why it moved. Without them,
    # `agent:state stalled` does not say whether we came from `live` (it fell) or from `starting` (it never came up).
    for k in ("where", "state", "detail", "prev", "reason", "cause", "dev", "task", "ask", "op", "outcome"):
        v = (payload or {}).get(k)
        if v is not None:
            extra[k] = str(v)[:120]
    text = str((payload or {}).get("text") or "")[:300] if kind == "ui_box" else ""
    if extra["src"] == "frontend":
        # A client STATE transition (the tab went to the foreground, the agent state moved) is not a person doing
        # anything: it must not keep a hosted engine awake nor count as a session's activity (`paced`).
        from observability.identity import paced
        with paced():
            return JSONResponse(emit(kind, label, text=text, extra=extra))
    return JSONResponse(emit(kind, label, text=text, extra=extra))


def open_instances() -> list[str]:
    """The OPEN cards of the screen of the turn with their FULL id (`results::t7`), top layer first
    (`screen_doc.canvas`): «close the results» with two sheets open is a question about CARDS (V2-259 F3). Process
    state: after a restart it is empty until the screen's first report, and an empty list means «I don't know» — the
    caller falls back to the usual behaviour instead of inventing an ambiguity."""
    from widgets import screen_doc
    c = screen_doc.canvas()
    return list(c.open) if c else []

from server import voice_status as _vstatus  # noqa: E402 — V2-778 F1, reads this module back
