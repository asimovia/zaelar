"""voice/engine/pipeline/first_air.py — a reply that has not made a sound cannot be interrupted (V2-745).

## The session this comes from

Measured in the operator's own session `8fc3e1c9` (2026-09-21), a brand-new agent from power-on:

    +1.06 s  kickoff dispatched
    +4.04 s  reply generated («¡Hola! Soy Zaelar, tu asistente personal. ¿Cómo te llamas?») — the first
             model call of a session pays a cold handshake, TTFT 2.43 s
    +4.07 s  🎤 VAD on, `over_agent: false`   ← four seconds of silence, so he said «¿Qué pasa?»
    +4.62 s  TTSMetrics: 6.77 s of audio SYNTHESISED
    +4.63 s  bot_speech → IDLE, with no `speaking` edge anywhere before it

Six seconds of speech, generated and paid for, thrown away 30 ms after the text existed. His next two
turns were ruled ambient and the first thing he ever heard was a filler, at **+22 s**. In his words:
*«se pasará diez segundos hablando contra una pared y pensará que no [funciona]»*.

It happened again mid-conversation at +157 s: 14.05 s of audio synthesised for «Me alegra que lo veas
mejor…», never a `speaking` edge, and the sentence sat on his chat wall having never been said — the
complaint that V2-745's other half answers, on the client.

## The two rules, and why they are one object

**A barge-in is the operator cutting into something he is HEARING.** That is the whole meaning of the
gesture, and the engine already knows the difference: the VAD edge that killed the greeting carries
`over_agent: false`. So a speech handle parked here is uninterruptible until the first frame is actually
on air, and interruption is handed back the instant it is — cutting a greeting he is hearing keeps working
exactly as it did.

**The boot veil lifts when the agent can SPEAK, not when it has been BUILT.** It used to lift two phases
earlier, under a comment claiming «the greeting lands as the orb appears»; measured, the orb appeared at
+0.8 s and the greeting never came. A phase that ASSERTS warmth is not warmth. His rule: *«no deberíamos
dar acceso a la gente hasta que eso estuviera totalmente inicializado y operativo»*.

They live in one object because they are the same edge: the first audio frame both hands interruption back
and lifts the veil, and splitting them across two files is how one of them would stop firing.

## What keeps it safe

`lift()` is idempotent and can be called from anywhere, so every path that will NOT greet — a silent first
run, a duplicate job, a resumed session — lifts it at once. And the wait is BOUNDED: `arm_safety_net`
lifts it anyway after `READY_MAX_S`, because a stranded splash is worse than an early one, the same
direction the client's own 60 s net already chose. Nothing here raises: a barrier that throws is not a
barrier.
"""
from __future__ import annotations

import asyncio

from loguru import logger


#: How long the veil may wait for a first audio frame before giving up on it. Generous against the cold
#: handshake measured above (~4.6 s from kickoff to synthesis) and short enough that a dead TTS costs a
#: pause rather than a dead screen.
READY_MAX_S = 12.0


class FirstAir:
    """The first audio frame of the session: it unlocks interruption and lifts the boot veil."""

    def __init__(self, ready, emit=None) -> None:
        self._ready = ready                 # the barrier to publish once (BootChannel.ready)
        self._emit = emit
        self._handle = None                 # the speech that may not be interrupted until it sounds
        self._on_air = None                 # what to run when it does
        self.lifted = False
        self.by = ""                        # what raised it: checks · timeout · greeted · none

    # ── the greeting ───────────────────────────────────────────────────────────────────────────────
    def park(self, handle, on_air=None) -> None:
        """Hold a speech handle that is not allowed to be interrupted until it has made a sound."""
        self._handle, self._on_air = handle, on_air

    def on_speaking(self) -> None:
        """The state machine saw `speaking`: there is audio. Hand interruption back and lift the veil."""
        handle, on_air = self._handle, self._on_air
        self._handle = self._on_air = None
        if handle is not None:
            try:
                handle.allow_interruptions = True     # he can cut it now: it is a sound, not a plan
            except Exception:                         # noqa: BLE001 — already interrupted, or an old handle
                logger.debug("first_air: could not re-enable interruptions", exc_info=True)
        if callable(on_air):
            try:
                on_air()
            except Exception:                         # noqa: BLE001 — never take the session down for this
                logger.debug("first_air: on_air callback failed", exc_info=True)

    # ── the boot veil ──────────────────────────────────────────────────────────────────────────────
    def lift(self, by: str = "greeted") -> None:
        """Publish the READY barrier, once. Safe to call from every path, including the ones that
        will never greet — on those there is simply nothing to wait for. `by` says what raised it, and it is
        LOGGED: how often ready comes from the timeout instead of the checks is the number to watch."""
        if self.lifted:
            if self.by in ("timeout", "failed") and by not in ("timeout", "failed"):   # the checks DID pass, late: a timeout is upgraded, never final
                self.by = by
                self._publish_ready()
                if callable(self._emit):
                    try:
                        self._emit("brain", f"ready by {by} (after a timeout)", role="system", extra={"ready_by": by})
                    except Exception:                     # noqa: BLE001
                        logger.debug("first_air: upgrade log failed", exc_info=True)
            return
        self.lifted = True
        self.by = by
        if callable(self._emit):
            try:
                self._emit("brain", f"ready by {by}", role="system", extra={"ready_by": by})
            except Exception:                         # noqa: BLE001
                logger.debug("first_air: ready log failed", exc_info=True)
        try:
            self._publish_ready()
        except Exception:                             # noqa: BLE001
            logger.debug("first_air: ready() failed", exc_info=True)

    def _publish_ready(self) -> None:
        """A veil lifted by the timeout is not a ready pipeline: say so (`ok=False`), the client keeps the mic closed."""
        if self.by in ("timeout", "failed"):
            self._ready(ok=False)
        else:
            self._ready()

    def again(self) -> None:
        """Say ready again to a screen that joined after it was raised (a reload, a reconnect). Only once lifted."""
        if self.lifted:
            try:
                self._publish_ready()
            except Exception:                         # noqa: BLE001
                logger.debug("first_air: ready() again failed", exc_info=True)

    async def _net(self, seconds: float) -> None:
        try:
            await asyncio.sleep(seconds)
            if not self.lifted:
                if callable(self._emit):
                    self._emit("brain", f"⏱ slow start: {seconds:.0f}s and the checks have not answered yet "
                                        "(still waiting; only a failed check says not ready)", role="system")
        except asyncio.CancelledError:                # the session is being torn down
            raise
        except Exception:                             # noqa: BLE001 — a net that throws is no net
            logger.debug("first_air: safety net failed", exc_info=True)

    async def when_live(self, pending, seconds: float) -> bool:
        """Wait (bounded) for the handshakes the mouth needs — the TTS connection — then say so. True when they were
        all done; False when the wait ran out (the net lifts the veil by timeout, logged)."""
        pending = list(pending or ())
        if not pending:
            return True
        done, still = await asyncio.wait(pending, timeout=seconds)
        return not still

    def arm_safety_net(self, seconds: float = READY_MAX_S):
        """Lift the veil anyway if no audio ever arrives. Returns the task, for the caller to hold."""
        task = asyncio.get_event_loop().create_task(self._net(seconds))
        task.add_done_callback(lambda t: t.cancelled() or t.exception())
        return task
