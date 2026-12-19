"""The switched session's `Mouth`: text is shown at once; voice writes only what SOUNDED (a line whose voice died never claims it was heard); an undelivered notice returns to its ledger to be retried."""
from __future__ import annotations

import re
import time
from typing import Callable

from conversation.mouth import SayEnded, SayStarted
from conversation.ports import COVER
from nucleo.circuit import asked_last as asked_last_


REPLY = "💬 conversation: reply"        # the wall's owed line (a `brain` reply, role assistant, with its trace)


def trace_of(order) -> str:
    """The turn our line answers (`turns.corr`, C16) — a failure line's too — else its request's own trace (a
    notice's line has no turn)."""
    from nucleo.conversation_host import turns
    rid = str(order.request_id or "")
    return turns.known(turns.iv_of(rid)) or (rid[2:] if rid.startswith("r_") else rid)


def _card(order) -> None:
    from nucleo.pulse import notice_claim
    notice_claim.paint(order.notice_key)


class WallMouth:
    def __init__(self, clock, said: Callable[[str, str], None] | None = None, voice=None,
                 ack_later: Callable | None = None) -> None:
        self.ack: Callable | None = None              # set by the boot: the conversation's `ack`
        self._clock, self._said = clock, said
        self.voice = voice                            # the voice half (`voice_mouth`), or None: shown only
        self.ack_later: Callable = ack_later or (lambda sig: None)   # an ack from another thread, handed in order
        self._lines: dict = {}                        # our voiced lines handed to the voice, not yet ended

    async def say(self, order) -> None:
        if withdrawn(order):                            # what it says no longer stands: never said nor shown — it
            if self.ack is not None:                    # ends unheard, and a notice's ledger closes it (`moot`)
                self.ack(SayEnded(order.say_id, "cleared", None, self._clock.now_ms(), order.endpoint, "unknown"))
            return
        from voice import observer
        extra = {"trace": trace_of(order), "conv_say": order.say_id, "conv": True}
        notice = bool(getattr(order, "notice_key", None))
        cover = getattr(order, "origin", "") == COVER   # it answers nothing: never the line his words are read against
        if self._said is not None:
            self._said(order.request_id, order.text)
        if not cover:
            __import__("nucleo.conversation_host.route", fromlist=["x"]).ours(order.text, getattr(order, "run_id", ""))   # S1: the next batch's last line
        voiced = "voice" in order.channels and self.voice is not None
        if voiced and not notice:                       # owed BEFORE its voice can start it
            observer.emit("brain", REPLY, text=order.text, role="assistant", extra=extra, piece="f_mouth")
        line = _Line(order)                             # its attempt opens before its first effect
        if voiced:
            for old in list(self._lines.values()):
                if old.key and not asked_last_.pending(old.key):
                    self._end(old, asked_last_.UNKNOWN)
            self._lines[order.say_id] = line
            try:
                if self.voice.speak(order, self._sounded(order, line)):
                    return                              # its acks come from the voice: what sounded, or «unknown»
            except Exception:
                self._end(line, asked_last_.UNKNOWN)    # a voice that failed: it may have sounded, never whole
                raise
        if cover:                                       # a cover is voice or nothing: never written on his screen
            self._end(line, asked_last_.NONE)
            if self.ack is not None:
                self.ack(SayEnded(order.say_id, "unknown", None, self._clock.now_ms(), order.endpoint, "unknown"))
            return
        from nucleo.conversation_host import wall
        try:
            wall.ours(order, "shown")
            self._end(line, asked_last_.UNKNOWN if line.reached else asked_last_.WHOLE)   # shown whole: read; the
        finally:                                        # voice had started it: shown after, never whole
            self._end(line, asked_last_.UNKNOWN if line.reached else asked_last_.NONE)   # nothing shown nor heard
        if notice:
            _card(order)                                # shown: its card, as every notice
        else:
            observer.emit("transcript", "zaelar", text=order.text, role="assistant", extra=extra, piece="f_mouth")
        if self.ack is not None:
            now = self._clock.now_ms()
            self.ack(SayStarted(order.say_id, now))
            self.ack(SayEnded(order.say_id, "played", len(order.text), now, order.endpoint, "shown"))

    def _end(self, line, outcome: str, at: float | None = None) -> None:
        if self._lines.get(line.order.say_id) is line:
            self._lines.pop(line.order.say_id, None)
        line.end(outcome, at)

    def _sounded(self, order, line) -> Callable:
        """The voice's acks of one line, on their way to the conversation: at its start the line's trace is the voice's
        (its `bot_speech` paints the owed line); at its end its row is written with what sounded."""
        notice, started = bool(getattr(order, "notice_key", None)), []

        def ack(sig) -> None:
            if line.ended or (line.key and not asked_last_.pending(line.key)):
                self._end(line, asked_last_.UNKNOWN)
                return
            if line.stopped:
                if isinstance(sig, SayEnded):
                    self._end(line, asked_last_.CUT)
                    self.ack_later(SayEnded(order.say_id, "cut", sig.heard_chars if started else 0,
                                            sig.t_ms, order.endpoint, sig.source, sig.speaker))
                return
            try:
                _ack(sig)
            finally:                                    # however it ended — an error on the way too — its row closes,
                if isinstance(sig, SayEnded):           # and never whole unless the end said so
                    self._end(line, asked_last_.UNKNOWN)
            self.ack_later(sig)

        def _ack(sig) -> None:
            from nucleo.conversation_host import wall
            from voice import observer, trace
            if isinstance(sig, SayStarted):
                line.reached = True                     # it sounds
                started.append(sig.t_ms)
                wall.ours(order, "started")
                trace.adopt(trace_of(order))
                if notice:
                    _card(order)
            elif isinstance(sig, SayEnded) and (started or not notice):
                from conversation.mouth.say import heard_words
                heard = order.text if sig.heard_chars is None else heard_words(order.text, sig.heard_chars)
                if not started:                         # never started: on the wall whole, never said to have sounded —
                    wall.ours(order, "shown")           # but shown, so read: closed as the text path closes it
                    self._end(line, asked_last_.WHOLE)
                else:                                   # ONE heard number: the words that sounded, as the record has it
                    wall.ours(order, "ended", None if sig.heard_chars is None else len(heard))
                    self._end(line, _outcome(sig, order.text), _receipt_end(sig))   # its receipt's end, never the callback's
                if heard.strip():
                    observer.emit("transcript", "zaelar", text=heard, role="assistant",
                                  extra={"trace": trace_of(order), "conv_say": order.say_id, "conv": True,
                                         "outcome": sig.outcome if started else "unknown",
                                         **({} if started else {"sounded": False})}, piece="f_mouth")
        return ack

    def stop(self, endpoint, *, reason: str) -> None:
        # Revoke before requesting the cut. Even a failed stop can leave audio in flight until the real end.
        for line in list(self._lines.values()):
            if endpoint is None or str(getattr(line.order, "endpoint", "") or "") == str(endpoint or ""):
                line.stopped = True
        if self.voice is not None:
            self.voice.stop()


def ask_of(notice_key) -> str:
    """The question of the one asker a line voices or shows: its notice's identity `ask:<ask_id>` (`pulse/notices`)."""
    k = str(notice_key or "")
    k = k[len("owed:"):] if k.startswith("owed:") else k          # an owed line keeps its notice's identity after it
    k = k[len("ask:"):] if k.startswith("ask:") else ""          # never a task's `task:<id>:…`
    return re.sub(r":(r\d+(:\d+)?|back\d+)$", "", k)    # a reminder's round, a return digest: the same question told


def withdrawn(order) -> bool:
    """Right before a line sounds or is shown: has what it says stopped standing? A notice its ledger row reads moot
    (`notice_ask.moot`: its question answered, cancelled, expired or replaced, its entry answered, its fact gone), or
    a line that voices a question (its `asks`) no longer open. Identity only, never its words; a line with neither
    is not read; unreadable: said, as before (V2-979 step 2)."""
    key = str(getattr(order, "notice_key", "") or "")
    ask = str(getattr(order, "asks", "") or "")
    if not key and not ask:
        return False
    try:
        from nucleo.pulse import notice_ask, notices
        row = notices.by_key(key[len("owed:"):] if key.startswith("owed:") else key) if key else None
        if row and row.get("state") in ("claimed", "owed") and notice_ask.moot(row):
            return True                                 # its ledger closed it: never said again by any way
        return bool(ask) and not notice_ask.still_asked(ask)
    except Exception as e:  # noqa: BLE001 — unreadable: the line is said, as before
        __import__("logging").getLogger("zaelar.conversation_host").debug(f"mouth: line not re-read ({e!r})")
        return False


class _Line:
    """One line of ours as ONE presentation (`circuit/asked_last`): its row opens with its attempt, before its first
    effect, and closes once, with what reached him (`reached`: it sounded). A cover answers nothing: never written."""

    def __init__(self, order) -> None:
        self.stopped = False
        self.order, self.key, self.ended, self.reached = order, "", False, False
        if getattr(order, "origin", "") != COVER:
            self.key = _note(lambda a: a.deliver(getattr(order, "asks", "") or ask_of(getattr(
                order, "notice_key", None)), endpoint=str(getattr(order, "endpoint", "") or ""),
                surface=_voiced_on(order), gen=str(getattr(order, "gen", "") or ""))) or ""

    def end(self, outcome: str, at: float | None = None) -> None:
        if not self.ended:
            self.ended = True
            on = _voiced_on(self.order) if self.key else ""
            if self.key and (whole_at := _note(lambda a: a.close(self.key, outcome, end=at, surface=on))) \
                    and self.reached:
                _addressed(self.order, whole_at)               # only the close that WON whole, at its receipt's end


def _voiced_on(order) -> str:
    """The surface a line on the voice sounds on: the device holding the voice (`screens.holder`), whose own
    receipt ends it. "" for every other line — the wall and a text line are shown by the server, never confirmed by a
    device — and when nobody holds the voice."""
    try:
        from nucleo.conversation_host import voice_session
        if str(getattr(order, "endpoint", "") or "") != voice_session.ENDPOINT:
            return ""
        from voice import screens
        return screens.holder()
    except Exception as e:  # noqa: BLE001 — no surface: it binds as before, by its endpoint
        __import__("logging").getLogger("zaelar.conversation_host").debug(f"mouth: no surface ({e!r})")
        return ""


def _addressed(order, ended: float) -> None:
    """A question of ours that SOUNDED whole on his voice opens his window at its end, as a delivery of the pulse's
    does (`attention.note_addressed_speech`, V2-979 step 6): if it talks to him, it listens to him. Cut, unknown,
    only shown, or on another screen: nothing."""
    try:
        from nucleo.conversation_host import voice_session
        if (getattr(order, "asks", "") or ask_of(getattr(order, "notice_key", None))) \
                and str(getattr(order, "endpoint", "") or "") == voice_session.ENDPOINT:
            from voice import attention
            attention.note_addressed_speech(ended=ended)
    except Exception as e:  # noqa: BLE001 — unarmed: his answer needs the window as before
        __import__("logging").getLogger("zaelar.conversation_host").debug(f"mouth: window not armed ({e!r})")


def _receipt_end(sig) -> float | None:
    """When the voice says the line ended (`SayEnded.t_ms`, wall ms); None when it is no instant of this clock."""
    t = (sig.t_ms or 0) / 1000
    return t if 0 < t <= time.time() else None


def _note(write):
    try:
        return write(asked_last_)
    except Exception as e:  # noqa: BLE001 — unnoted: the next yes finds the question not heard, and it is asked again
        __import__("logging").getLogger("zaelar.conversation_host").debug(f"mouth: our line not noted ({e!r})")


def _outcome(sig, text: str) -> str:
    """What reached him of a voiced line: `whole` only when its end says ALL of it played (to its end, or cut after its
    last word); a cut is `cut`; an end whose outcome is unknown, or cleared, is `unknown`."""
    whole = sig.outcome in ("played", "cut") and (
        sig.heard_chars >= len(text) if sig.heard_chars is not None else sig.outcome == "played")
    return asked_last_.WHOLE if whole else (asked_last_.CUT if sig.outcome == "cut" else asked_last_.UNKNOWN)
