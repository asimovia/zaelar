"""The `Mouth` port's VOICE half (V2-941, v3.1 §1.7, B9): one primitive, the voice process's `/voice/say`.

A line ordered on the voice channel, in a session of the manager, is said through the live session's client with the
manager's `say_id` as its alias and `conv` set — so the voice process reads back how much of it SOUNDED
(`spoken_chars`, from the speech's own chat item, cut to what played) and keeps it off the old turn's record. The
acks reach the conversation in its own thread (`entry.ack`): its first line is `SayStarted`; its `done` is
`SayEnded` — `cut` when it was interrupted, `played` when not, with `spoken_chars` as what was heard
(`agent_estimate`); an error, a lost connection or no `done` is `unknown`, never «heard». A stop is the same door with
`cut` and no text. With no voice session of the manager there is no voice half: the line is shown, as before.

The voice process knows what it SPOKE, not what the speaker let out. The holder's surface says that in its heartbeat
(`speaker`: «ok» or the reason it cannot sound — paused, interrupted, blocked…), and a line that ended while that
verdict was bad, or turned bad during the line, ends `unverified` instead of `played`: never «heard», so nobody can
claim it sounded over a broken speaker. A surface that never reports its speaker leaves `played` as before. The
verdict's grain is the heartbeat's (~4 s).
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


def sounded_since(start_ms: int) -> bool:
    """Could a line that began at `start_ms` have sounded? Unreported: yes, as before; else ok now and all along."""
    v = _SPEAKER["verdict"]
    return v is None or (v == "ok" and _SPEAKER["bad_ms"] < start_ms)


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

    async def play() -> None:
        payload["env"] = cl.env_diff()         # on the body's loop, the one that keeps what was sent
        started, t0 = False, _now()
        try:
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
                    if line.get("interrupted"):
                        ack(SayEnded(order.say_id, "cut", n, _now(), order.endpoint, "agent_estimate"))
                    elif sounded_since(t0):
                        ack(SayEnded(order.say_id, "played", n, _now(), order.endpoint, "agent_estimate"))
                    else:                       # spoken over a speaker its surface says was not sounding
                        ack(SayEnded(order.say_id, "unverified", None, _now(), order.endpoint, "unverified"))
                    return
        except Exception as e:  # noqa: BLE001 — a line whose end was never heard is «unknown», said, never «heard»
            from voice import observer
            observer.emit("alert", "a line of the manager's voice ended unheard", text=repr(e)[:200])
        ack(SayEnded(order.say_id, "unknown", None, _now(), order.endpoint, "unknown"))

    async def play_and_end() -> None:
        try:
            await play()
        finally:
            guards.ended(heard=sounded[0] if sounded else None)   # the echo window counts from our line's end

    asyncio.run_coroutine_threadsafe(play_and_end(), cl._loop)
    return True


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
