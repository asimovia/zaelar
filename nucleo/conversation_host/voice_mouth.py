"""The `Mouth` port's VOICE half (V2-941, v3.1 §1.7, B9): one primitive, the voice process's `/voice/say`.

A line ordered on the voice channel, in a session of the manager, is said through the live session's client with the
manager's `say_id` as its alias and `conv` set — so the voice process reads back how much of it SOUNDED
(`spoken_chars`, from the speech's own chat item, cut to what played) and keeps it off the old turn's record. The
acks reach the conversation in its own thread (`entry.ack`): its first line is `SayStarted`; its `done` is
`SayEnded` — `cut` when it was interrupted, `played` when not, with `spoken_chars` as what was heard
(`agent_estimate`); an error, a lost connection or no `done` is `unknown`, never «heard». A stop is the same door with
`cut` and no text. With no voice session of the manager there is no voice half: the line is shown, as before.

The voice process knows what it SPOKE, not what the speaker let out. The holder's surface says that in its heartbeat
(`speaker`: «ok», «muted» or the reason it cannot sound — paused, interrupted, blocked…). A line spoken while that
verdict was not «ok», or turned bad during it, keeps its outcome and what it spoke — the agent never forgets what it
said, and on iOS the element may well have carried it — and carries the verdict as an ANNOTATION (`speaker`) on its
end, for the record and the observability. Withholding «it sounded» is the channel's (`speaker_open`), not this.
The verdict's grain is the heartbeat's (~4 s).
"""
from __future__ import annotations

import asyncio
import time

from conversation.mouth import SayEnded, SayStarted


def _now() -> int:
    return int(time.time() * 1000)


_SPEAKER: dict = {"verdict": None, "bad_ms": 0}


def speaker(verdict) -> None:
    """The voice holder's speaker, from its heartbeat: «ok», a reason it cannot sound, or None (not reported)."""
    v = str(verdict)[:40] if isinstance(verdict, str) and verdict else None
    _SPEAKER["verdict"] = v
    if v is not None and v != "ok":
        _SPEAKER["bad_ms"] = _now()


def speaker_note(start_ms: int) -> str | None:
    """The annotation for a line that began at `start_ms`: None when unreported or «ok» all along; else the verdict
    now, or «bad_during» when it was bad during the line and is «ok» again."""
    v = _SPEAKER["verdict"]
    if v is None or (v == "ok" and _SPEAKER["bad_ms"] < start_ms):
        return None
    return v if v != "ok" else "bad_during"


def _live():
    """The live session's client when it is a session of the manager, else None."""
    from voice import remote_session as rs
    sess, cl = rs._M.get("session"), rs._M.get("client")
    d = getattr(sess, "_conversation_switch", None)
    if sess is None or cl is None or d is None or not d.on or getattr(cl, "_loop", None) is None:
        return None
    return cl


def speak(order, ack) -> bool:
    """Start saying `order` on the voice; `ack(signal)` hands each ack to the conversation. False: no voice half."""
    cl = _live()
    if cl is None:
        return False
    payload = {"text": order.text, "alias": order.say_id, "conv": True, "allow_interruptions": True}
    from nucleo.conversation_host import guards
    from voice import attention
    guards.said(order.text)                    # what the echo guard compares his next words against
    attention.note_reply(order.text)           # our reply sizes the window it re-anchors when it ends
    if not getattr(order, "notice_key", None):  # our ANSWER to a turn of his re-anchors the window as it starts: a
        attention.note_directed()               # reply that took longer than the window to begin never leaves his
                                                # next sentence `not_addressed` (the old turn does it at every chunk)

    sounded: list[str] = []                     # what sounded of it, for the echo guard (its tail)

    async def play() -> SayEnded | None:
        started, t0 = False, _now()
        try:
            payload["env"] = cl.env_diff()
            async for line in cl.say_stream(payload):
                if not started and "id" in line and not line.get("done"):
                    started = True
                    ack(SayStarted(order.say_id, _now()))
                if line.get("done"):
                    if line.get("error"):
                        break
                    n = int(line.get("spoken_chars") or 0)
                    from conversation.mouth.say import heard_words
                    sounded.append(heard_words(order.text, n))
                    return SayEnded(order.say_id, "cut" if line.get("interrupted") else "played",
                                    n, _now(), order.endpoint, "agent_estimate", speaker_note(t0))
        except Exception as e:  # noqa: BLE001 — a line whose end was never heard is «unknown», said, never «heard»
            from voice import observer
            observer.emit("alert", "a line of the manager's voice ended unheard", text=repr(e)[:200])

    def finished(future) -> None:
        # The scheduled producer owns exactly one terminal, even if cancelled before its first instruction.
        end = None if future.cancelled() or future.exception() else future.result()
        try:
            ack(end or SayEnded(order.say_id, "unknown", None, _now(), order.endpoint, "unknown"))
        finally:
            guards.ended(heard=sounded[0] if sounded else None)

    asyncio.run_coroutine_threadsafe(play(), cl._loop).add_done_callback(finished)
    return True


def live() -> bool:
    """Is there a live voice session of the manager to say something on?"""
    return _live() is not None


async def passage(text: str) -> str | None:
    """Say one passage of a text a CARD reads aloud (a document, INI-042 H3 — never a line of ours: no `says` row) on the
    live voice, as our lines are said: never begun over his voice, fed to the echo guard, cut by his voice or a stop.
    «played», «cut», «his_voice» (he is speaking: not begun), or None (no voice, or its end never heard)."""
    from voice import attention
    cl = _live()
    if cl is None:
        return None
    if attention._speaking(time.time()):
        return "his_voice"
    return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(_passage(cl, text), cl._loop))


async def _passage(cl, text: str) -> str | None:
    from nucleo.conversation_host import guards
    guards.said(text)                          # what the echo guard compares his next words against
    heard = None
    try:
        async for line in cl.say_stream({"text": text, "conv": True, "allow_interruptions": True,
                                         "env": cl.env_diff()}):
            if line.get("done"):
                if line.get("error"):
                    return None
                from conversation.mouth.say import heard_words
                heard = heard_words(text, int(line.get("spoken_chars") or 0))
                return "cut" if line.get("interrupted") else "played"
    except Exception as e:  # noqa: BLE001 — a passage whose end was never heard is None, logged, never «played»
        from loguru import logger
        logger.warning(f"voice mouth: a passage read aloud ended unheard ({e!r})")
    finally:
        guards.ended(heard=heard)              # the echo window counts from its end
    return None


def stop() -> bool:
    """Our voice stops now: the same door, `cut` and no text. With the voice on the old path (text only) it is that
    voice that stops — his «stop» typed to the manager never leaves it talking. False: no voice at all."""
    cl = _live()
    if cl is not None:
        cl.post_soon("/voice/say", {"text": "", "cut": True, "conv": True})
        return True
    from voice import remote_session as rs
    old = rs._M.get("client")
    if rs._M.get("session") is None or old is None or getattr(old, "_loop", None) is None:
        return False
    old.post_soon("/voice/say", {"text": "", "cut": True})
    return True
