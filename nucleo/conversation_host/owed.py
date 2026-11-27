"""The `Owed` port of a switched session (V2-941, v3.1 §1.7, B6): what the engine owes the person lives in ONE ledger,
`notices` (`nucleo/pulse/notices.py`, its claim in `notice_claim.py`). While a session of the manager holds the voice, `notify` paints a line and
CLAIMS it for the voice — no push, no `shown` — and this port hands each claimed line to the manager once, which says
it as it is when it is free and nobody speaks. Said: `spoken`. Not: back to `owed`, for its other ways (the retry, a
push, the next screen). A claim past its deadline goes back by itself (the retry pulse). One consumer at a time.

`voice_live()` is the door `notify` asks; the voice session of the manager sets it (B8). Until then nothing is
claimed, and a notice goes its usual ways.
"""
from __future__ import annotations

import threading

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


class NoticesOwed:
    def next(self, account: str) -> OwedLine | None:
        from memory.api import notices as store
        with _lock:
            for r in store.claimed():
                key = r["dedupe_key"]
                if key not in _handed and not _answered(r):
                    _handed.add(key)
                    return OwedLine(key, r.get("body") or "")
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

    def release(self, key: str) -> None:
        from nucleo.pulse import notice_claim
        notice_claim.release(key)
        with _lock:
            _handed.discard(key)

    def owe(self, account: str, key: str, reason: str, *, voice: bool = True, what: str = "") -> None:
        """A run of the manager failed: the line that says so, in his language, through the one ledger, under the key
        the manager gave it (`conv:failed:<request>`): the claim and its `spoken` read the same key. `unknown`: an act
        whose outcome we do not know (`what` names it) — said as not knowing, never as not done."""
        import asyncio

        from i18n import langs
        from nucleo.pulse import notices
        spec = langs.current_language()
        if reason == "unknown":
            tpl = str(getattr(spec, "effect_unknown", "") or "") or "I don't know whether {what} went through."
            text = tpl.format(what=what or "it")
        else:
            lines = getattr(spec, "mute_lines", ()) or ()     # the pack's «I did not answer you»
            text = lines[0] if lines else "Sorry, I lost that. Could you say it again?"
        try:
            asyncio.get_running_loop().create_task(notices.notify("zaelar", text, key=key, speak=voice))
        except RuntimeError:
            asyncio.run(notices.notify("zaelar", text, key=key, speak=voice))
