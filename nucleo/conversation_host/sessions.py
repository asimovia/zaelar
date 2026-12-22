"""The registry of conversations (V2-941): ONE `Conversation` per account, in its own runtime, from when a session
switched on asks for it until the last one closes. A second session of the same account (the phone and the desktop)
joins the same conversation: one writer per account (I5). The runtime is started here and stopped here — nothing
else holds one.
"""
from __future__ import annotations

import asyncio
import threading
import time
from typing import Any, Callable

from nucleo.conversation_host.runtime import ConversationRuntime

_lock = threading.Lock()
_live: dict[str, tuple[ConversationRuntime, set[str]]] = {}


def open_(account: str, session: str, make: Callable[[], Any], **runtime_kw) -> ConversationRuntime:
    """The account's runtime, started on its first session; this session joins it."""
    with _lock:
        got = _live.get(account)
        if got is None:
            got = (ConversationRuntime(make, **runtime_kw).start(), set())
            _live[account] = got
        got[1].add(session)
        return got[0]


def get(account: str) -> ConversationRuntime | None:
    with _lock:
        got = _live.get(account)
        return got[0] if got else None


def runtimes() -> list[ConversationRuntime]:
    """Every live conversation's runtime: what the pulse checks for a hung model request (`nucleo/pulse/flows._cut_hung_requests`)."""
    with _lock:
        return [rt for rt, _s in _live.values()]


def words_entered_since(ms: int, own, account: str) -> list:
    """His entries sealed at or after `ms`, not `own`, whose words reached no destination yet in the manager
    inbox of `account` only, the send's own (CRIT-T13c)."""
    rt = get(account)
    inbox = getattr(getattr(rt, "conv", None), "inbox", None)
    return [iv for iv, s in inbox.unresolved() if s >= ms and iv not in own] if inbox else []


def decided_within_s() -> float:
    """How long the manager may take to decide where his words go: a run ends with data or an error within its two
    declared transport timeouts (the request and its stand-in, `Config.model_timeout_max_ms`)."""
    return max((2 * rt.conv.cfg.model_timeout_max_ms / 1000 for rt in runtimes() if getattr(rt.conv, "cfg", None)),
               default=0.0)


async def routed(ivs, account: str) -> bool:
    """Wait until the manager has decided where those entries go — each one resolved, a failed turn's only by a later
    entry of his resolved; False when that did not happen in time: what they held stays held."""
    deadline = time.monotonic() + decided_within_s()
    while set(ivs) & set(words_entered_since(0, (), account)):
        if time.monotonic() > deadline:
            return False
        await asyncio.sleep(0.25)
    return True


def close(account: str, session: str) -> bool:
    """This session leaves; with the last one the runtime stops. True when it stopped."""
    with _lock:
        got = _live.get(account)
        if got is None:
            return False
        got[1].discard(session)
        if got[1]:
            return False
        del _live[account]
    got[0].stop()
    return True


def close_all() -> None:
    with _lock:
        runtimes = [rt for rt, _s in _live.values()]
        _live.clear()
    for rt in runtimes:
        rt.stop()
