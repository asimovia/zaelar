"""His voice's clock on the microphone (2026-10-22): when his latest utterance began, whether he is speaking now, and
when a user turn last entered the conversation — read by the conversation manager's thresholds (`CAP_S`) and by the
voice pipeline (`MIN_VOICE_S`).
"""
from __future__ import annotations

import time

#: The longest a typed order is ever held, whatever the microphone is doing.
CAP_S = 8.0
#: Voice long enough to interrupt a reply (`ZAELAR_MIN_INTERRUPTION_SEC`, read by the voice pipeline too): the
#: same length makes a turn superseded by his resumed voice (V2-888), so a cough is neither.
MIN_VOICE_S = 0.6

_state = {"onset": 0.0, "end": 0.0, "speaking": False, "committed": 0.0, "last_onset": 0.0}


def _now(now: float | None) -> float:
    return time.monotonic() if now is None else now


def note_onset(now: float | None = None) -> None:
    """VAD rising edge. Keeps the EARLIEST onset of the utterance not yet committed."""
    t = _now(now)
    if _state["onset"] <= _state["committed"]:
        _state["onset"] = t
    _state["last_onset"] = t
    _state["speaking"] = True


def note_end(now: float | None = None) -> None:
    """VAD falling edge: the silence the endpointing measures starts here."""
    _state["speaking"] = False
    _state["end"] = _now(now)


def note_ear_closed(now: float | None = None) -> None:
    """The audio input closed (his mic muted, the session over): no frame reaches the VAD any more, so the falling edge
    of an utterance in course never arrives — its silence starts NOW, and what the close commits lands inside the
    grace. Measured 2026-11-18 (his engine): a rising edge, the mic closed 3 s later with nothing heard, and that
    «speaking» outlived the session; every typed line of the next one waited the whole `CAP_S` for a voice that was
    not there."""
    if _state["speaking"]:
        note_end(now)


def note_committed(now: float | None = None) -> None:
    """A user turn entered the conversation (a user item was added): whatever was being said is now a turn."""
    _state["committed"] = _now(now)


def last_end() -> float:
    """When his latest utterance ended (the falling edge; 0.0 when none yet)."""
    return float(_state["end"] or 0.0)


def last_onset() -> float:
    """When his latest utterance began (the monotonic clock; 0.0 when he never spoke)."""
    return float(_state["last_onset"] or 0.0)


def speaking() -> bool:
    """Is his voice on the microphone right now (the ear's last word: started, not yet ended)?"""
    return bool(_state["speaking"])


def reset() -> None:
    _state.update(onset=0.0, end=0.0, speaking=False, committed=0.0, last_onset=0.0)
