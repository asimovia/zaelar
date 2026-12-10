"""What the ear is fed (§5.2). An adapter builds these from the speech provider, the local VAD, the clients and the
safety guards; a replay builds them from a recorded session. All times are WALL milliseconds — the adapter maps the
provider's audio time once per stream (adapter doc A9).

The ear has no clock of its own: time passes for it only through the signals, and `Tick` is the signal that says
«it is now t» when nothing else arrives (caps and stalls are judged on it).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WordSpan:
    """A partial or final hypothesis of one provider turn (`seq`); a higher `revision` of the same seq REPLACES it."""
    stream: str
    seq: int
    revision: int
    final: bool
    words: tuple[tuple[str, int, int, float], ...]   # (text, t0_ms, t1_ms, conf)
    window: tuple[int, int]                           # the audio this hypothesis covers


@dataclass(frozen=True)
class Watermark:
    """«The provider has processed the audio through here» — it advances in silence too (adapter doc A2)."""
    stream: str
    processed_through_ms: int


@dataclass(frozen=True)
class VadEdge:
    endpoint: str
    edge: str          # "rise" | "fall"
    t_ms: int
    echo_safe: bool = True   # False while our own voice may be what the microphone hears


@dataclass(frozen=True)
class EotHint:
    stream: str
    source: str        # "flux" | "smart_turn" | "rules"
    kind: str          # "eager" | "resumed" | "end"
    prob: float | None
    t_ms: int
    #: on an end: did the provider close its transcript with a sentence end (the language pack declares which marks
    #: do)? None: nobody knows — he may go on, as after no mark (`envelopes.may_go_on`)
    terminal: bool | None = None


@dataclass(frozen=True)
class PlaybackState:
    endpoint: str
    speaking: bool
    t_ms: int


@dataclass(frozen=True)
class ContextHint:
    """Patience for what we just asked for: a number, a date, a spelling. Declared by the turn, never read off the
    words heard."""
    endpoint: str
    expect: str | None   # "number" | "date" | "spelled" | None


@dataclass(frozen=True)
class CapturePause:
    """The device says its capture stopped delivering and is being revived (`on`), or delivers again: the ear waits
    for it with the capture's patience, counted from this instant and never longer (a sentence the mic cut is one)."""
    endpoint: str
    on: bool
    t_ms: int


@dataclass(frozen=True)
class TypedSubmit:
    endpoint: str
    client_id: str
    text: str
    t_ms: int


@dataclass(frozen=True)
class LocalPhrase:
    """His phrase a device's own ear caught (the browser's wake word, when the paid ear did not have it): VOICE, whole,
    one intervention of its own — never typed, never a turn of the transport's."""
    endpoint: str
    client_id: str
    text: str
    t_ms: int


@dataclass(frozen=True)
class Discard:
    """A safety guard outside the ear threw speech away (echo, the voice lock, a blocked mic, not addressed to us)."""
    endpoint: str
    text: str
    reason: str        # "echo" | "voice_lock" | "mic_blocked" | "not_addressed" | "stop" (a control, never words)
    t_ms: int


@dataclass(frozen=True)
class LinkGap:
    """The line from the voice process lost facts of this device (it declares the hole in their place): what the ear
    was hearing there cannot be whole any more — it ends incomplete (`link_gap`), and the run asks for it again."""
    endpoint: str
    t_ms: int


@dataclass(frozen=True)
class Tick:
    t_ms: int


@dataclass(frozen=True)
class VoiceDiscarded:
    """Out of the ear: an open voice ended with nothing to answer (no words, or a guard threw it out). Its event already
    says the text and the reason (I4); the manager only stops counting it as an open voice."""
    endpoint: str
    intervention_id: str
    t_ms: int
    reason: str = ""          # no_words · no_voice (the tail of the voice that closed) · the guard's own reason


@dataclass(frozen=True)
class Onset:
    """Out of the ear, on the CONTROL lane (never through the inbox): the person started speaking on this device."""
    endpoint: str
    t_ms: int
    intervention_id: str
    successor: bool = False     # born at a close with his voice still up: it may be no voice at all


Signal = (WordSpan | Watermark | VadEdge | EotHint | PlaybackState | ContextHint | CapturePause | TypedSubmit | LocalPhrase | Discard | LinkGap
          | Tick)
