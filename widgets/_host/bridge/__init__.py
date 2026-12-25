"""A contract widget inside the present engine: what the old doors ask by name is answered here, from the host.

The rows live in the host's own store. After each change the bridge leaves a copy of them where the present core reads a
card's data (`widgets.store`): a copy, that nobody writes back. It all goes away when the core reads `widget.json`.
"""
from __future__ import annotations

import threading

from loguru import logger

from widgets import paths
from widgets._host.bridge import alarms, mail, sends

_lives: dict[str, object] = {}
_guard = threading.Lock()
LOOK_S = 5


def live(inner: str):
    """The one instance of an installed widget, or None."""
    from widgets import store
    folder = paths.contract_dir(inner)
    if not folder:
        return None
    place = store.data_dir(inner)
    with _guard:
        got = _lives.get(inner)
        if got and (got.place != place or got.stale(folder)):
            got.close()
            got = None
        if got is None:
            from widgets._host.bridge.installed import Live
            got = _lives[inner] = Live(inner, folder, place)
        return got


def hook(inner: str, name: str):
    """The hook `name` of a contract widget, for `widgets.hooks`; None when it has none by that name."""
    from widgets._host.bridge.installed import Live
    return getattr(live(inner), name) if getattr(getattr(Live, name, None), "answers", False) else None


def forget(inner: str) -> None:
    """Its folder or its data moved: the next question opens it again."""
    with _guard:
        if got := _lives.pop(inner, None):
            got.close()


def start() -> None:
    """At the engine's start, beside the scheduler's own claimants: the clocks are claimed, and the pulse looks at them now and then."""
    import asyncio
    from nucleo import events
    from nucleo.events import pump, route
    from nucleo.pulse import syncs
    route.claimant(events.CRON_DUE, "widgets", alarms.claim)
    pump.obeys("widgets", alarms.on_claimed)
    sends.listen()
    mail.listen()
    sends.woke(_all())
    moves.woke(_all())
    syncs.register("widgets:sends", LOOK_S, lambda: asyncio.to_thread(lambda back: sends.look(_all(), back), sends.answers()),
                   why="what widgets sent", empty=lambda did: not did)
    syncs.register("widgets:moves", LOOK_S, lambda: asyncio.to_thread(lambda: moves.look(_all())), why="what widgets changed in his mailbox", empty=lambda did: not did)
    syncs.register("widgets:mail", LOOK_S, lambda: mail.beat(_all), why="what his mailbox said", empty=lambda did: not did)
    syncs.register("widgets:clocks", LOOK_S, lambda: asyncio.to_thread(look), why="widget clocks", empty=lambda did: not did)


def _all() -> list:
    """Every installed widget that opens."""
    out = []
    for inner in paths.contract_ids():
        try:
            out.append(live(inner))
        except Exception as e:  # noqa: BLE001 — one that does not open never keeps the others waiting
            logger.warning(f"widgets: {inner} could not be opened ({type(e).__name__}: {e})")
    return out


def look() -> int:
    """The clocks of each widget: one that was cancelled from outside, or lost, is noticed here. How many had something to do."""
    did = 0
    for inner in paths.contract_ids():
        try:
            did += bool(live(inner).keep_up())
        except Exception as e:  # noqa: BLE001 — a widget that fails never keeps the others waiting
            logger.warning(f"widgets: {inner} could not be looked at ({type(e).__name__}: {e})")
    return did
