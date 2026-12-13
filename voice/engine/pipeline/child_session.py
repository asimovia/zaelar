"""child_session.py — the voice session as it runs in its OWN process (V2-891).

The same `AgentSession` the embedded entrypoint (`agent.py::entrypoint`) builds — the same VAD, ear, mouth, turn
handling, barge-in tuning, preemptive generation, figures made speakable, lead-in segment, first-air veil — with
one difference: every fact the brain reads is HANDED to the body instead of written into this process's modules.

  · his VAD edges, transcripts, the agent's derived state, the conversation items, the room's data packets
    (PTT, the wake word, mute, the 🔊 toggle, typed lines), metrics, errors, the preflight end of turn and the
    session's open/close → `body_link.send(...)`, replayed by the body through the SAME handlers
    (`voice/remote_session.py` → `agent_events.*`) against a session that answers over HTTP;
  · the reply's text ← the body's turn stream (`remote_brain.remote_llm_node`);
  · what the body asks of this session (speak, reply to a typed line, mute, clear a discarded turn, re-point the
    voice, close) → the control routes of `child.py`, on this process's worker port.

What stays HERE because it is the room's: the boot channel (topic vl2) and the first-air veil, the mic recorder,
the reply-wall tee of what the mouth was fed, the speech-id aliases of what the body asked to say.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time

from livekit.agents import AgentSession, JobContext

from . import body_link
from . import reply_wall as _reply_wall
from ..core.config import SETTINGS
from ..core.state import State, StateMachine

logger = logging.getLogger("zaelar.voice-process")

#: How long the readiness checks (the TTS handshake) may take before ready is raised by timeout instead (logged).
READY_WAIT_S = 120.0     # how long the engine keeps asking the mouth; it is NOT a verdict: only a failed handshake says not ready
#                          (a screen shows its own error at 45 s and a late ready clears it)

#: The live session of this process, for the control routes (`child.py`). One at a time (`take`).
LIVE: dict = dict(session=None, ctx=None, loop=None, aliases={}, room="", started=0.0, sessions=0, conv_says=set())


def alias_of(speech_id: str) -> str:
    """The body's own name for a speech it asked for (`/voice/say`), else LiveKit's id."""
    sid = str(speech_id or "")
    return LIVE["aliases"].get(sid, sid)


def input_of(room) -> dict:
    """The input the person's device declares on its participant — what KIND of mic, at what rate, through which
    route (`zaelar.mic`, `zaelar.rate`, `zaelar.route`: built-in · bluetooth · wired) — or `unknown`. A value that is
    not a kind (an older client sent the capture's label, often a person's name) is never kept: `unknown`."""
    for p in (getattr(room, "remote_participants", None) or {}).values():
        a = dict(getattr(p, "attributes", None) or {})
        if any(k.startswith("zaelar.") for k in a):
            kind = lambda v: v if re.fullmatch(r"[a-z0-9_.:+-]{1,40}", v) else "unknown"
            return {k: kind(str(a.get(f"zaelar.{k}") or "unknown")) for k in ("mic", "rate", "route")}
    return {"mic": "unknown", "rate": "unknown", "route": "unknown"}


def _job(ctx) -> str:
    return str(getattr(getattr(ctx, "job", None), "id", "") or "")


def take(ctx, session, loop) -> None:
    """ONE live room per voice process: the session starting for `ctx` becomes the live one and the one it replaces is
    shut down on its own loop (a job is a thread). A page that died cannot close its room; its close reaches the body
    marked `superseded`, with its job, and touches nothing of the new room (`remote_session._closed`)."""
    old_ctx, old_loop, old_session = LIVE.get("ctx"), LIVE.get("loop"), LIVE.get("session")
    LIVE.update(session=session, ctx=ctx, loop=loop, room=ctx.room.name, started=time.time(),
                sessions=LIVE["sessions"] + 1)
    if old_ctx is None or old_ctx is ctx:
        return
    if old_session is not None:
        old_session._zaelar_superseded = True
    from voice.observer import emit as _emit
    _emit("session", "superseded room shut down", role="system",
          extra={"room": old_ctx.room.name, "by_room": ctx.room.name})
    try:                                         # the old job may be ending on its own: never the new one's failure
        if old_loop is not None and old_loop is not loop and not old_loop.is_closed():
            old_loop.call_soon_threadsafe(old_ctx.shutdown, "superseded")
        else:
            old_ctx.shutdown(reason="superseded")
    except Exception as e:  # noqa: BLE001
        logger.warning("superseded room not shut down: %r", e)


def announce(ctx, link, fact: dict) -> bool:
    """«session started» — only while `ctx` is still the live job: a job replaced while its session was starting
    stays unannounced, so its late start never makes the body take it for the live room (and its close empty it)."""
    if LIVE.get("ctx") is not ctx:
        return False
    link.send({"k": "session", "what": "started", "room": ctx.room.name, "job": _job(ctx), **fact})
    return True


def _metric_fields(m) -> dict:
    out = {"type": type(m).__name__}
    for attr in ("ttft", "duration", "ttfb", "end_of_utterance_delay", "audio_duration", "characters_count",
                 "speech_id"):
        v = getattr(m, attr, None)
        if isinstance(v, (int, float, str)):
            out[attr] = alias_of(v) if attr == "speech_id" else v
    fam = {"STTMetrics": "stt", "TTSMetrics": "tts"}.get(out["type"])
    if fam:   # V2-896 P1-1 — who produced it is known HERE (the adapter lives in this process); the body bills it
        from ..speech import relay
        out["provider"] = relay.provider_for(fam, m, getattr(SETTINGS, f"{fam}_provider"))
    return out


async def entrypoint(ctx: JobContext) -> None:
    from . import agent as _ag
    from .first_air import FirstAir
    from .instrument import BootChannel, tapped_vad
    from ..speech import build_stt, build_tts, build_turn_detection, build_vad
    from .remote_brain import RemoteBrainLLM
    from voice.observer import emit as _emit

    link = body_link.get()
    _ag._before_connect()
    _ag._warm_tts(ctx)                         # the TTS handshake overlaps the room connect, not the greeting
    await ctx.connect()
    session_id = time.strftime("%Y%m%d-%H%M%S", time.localtime())
    boot = BootChannel(ctx.room, session_id)

    ud = ctx.proc.userdata
    vad_plain = ud.get("vad") or build_vad()
    stt = ud.get("stt") or build_stt(vad=vad_plain)
    tts = ud.get("tts") or build_tts()
    try:
        from ..speech import live_tts as _live_tts
        _live_tts.attach(tts, SETTINGS.tts_provider)
        _live_tts.apply_current()
    except Exception as e:  # noqa: BLE001
        logger.warning("live_tts: could not register the live TTS (%s)", e)
    turn_detection = build_turn_detection() or "vad"
    from ..speech.stt import deepgram as _dg_stt
    _flux = _dg_stt.flux_active()
    if _flux:
        turn_detection = "stt"
    vad_session = tapped_vad(vad_plain, boot) if boot.recording else vad_plain
    _endpointing = _ag._endpointing_opts()
    if _flux:
        _endpointing = {**_endpointing, "min_delay": SETTINGS.stt_flux_min_delay}
    from . import agent_events as _ae
    _interruption = _ae._int_kwargs()
    from . import ear_tap
    conv = await _conv(link, ctx.room, _flux)
    if conv["conv"] and ear_tap.titular(stt) is None:    # fail closed: an ear it cannot tap hears nothing
        conv = {"conv": False, "conv_by": conv["conv_by"], "conv_why": "the ear cannot tap the provider's messages"}
    tap = ear_tap.Tap(ear_tap.ENDPOINT, link.send_ear) if conv["conv"] else None
    if tap is not None:                        # a session of the manager: its ear hears, LiveKit opens no turn
        stt, vad_session = ear_tap.install_stt(stt, tap), ear_tap.tap_vad(vad_session, tap)
        tap.on_turn = lambda m: _emit("stt", "turn input", role="user", extra={**m, **input_of(ctx.room)})
        ctx.add_shutdown_callback(_untap(stt))

    _emit("worker_start", "motor de voz arriba (proceso propio)", role="system",
          extra={"profile": SETTINGS.profile, "stt": SETTINGS.stt_provider, "llm_provider": "remote",
                 "tts": SETTINGS.tts_provider, "turn": SETTINGS.turn_provider, "process": "voice",
                 **{f"endpoint_{k}": v for k, v in _endpointing.items()}})

    handling = {"turn_detection": turn_detection, "endpointing": _endpointing, "interruption": _interruption,
                "preemptive_generation": {"enabled": SETTINGS.preemptive_generation}}
    # The manager is the only path (INI-078 F2): LiveKit opens no turn of its own, ever. With no ear it may tap (the
    # manager refused, or the provider has no streaming turns) nothing is heard: the body put the reason on his screen.
    session = AgentSession(vad=vad_session, stt=stt, llm=RemoteBrainLLM(), tts=tts,
                           turn_handling=ear_tap.manual(handling))
    if tap is not None:
        _wire_ear(session, tap, _interruption)

    air = session._zaelar_air = FirstAir(ready=boot.ready, emit=_emit)   # the room's handlers reach it by the session
    # A screen that joins AFTER ready (reload, reconnect) never saw it: say it again to the room, the word is not
    # repeated (it is said once, at the instant ready is first raised).
    ctx.room.on("participant_connected", lambda _p: air.again())

    def _on_state(state: State) -> None:
        if state.value == "speaking":
            air.on_speaking()
        link.send({"k": "state", "state": state.value})

    sm = StateMachine(on_change=_on_state)

    _wire(session, ctx, link, sm, _emit, tts, boot)

    from .zaelar_agent import ChildAgent
    from ..core import langs
    agent = ChildAgent(instructions=SETTINGS.system_prompt + " " + langs.current_language().reply_directive)
    try:
        from voice import lag as _lag
        _lag.watch()                             # THIS loop is the voice's: its lag and the SDK's delays go to the body
    except Exception as e:  # noqa: BLE001
        logger.warning("lag watch not installed (%s)", e)
    take(ctx, session, asyncio.get_running_loop())
    await session.start(room=ctx.room, agent=agent, **_ag._session_start_opts())
    logger.info("Session started (voice process).")
    if not announce(ctx, link, {"session_id": session_id, "stt": SETTINGS.stt_provider, "tts": SETTINGS.tts_provider,
                                **conv}):
        return                                   # replaced while starting: its shutdown is under way

    async def _down(*_a) -> None:
        link.send({"k": "session", "what": "transport_down", "room": ctx.room.name, "job": _job(ctx)})
    ctx.add_shutdown_callback(_down)

    boot.boot("memoria")
    await asyncio.sleep(0.25)
    boot.boot("reflejo")
    await asyncio.sleep(0.25)
    air.arm_safety_net()

    # The kickoff is the BODY's decision (memory, the typed line waiting, a room greeted seconds ago): it answers
    # with the instruction to greet, or nothing. No answer → no greeting: a greeting built without the memory is the
    # «hello, what do you need?» in the middle of a conversation that the decision exists to prevent.
    ahead = await link.ahead()               # «session started» rides WITH the question: the body reads it first
    decision = await link.post("/api/voice/child/kickoff", {"room": ctx.room.name, "events": ahead}, timeout_s=8.0)
    if not decision:
        link.back(ahead)                     # the body never answered: the facts return to the front of the line
    from .remote_brain import apply_env
    apply_env(decision.get("env"))
    text = str(decision.get("greet") or "")
    if not text:
        await _ready_and_word(air, session, tts, ctx)
        return
    await _greet(air, session, text)


async def _greet(air, session, text: str) -> None:
    """The greeting, and the barrier behind it: its first sound lifts it; a greeting that never sounds (or fails) is
    judged by the MOUTH — live → ready, not live → not ready — so a mute greeting never strands the screen."""
    greeting = session.generate_reply(user_input=text, allow_interruptions=False)
    air.park(greeting, on_air=air.lift)
    try:
        await greeting
    except Exception as _err:  # noqa: BLE001 — a greeting that failed is not a pipeline that failed: the mouth decides
        logger.debug(f"{__name__}: greeting failed: {_err!r}")
    if not air.lifted:
        await _lift_by_mouth(air)


async def _lift_by_mouth(air) -> bool:
    """Raise the barrier from what the mouth actually did: handshake done → ready; handshake FAILED (a task that
    errored or was cancelled) → `failed` (`ok:false`); still pending → nothing is raised (a slow start is not a
    failure; the screen stays «connecting» and its own ceiling speaks). True when the mouth is up."""
    from ..speech import tts as _tts_mod
    pending = list(_tts_mod.pending_prewarm() or ())
    if not await air.when_live(pending, READY_WAIT_S):
        return False
    if any(t.cancelled() or t.exception() for t in pending):
        air.lift("failed")
        return False
    air.lift("checks")
    return True


async def _ready_and_word(air, session, tts, ctx) -> None:
    """The session is READY when its mouth is live (the TTS handshake done) after its ears (the session started) and
    its manager answered (`_conv`, awaited above): ONE signal, raised once, and the instant it is raised the ready word
    sounds — a pool word at random, never a turn, never history (`speech/ready_word.py`). A wait that runs out raises
    it by timeout, and that is logged (`FirstAir.lift`)."""
    from ..speech import ready_word, voices
    from ..core import langs
    if not await _lift_by_mouth(air):
        return                                       # the mouth failed or is still coming up: no word, the mic stays closed
    words = getattr(langs.current_language(), "ready_words", ()) or ()
    provider, voice = SETTINGS.tts_provider, voices.selected_voice() or ""
    got = await ready_word.play(session, tts, words, provider, voice)
    from voice.observer import emit as _emit
    _emit("brain", f"ready word: {got.get('word') or '—'} ({got['source']})", role="system",
          extra={"ready_word": got.get("word", ""), "source": got["source"], "ready_by": air.by})
    if got.get("fill"):                              # a miss spoke live: keep it for the next start
        asyncio.ensure_future(ready_word.store(tts, provider, voice, got["fill"]))


async def _conv(link, room, flux: bool) -> dict:
    """Does this session go by the conversation manager? The body's switch decides (`/api/voice/child/conv`, the room's
    own flag first); the manager's ear hears the streaming provider's turns, so without them the answer is no, and
    says why. What is returned is what this process builds, and it rides «session started»."""
    from . import ear_tap
    got = await link.post("/api/voice/child/conv",
                          {"room": room.name, "flag": ear_tap.flag_of(getattr(room, "metadata", "") or "")},
                          timeout_s=5.0) or {}
    by = str(got.get("by") or "")
    if not got:                                # the body did not answer in time: nothing is heard, and said
        logger.warning("the body did not answer whether the conversation may run: this session hears nothing")
        return {"conv": False, "conv_by": "", "conv_why": "the body did not answer in time"}
    if not got.get("on"):
        return {"conv": False, "conv_by": by, "conv_why": str(got.get("why") or "")}
    if not flux:
        return {"conv": False, "conv_by": by, "conv_why": "the manager's ear needs the streaming provider's turns"}
    return {"conv": True, "conv_by": by}


def _wire_ear(session, tap, interruption: dict) -> None:
    """The manager's ear on the built session: the turn cleared after each end (never committed), the local cut rule,
    our playback."""
    from . import agent_events as _ae
    tap.on_end = session.clear_user_turn     # never committed: his words went to the manager's ear
    LIVE["tap"] = session._zaelar_tap = tap
    session._zaelar_manager_ear = True       # closing the mic clears, never commits (`agent_events.set_ear`)
    commit = session.commit_user_turn

    def counted(*a, **kw):                   # a commit that still happens anywhere is counted where it happens
        body_link.get().send({"k": "proof", "counter": "commit_user_turn"})
        return commit(*a, **kw)
    session.commit_user_turn = counted
    tap.min_barge_ms = int(1000 * float(interruption.get("min_duration", 0.5) or 0.5))
    tap.on_barge = lambda: _ae.cut_current_speech(session)   # the local rule: his voice cuts ours
    session.on("agent_state_changed", lambda ev: tap.playback(getattr(ev.new_state, "value", ev.new_state)
                                                               == "speaking"))


def _untap(stt):
    """The job's end gives the warm STT back untapped: the next session may not be the manager's."""
    async def _done(*_a) -> None:
        from . import ear_tap
        ear_tap.uninstall(stt)
    return _done


def _wire(session, ctx, link, sm, _emit, tts, boot) -> None:
    """The session's and the room's events → the body (`body_link.send`), each one the fact the handler of
    the same name reads (`agent_events.*` replays it there). What stays here is the room's own: the reply-wall tee on
    a dead synthesis, the speech-id aliases, the live-TTS handle, the boot channel."""
    from . import agent_events as _ae
    @session.on("agent_state_changed")
    def _on_agent_state(ev) -> None:
        sm.on_agent_state(ev.new_state)

    @session.on("user_state_changed")
    def _on_user_state(ev) -> None:
        sm.on_user_state(ev.new_state)
        link.send({"k": "user_state", "state": getattr(ev.new_state, "value", ev.new_state)})

    @session.on("user_input_transcribed")
    def _on_transcript(ev) -> None:
        link.send({"k": "transcript", "final": bool(ev.is_final), "text": ev.transcript})
        tap = LIVE.get("tap")
        if tap is not None and ev.is_final:
            tap.final_transcript(ev.transcript)   # only while the titular is down: the stand-in's finals

    @session.on("conversation_item_added")
    def _on_item(ev) -> None:
        item = ev.item
        role, text = getattr(item, "role", None), getattr(item, "text_content", None)
        _h = _ae._speech_of_this_task()
        if str(getattr(_h, "id", "")) in LIVE["conv_says"]:
            return                               # a line of the manager's: it keeps its own record of what sounded
        link.send({"k": "item", "role": role, "text": text, "speech_id": alias_of(getattr(_h, "id", "")),
                   "surfaced": bool(text) and _reply_wall.already_surfaced(text)})

    @session.on("agent_false_interruption")
    def _on_false(ev) -> None:
        link.send({"k": "false_interruption", "resumed": bool(getattr(ev, "resumed", False))})

    @session.on("overlapping_speech")
    def _on_overlap(ev) -> None:
        link.send({"k": "overlap", "is_interruption": bool(getattr(ev, "is_interruption", False))})

    @session.on("metrics_collected")
    def _on_metrics(ev) -> None:
        link.send({"k": "metrics", **_metric_fields(ev.metrics)})

    @session.on("error")
    def _on_error(ev) -> None:
        _err = getattr(ev, "error", ev)
        _emit("error", "⚠️ " + str(_err)[:200], role="system")
        logger.error("session error: %s", _err)
        if _reply_wall.is_tts_dead(_err):
            _reply_wall.surface(_emit)

    @ctx.room.on("data_received")
    def _on_data(packet) -> None:
        topic = getattr(packet, "topic", None)
        try:
            raw = base64.b64encode(bytes(packet.data)).decode("ascii")
        except Exception as _swallowed:  # noqa: BLE001
            logger.debug(f"{__name__}: {_swallowed!r}")   # said, never silent (the ratchet)
            return
        link.send({"k": "data", "topic": topic, "data": raw})
        if topic == "zaelar-ready":                      # a screen asks for the barrier (it joined after it was raised)
            _air = getattr(session, "_zaelar_air", None)
            if _air is not None:
                _air.again()
            return
        tap = getattr(session, "_zaelar_tap", None)
        if topic == "zaelar-tap" and tap is not None:   # the device's capture stopped delivering, or delivers again
            try:
                tap.capture(json.loads(bytes(packet.data)).get("capture") == "paused")
            except Exception as _swallowed:  # noqa: BLE001
                logger.debug(f"{__name__}: {_swallowed!r}")   # said, never silent (the ratchet)

    @session.on("close")
    def _on_close(ev) -> None:
        err = getattr(ev, "error", None)
        _r = getattr(ev, "reason", None)
        cause = "superseded" if getattr(session, "_zaelar_superseded", False) else str(getattr(_r, "value", _r) or "")
        link.send({"k": "session", "what": "closed", "room": ctx.room.name, "job": _job(ctx), "cause": cause[:40],
                   "error": str(err)[:300] if err else ""})
        if LIVE["session"] is session:
            LIVE.update(session=None, ctx=None, loop=None)
            LIVE["aliases"].clear()
            LIVE["conv_says"].clear()
            LIVE["tap"] = None
        try:
            from ..speech import live_tts as _lt
            _lt.detach(tts)
        except Exception as _swallowed:  # noqa: BLE001
            logger.debug(f"{__name__}: {_swallowed!r}")   # said, never silent (the ratchet)
        boot.close()
