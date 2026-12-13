"""nucleo/pulse/still_on_it.py — while something he asked for is being worked on and nobody is talking, he is told it goes on.

Measured on his engine (2026-11-18): an errand ran for six minutes and he heard nothing of it — «you don't even say
one moment, or that you are on it; it looks as if you were not listening or not working». A person helping someone
says «still on it» now and then, and says where it is.

The pulse asks `beat` once per tick. It speaks when ALL hold: an errand RUNS (not waiting on him, not queued, not
paused); his channel is free — a live voice, else an open interface where it is painted (T-pulse-tells-him G2);
nobody has said anything for `FIRST_S`, then for silences that double up to his `progress_every_min` (2026-11-22: a
random 5–40 s wait said it eight times in three minutes); and his own rule allows it. After its first
line an errand is spoken of again only when it has ADVANCED: the step of the plan its worker declared and marks done
(`report plan` / `progress --done N`, the session's `done`) — never the words of a phase, which a counter («0/5») or a
repeated report changes without anything moving. What has not advanced is not said twice, whatever happened to its
session in between (it waited on him, it was started again). The line is a FACT worded by a model
(`nucleo/wording.py`): that it goes on, and the phase it is at when the errand reported one.

An errand that has NOT started — the admission gate holds it while the host has no room — is never told as «still
on it»: its row says it waits, on his screen. Held past `HELD_S`, it is told ONCE that it has not started and why (V2-968
C8, 2026-12-13: three errands held six minutes under «la voz va primero» and he heard nothing); the gate itself still
starts nothing before there is room (V2-867 T592).

It is a courtesy, never a debt: a line that could not be said is dropped — not pushed to his phone, not owed, not
retried when the errand is long over (`notices.notify(ephemeral=True)`). And it is HIS to silence: the genesis style
knob `still_working_lines` is a `voice` row of the rules table, so «no need to tell me you are still on it» written
once as a rule turns it off (`nucleo/style_policy.still_working_lines`).
"""
from __future__ import annotations

import time

from loguru import logger

#: The first silence before he is told it goes on; each line doubles the next wait, up to HIS value
#: (`style_policy.progress_every_min`, 0 = never; genesis 5 minutes).
FIRST_S = 30.0
#: The kinds of event that are «somebody said something» in the conversation: his turns, ours, a filler, a notice —
#: never bare voice activity (a television in the room is not him talking to us).
SAID = frozenset({"transcript", "bot_speech", "filler", "notify"})
#: How far back the event ring is read for the last thing said.
_LOOK_BACK = 400
#: The fact the line words. `{step}` is the step the errand reported, when it reported one.
FACT = ("You are still working on what he asked for; it is not finished yet. {step}Tell him so in a few words — no "
        "apology, no promise of when, and nothing he has not been told to expect.")
STEP = "Where it is right now: {phase}. "

_said: dict = {}           # errand → [how many times «still on it» was said for it, the plan step it had reached]
#: How long an errand is held before he is told, once, that it has not started (V2-968 C8).
HELD_S = 60.0
#: The fact of that line. `{why}` is the reason its row shows (`task.phase.<why>`, in his language).
HELD = ("What he asked for has NOT started yet: {why}. It starts on its own as soon as there is room. Tell him so in a "
        "few words, once — no apology, no promise of when.")
_held: set = set()         # errands already told they have not started


def _wait(n: int, first: float, cap: float) -> float:
    return min(first * (2 ** n), cap)            # the silence owed before the n-th line: doubling, never past cap


def last_said_at() -> float:
    """When anybody last said anything this session (epoch seconds), read off the event ring; 0.0 when nothing was."""
    try:
        from voice import observer
        for ev in reversed(list(observer._events[-_LOOK_BACK:])):     # the tail only: this runs on every beat
            if ev.get("kind") in SAID:
                return float(ev.get("t_ms") or 0.0) / 1000.0
    except Exception as e:  # noqa: BLE001 — unread: treated as «just said», so nothing speaks on a guess
        logger.debug(f"still_on_it: the event ring unread — {e!r}")
        return time.time()
    return 0.0


def running(sessions: list[dict]) -> list[dict]:
    """The errands that are being WORKED on right now: not waiting on him, not queued, not paused, not held."""
    return [s for s in sessions or [] if s.get("waiting_on") != "user" and s.get("status") != "queued"
            and not s.get("paused") and not s.get("held")]


def cap_s() -> float:
    """The longest wait between two lines, from his rule (seconds); 0 when he turned them off."""
    try:
        from nucleo import style_policy
        return style_policy.progress_every_min() * 60.0 if style_policy.still_working_lines() else 0.0
    except Exception as e:  # noqa: BLE001 — a rule that cannot be read is not a licence to speak
        logger.debug(f"still_on_it: his rule unread — {e!r}")
        return 0.0


def _floor_free() -> bool:
    """The channel he has is free: with a voice, neither of them speaking; with none, an interface open, where the
    line is painted (`voice/screens`, the one owner of presence). Neither: nothing — it is never pushed or owed."""
    try:
        from voice import proactive
        if not proactive.has_voice():
            from voice import screens
            return bool(screens.open_screens())
        return not (proactive.user_speaking() or proactive.bot_speaking() or proactive.hushed())
    except Exception as e:  # noqa: BLE001
        logger.debug(f"still_on_it: the floor unread — {e!r}")
        return False


def due(sessions: list[dict], now: float) -> dict | None:
    """The errand he has waited longest for, once the silence (never counted from before it started) reaches its
    own doubling wait; or None."""
    for k in set(_said) - {_key(s) for s in sessions or []}:      # kept while its row lives, whatever its state
        _said.pop(k)
    run = [s for s in running(sessions) if _key(s) not in _said or _said[_key(s)][1] != _step(s)]
    s = max(run, key=lambda r: int(r.get("age_s") or 0)) if run else None
    if s is None or not (cap := cap_s()) or now - max(last_said_at(), now - float(s.get("age_s") or 0)) < _wait(
            _said.get(_key(s), [0])[0], min(FIRST_S, cap), cap):
        return None
    return s if _floor_free() else None


def _key(s: dict) -> str:
    return str(s.get("uid") or s.get("id") or "")


def _step(s: dict) -> int:
    """How far the errand has advanced: the steps of its declared plan done (0 before any)."""
    done = s.get("done")
    return done if isinstance(done, int) else 0


def held_due(sessions: list[dict]) -> dict | None:
    """The errand held longest past `HELD_S` that he has not been told about, when his channel is free; or None."""
    global _held
    _held &= {_key(s) for s in sessions or []}
    held = [s for s in sessions or [] if s.get("held") and _key(s) not in _held
            and float(s.get("held_s") or 0) >= HELD_S]
    s = max(held, key=lambda r: float(r.get("held_s") or 0)) if held else None
    return s if s is not None and cap_s() and _floor_free() else None


def line(s: dict, say) -> str:
    """The line for errand `s`, worded for him; the language's own line is the example and the last resort. Blocking —
    call it off the loop."""
    from nucleo import wording
    plain = str(say("still_on_it") or "")
    phase = " ".join(str(s.get("phase") or "").split())
    if s.get("held"):
        fact = HELD.format(why=phase or str(s.get("held")))
        return wording.word(fact, about=str(s.get("title") or s.get("goal") or "")[:160], fallback=phase)
    fact = FACT.format(step=STEP.format(phase=phase) if phase else "")
    return wording.word(fact, about=str(s.get("title") or s.get("goal") or "")[:160], examples=(plain,),
                        fallback=plain)


async def beat(sessions: list[dict], now: float, say) -> bool:
    """One tick: say the line when it is due. True when a line was handed to the mouth. Never raises."""
    try:
        import asyncio

        from nucleo.pulse import notices
        s = held_due(sessions) or due(sessions, now)
        if s is None:
            return False
        uid = _key(s)
        if s.get("held"):
            _held.add(uid)                                         # said or not, once
        else:
            _said[uid] = [_said.get(uid, [0])[0] + 1, _step(s)]  # said or not, the next one waits twice as long
        text = await asyncio.to_thread(line, s, say)
        if not text:
            return False
        from nucleo.pulse import ran
        await ran.run("still_on_it", uid, "cadence", lambda: notices.notify(
            "zaelar", text, key=f"still:{uid}:{int(now)}", task_id=uid, kind="info", ephemeral=True,
            opens_window=False))
        return True
    except Exception as e:  # noqa: BLE001 — a courtesy never breaks the pulse
        logger.debug(f"still_on_it: no line this tick — {e!r}")
        return False
