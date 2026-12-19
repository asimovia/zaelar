"""The switched session's `Mouth`: text is shown at once; voice writes only what SOUNDED (a line whose voice died never claims it was heard); an undelivered notice returns to its ledger to be retried."""
from __future__ import annotations

import re
import time
from typing import Callable

from conversation.mouth import SayEnded, SayStarted
from conversation.ports import COVER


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
        self._live: set = set()                       # our voiced lines now sounding (their active interval is open)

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
        if voiced:                                      # handed to the voice: «sounding» from now, before its start
            _sounding(self._live, order)                # reaches us — never neither sounding nor presented
        try:
            if voiced and self.voice.speak(order, self._sounded(order)):
                return                                  # its acks come from the voice: what sounded, or «unknown»
        except Exception:
            _over(self._live, order.say_id)             # a voice that failed sounds nothing over his words
            raise
        _over(self._live, order.say_id)                 # not voiced after all: no line of ours is sounding
        if cover:                                       # a cover is voice or nothing: never written on his screen
            if self.ack is not None:
                self.ack(SayEnded(order.say_id, "unknown", None, self._clock.now_ms(), order.endpoint, "unknown"))
            return
        from nucleo.conversation_host import wall
        _sounding(self._live, order)                    # shown from now: never neither shown nor recorded
        try:
            wall.ours(order, "shown")
            _ours(time.monotonic(), True, getattr(order, "notice_key", None), order)   # shown whole on his screen: read
        finally:
            _over(self._live, order.say_id)
        if notice:
            _card(order)                                # shown: its card, as every notice
        else:
            observer.emit("transcript", "zaelar", text=order.text, role="assistant", extra=extra, piece="f_mouth")
        if self.ack is not None:
            now = self._clock.now_ms()
            self.ack(SayStarted(order.say_id, now))
            self.ack(SayEnded(order.say_id, "played", len(order.text), now, order.endpoint, "shown"))

    def _sounded(self, order) -> Callable:
        """The voice's acks of one line, on their way to the conversation: at its start the line's trace is the voice's
        (its `bot_speech` paints the owed line); at its end its row is written with what sounded."""
        notice, started, begun = bool(getattr(order, "notice_key", None)), [], []

        def ack(sig) -> None:
            try:
                _ack(sig)
            finally:                                    # recorded or not, every end closes it: played, cut,
                if isinstance(sig, SayEnded):           # cleared, unknown, an error on the way
                    _over(self._live, order.say_id)
            self.ack_later(sig)

        def _ack(sig) -> None:
            from nucleo.conversation_host import wall
            from voice import observer, trace
            if isinstance(sig, SayStarted):
                _sounding(self._live, order)            # from its START an entry over it binds to nothing
                started.append(sig.t_ms)
                begun.append(time.monotonic())
                wall.ours(order, "started")
                trace.adopt(trace_of(order))
                if notice:
                    _card(order)
            elif isinstance(sig, SayEnded) and (started or not notice):
                from conversation.mouth.say import heard_words
                heard = order.text if sig.heard_chars is None else heard_words(order.text, sig.heard_chars)
                if not started:                         # never started: on the wall whole, never said to have sounded —
                    _sounding(self._live, order)        # but shown from now, so read: noted as the text path notes it,
                    wall.ours(order, "shown")           # with the question it relays (a door's `asks`, V2-965)
                    _ours(time.monotonic(), True, "", order)
                else:                                   # ONE heard number: the words that sounded, as the record has it
                    wall.ours(order, "ended", None if sig.heard_chars is None else len(heard))
                    if getattr(order, "origin", "") != COVER:   # a cover answers nothing: never the line he heard
                        _ours(begun[0] if begun else time.monotonic(), _whole(sig, order.text),
                              getattr(order, "notice_key", None), order)
                if heard.strip():
                    observer.emit("transcript", "zaelar", text=heard, role="assistant",
                                  extra={"trace": trace_of(order), "conv_say": order.say_id, "conv": True,
                                         "outcome": sig.outcome if started else "unknown",
                                         **({} if started else {"sounded": False})}, piece="f_mouth")
        return ack

    def stop(self, endpoint, *, reason: str) -> None:
        if self.voice is not None:
            self.voice.stop()
        for say_id in list(self._live):                 # stopped: nothing of ours sounds any more
            _over(self._live, say_id)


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


def _ours(start: float, whole: bool, key: str = "", order=None) -> None:
    """A line of ours he heard (or read) ends now: noted, with its turn and the question it voices if any, for the yes
    it may be asked (`circuit/asked_last.ours`) — a line of another turn displaces a pending question, whatever it says."""
    try:
        from nucleo.circuit import asked_last
        asked_last.ours(start, time.monotonic(), whole, getattr(order, "asks", "") or ask_of(key),
                        endpoint=str(getattr(order, "endpoint", "") or ""), key=str(getattr(order, "say_id", "") or ""))
    except Exception as e:  # noqa: BLE001 — unnoted: the next yes finds the question not heard, and it is asked again
        __import__("logging").getLogger("zaelar.conversation_host").debug(f"mouth: our line not noted ({e!r})")


def _whole(sig, text: str) -> bool:
    """Was ALL of a voiced line heard? Only an end that says so: played (to its end, or to as many words as it has)
    or cut after its last word. An end whose outcome is unknown, or cleared, never counts as whole."""
    if sig.outcome not in ("played", "cut"):
        return False
    return sig.heard_chars >= len(text) if sig.heard_chars is not None else sig.outcome == "played"


def _sounding(live: set, order) -> None:
    """Our voiced line STARTED: its active interval opens on its endpoint (`asked_last.sounding`)."""
    live.add(order.say_id)
    try:
        from nucleo.circuit import asked_last
        asked_last.sounding(order.say_id, endpoint=str(getattr(order, "endpoint", "") or ""))
    except Exception as e:  # noqa: BLE001 — unnoted: the overlap of its ended record still holds
        __import__("logging").getLogger("zaelar.conversation_host").debug(f"mouth: line start not noted ({e!r})")


def _over(live: set, say_id) -> None:
    """Our line stopped sounding, however it ended: its active interval closes (`asked_last.over`)."""
    if say_id not in live:
        return
    live.discard(say_id)
    try:
        from nucleo.circuit import asked_last
        asked_last.over(say_id)
    except Exception as e:  # noqa: BLE001
        __import__("logging").getLogger("zaelar.conversation_host").debug(f"mouth: line end not noted ({e!r})")
