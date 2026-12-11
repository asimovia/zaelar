"""The `Owed` port of a switched session (V2-941, v3.1 §1.7, B6): what the engine owes the person lives in ONE ledger,
`notices` (`nucleo/pulse/notices.py`, its claim in `notice_claim.py`). While a session of the manager holds the voice, `notify` paints a line and
CLAIMS it for the voice — no push, no `shown` — and this port hands each claimed line to the manager once, which says
it as it is when it is free and nobody speaks. Said: `spoken`. Not: back to `owed`, for its other ways (the retry, a
push, the next screen). A claim past its deadline goes back by itself (the retry pulse). One consumer at a time.

`voice_live()` is the door `notify` asks; the voice session of the manager sets it (B8). Until then nothing is
claimed, and a notice goes its usual ways.
"""
from __future__ import annotations

import asyncio
import threading
import time

from conversation.ports import OwedLine

_voice = {"live": False}
_handed: set[str] = set()
_lock = threading.Lock()


def voice_live() -> bool:
    return _voice["live"]


def set_voice_live(live: bool) -> None:
    _voice["live"] = bool(live)


def _answered(r: dict) -> bool:
    """A claimed line no longer his to hear is closed, never said (`notice_ask.moot`): a QUESTION he already answered, or
    a line whose asserted fact no longer stands — read just before it would sound, since either can change between
    the claim and the manager's free moment."""
    from nucleo.pulse import notice_ask, notices
    return notice_ask.moot(notices._row(r))


#: how long the gate waits to learn whether something sounds — past it, nothing does: a reader that hangs never mutes us
SOUNDING_WAIT_S = 0.5
#: the lines held behind what sounds, each noted once (its card painted, its event sent)
_held: set[str] = set()
#: how long an interrupting line waits for what sounds to be suspended before it is said anyway
SUSPEND_WAIT_S = 2.0
#: what an interrupting line suspended and how what sounds stood then (`producers.moves`), back when it ends
_paused: dict[str, tuple[list[str], int]] = {}
#: what a line left suspended for the next interrupting line already waiting: one pause, one return
_carry: dict = {}
#: when each source last stopped what sounds (`detail.from`): its line's bound (`detail.every_s`) counts from here.
#: Process memory: a restart forgets it, and the worst then is one pause too many
_stopped_by: dict[str, float] = {}


def _on_engine(coro, wait_s: float | None):
    """`coro` on the engine's loop: its result within `wait_s`, or only started (None); None with no loop or late."""
    from nucleo import dispatch
    loop = dispatch._LOOP
    if loop is None or not loop.is_running():
        coro.close()
        return None
    fut = asyncio.run_coroutine_threadsafe(coro, loop)
    return None if wait_s is None else fut.result(wait_s)


def sounding() -> list[str]:
    """What sounds now — the stop's own reader (`producers.producing`: a screen's report, else the store's order), on the
    engine's loop. [] when it cannot be read in time: a stuck or failing reader never mutes the agent (INI-042 H5)."""
    try:
        from widgets import producers
        return list(_on_engine(producers.producing(), SOUNDING_WAIT_S) or [])
    except Exception as e:  # noqa: BLE001 — unknown is «nothing sounds»: the line is said
        import logging
        logging.getLogger("zaelar.conversation_host").debug(f"owed: what sounds could not be read ({e!r})")
        return []


def kind_of(r: dict) -> str:   # why it may stop what sounds (`detail.interrupts`): «rule», «message», or ""
    from nucleo.pulse import notices
    return str((notices._row(r).get("detail") or {}).get("interrupts") or "")


def _may_stop(r: dict) -> bool:
    """A line that may stop what sounds, within its source's bound (`detail.every_s` from `detail.from`): the turn is
    spent here, when it really pauses — never when nothing sounded."""
    from nucleo.pulse import notices
    d = notices._row(r).get("detail") or {}
    who, every, now = str(d.get("from") or ""), float(d.get("every_s") or 0), time.time()
    if who and now - _stopped_by.get(who, float("-inf")) < every:
        return False
    if who:
        _stopped_by[who] = now
    return True


def interrupts(r: dict) -> bool:
    """Does this line stop what sounds to be said (`detail.interrupts`, set by who owes it: a reminder or rule of his
    firing)? Data on the row, never its words."""
    from nucleo.pulse import notices
    return bool((notices._row(r).get("detail") or {}).get("interrupts"))


def _pause(key: str, playing: list[str]) -> None:
    """An interrupting line: what sounds is suspended FIRST (the stop's own door), then the line is said; what was
    suspended comes back when it ends (`_back`). A suspension that fails or hangs never mutes the line. What a line
    before it already holds suspended is carried over: suspended once."""
    from widgets import producers
    carried = _carry.pop("ids", [])
    if carried and _carry.pop("stood", None) != producers.moves():
        carried = []                                    # he changed what sounds since: nothing of it is ours to return
    _carry.clear()
    ids = list(carried)
    if playing:
        try:
            ids += list(_on_engine(producers.suspend_all(reason=f"{producers.NOTICE}{key}"), SUSPEND_WAIT_S) or [])
        except Exception as e:  # noqa: BLE001
            import logging
            logging.getLogger("zaelar.conversation_host").warning(f"owed: what sounds was not suspended ({e!r})")
    if ids:
        _paused[key] = (ids, producers.moves())


def _back(key: str, more: bool = False) -> None:
    """The interrupting line `key` ended: what it suspended resumes through each one's declared `resume` — never when he
    stopped or started something meanwhile (`producers.moves` moved), and not yet while another interrupting line
    waits (`more`): it carries what is suspended, and the last one brings it back. One pause, one return."""
    got = _paused.pop(key, None)
    if not got:
        return
    from widgets import producers
    ids, stood = got
    if producers.moves() != stood:
        return                                          # he changed what sounds: his change stands
    if more:
        _carry.update(ids=ids, stood=stood)
        return
    _on_engine(producers.resume(ids, reason=f"notice_done:{key}"), None)


def _return_carried() -> None:
    """What a line left suspended for a next one that will not come (answered, gone): brought back now."""
    from widgets import producers
    ids, stood = _carry.pop("ids", []), _carry.pop("stood", None)
    if ids and stood == producers.moves():
        _on_engine(producers.resume(ids, reason="notice_done"), None)


def _more(account: str = "") -> bool:   # another interrupting line is waiting for the voice
    from memory.api import notices as store
    return any(interrupts(r) for r in store.claimed() if r["dedupe_key"] not in _handed and not _answered(r))


def _hold(r: dict, playing: list[str]) -> None:
    """A line held behind what sounds (INI-042 H5): its VOICE waits, never the line — its card is written at once where
    he reads, its claim keeps its deadline (past it the line goes its written ways), and the hold is told once."""
    key = r["dedupe_key"]
    if key in _held:
        return
    _held.add(key)
    from nucleo.pulse import notice_claim, notices
    notice_claim.paint(key)
    notices._observe(notices._row(r), "held", ",".join(playing))


def _screen_open() -> bool:
    """A screen of his open now (`voice.screens`); unreadable → no: the line waits for its next screen (V2-965)."""
    try:
        return bool(__import__("voice.screens", fromlist=["x"]).open_screens())
    except Exception as e:  # noqa: BLE001
        __import__("loguru").logger.debug(f"owed: screens unreadable ({e!r})")
        return False


class NoticesOwed:
    def next(self, account: str) -> OwedLine | None:
        """The next line owed for the voice — none while something sounds (INI-042 H5: while music, a video or a
        reading plays, the agent says nothing of its own; his own words are answered as ever, they never come here)."""
        from memory.api import notices as store
        from nucleo.conversation_host import look_now
        if look_now._after_turn:
            look_now.turn_over()
        with _lock:
            lines = [r for r in store.claimed() if r["dedupe_key"] not in _handed and not _answered(r)]
        if _carry and not any(interrupts(r) for r in lines):
            _return_carried()
        if not lines:
            return None
        playing = sounding()
        with _lock:
            for r in lines:
                key = r["dedupe_key"]
                if key in _handed:
                    continue
                if playing and not (interrupts(r) and _may_stop(r)):
                    _hold(r, playing)
                    continue
                text, asks = str(r.get("body") or ""), ""
                if interrupts(r) and (playing or _carry.get("ids")):
                    _pause(key, playing)
                    if kind_of(r) == "message" and key in _paused:
                        text, asks = look_now.question(r)   # an urgent message asks whether he looks at it now
                _handed.add(key)
                _held.discard(key)
                return OwedLine(key, text, asks=asks)
        return None

    def arrived(self, account: str) -> list[OwedLine]:
        """The lines held for the voice that nobody took yet — read, never taken: the state shows them (ARRIVED), and an
        answer that carried them settles them."""
        from memory.api import notices as store
        with _lock:
            return [OwedLine(r["dedupe_key"], r.get("body") or "") for r in store.claimed()
                    if r["dedupe_key"] not in _handed and str(r.get("body") or "").strip() and not _answered(r)]

    def settle(self, key: str) -> None:
        from nucleo.pulse import notice_claim
        notice_claim.spoken(key)
        with _lock:
            _handed.discard(key)
        from nucleo.conversation_host import look_now
        if key in look_now._asking:
            look_now.clock(key)             # its question waits for his answer: what it stopped stays stopped for now
            return
        _back(key, _more())

    def release(self, key: str) -> None:
        from nucleo.pulse import notice_claim, notices
        if notice_claim.release(key) and _screen_open():   # its other way at once: the screen open shows it, told
            notices.drain_to_screen(key=key)
        with _lock:
            _handed.discard(key)
        __import__("nucleo.conversation_host.look_now", fromlist=["x"]).close(key, "never_sounded")
        _back(key, _more())

    def owe(self, account: str, key: str, reason: str, *, voice: bool = True, what: str = "", acts: tuple = (),
            rest: str = "not_done") -> None:
        """A run of the manager failed: the line that says so, in his language, through the one ledger, under the key
        the manager gave it (`conv:failed:<request>`): the claim and its `spoken` read the same key. `unknown`: an act
        whose outcome we do not know (`what` names it) — said as not knowing, never as not done. With `acts` (V2-941
        Q3: an automatic end after acts landed, or his stop): what landed and what did not or was let go, worded from
        their receipts (`Words.acted`, a model: off this thread); `stopped` with none: the order he let go, named."""
        import asyncio

        from i18n import langs
        from nucleo.conversation_host.words import PackWords
        from nucleo.pulse import notices
        spec = langs.current_language()

        async def worded():
            text = await asyncio.to_thread(PackWords().acted, list(acts), what, rest)
            await notices.notify("zaelar", text, key=key, speak=voice)
        if acts:
            coro = worded()
        else:
            if reason == "unknown":
                tpl = str(getattr(spec, "effect_unknown", "") or "") or "I don't know whether {what} went through."
                text = tpl.format(what=what or "it")
            elif reason == "stopped":
                tpl = PackWords().line("order_let_go", what) or "I let «{what}» go."
                text = tpl.replace("{what}", " ".join(str(what or "").split())[:140] or "it")
            else:
                lines = getattr(spec, "mute_lines", ()) or ()     # the pack's «I did not answer you»
                text = lines[0] if lines else "Sorry, I lost that. Could you say it again?"
            coro = notices.notify("zaelar", text, key=key, speak=voice)
        try:
            asyncio.get_running_loop().create_task(coro)
        except RuntimeError:
            asyncio.run(coro)
