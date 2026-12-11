"""widgets/background.py: BACKGROUND EXECUTION for widgets with a CYCLE (V2-034).

A widget does not always work only while it is visible. Some must stay alive even when their card is closed: a
messaging widget receives connector messages, triages them, and writes new information to memory, so if the
operator asks by voice whether there are messages, zaelar answers with current data even if the widget was never
opened. This is a first-class widget-system capability: background execution with a declared cycle
(every 1s / 1m / 1h...).

## Two ways to run in the background (one declarative idea)

A widget declares its cycle in `manifest.json`:

    "background": { "every": "1m" }          # object, or shortcut string "background": "1m", or seconds: 60

  - **passive + `background`**: the lightweight path (new in V2-034). There is no owned process; the pulse (the one
    waker, rule 2026-12-11: each widget is a row of `nucleo/pulse/syncs`, this module keeps no clock) calls
    `data.py:tick()` every `every`, outside the voice hot path (`asyncio.to_thread`, because `data.py` is
    synchronous stdlib code). `tick()` refreshes data (`store.save()` only when it changes -> SSE refresh for the
    open card, no flood because save is idempotent) and writes relevant information to memory
    (`memory.ingest_message`/`memory.write` with `slot` for supersede). Best for pollers/refreshers/dumps that do
    NOT need a live connection.
  - **backed**: the heavier path (already existing, `widgets/supervisor.py`). An `owner.py` has its own process
    and live connection (browser Chromium, messaging connectors). A backed widget is background by nature: its
    owner self-schedules. If it also declares `background`, its row enqueues a `"tick"` command in its
    mailbox every `every`; the owner handles it if it wants to. If it does not declare it, it is not bothered.

## Invariants

  - **Outside the hot path.** Runs in the server loop (lifespan, the same loop as voice and the backed
    supervisor), but passive `tick()` calls go to a thread (`to_thread`), so they never block the event loop or
    the voice turn.
  - **Total isolation.** A `tick()` that crashes or runs long does NOT bring down voice, another widget, or the
    scheduler: it is caught, traced (`observer`, kind `background`), and the scheduler continues. Per-widget
    overlap is avoided; if the previous tick is still running, that cycle is skipped.
  - **Minimum period = 1s.** `every` is normalized to seconds (>=1).
  - **A tick is not activity.** Every tick runs on the engine's own clock (`observability/identity.paced`): what it
    emits, writes or spawns never moves the real-activity clock, so a widget with a cycle cannot keep an idle engine
    from stopping (`nucleo/idle_stop.py`).

## Passive ticks follow presence (V2-872)

A declared `every` is the cadence for a PERSON LOOKING. With no screen open (`voice.screens.open_screens()` empty) a
passive widget ticks at most every `background_idle_every_s` (300; the first such tick that long after the start,
not at boot): measured on a small shared-CPU host, the agenda's 10 s tick made five calendar calls for nobody and
helped spend the CPU quota the voice needed. `"background": {"always": true}` keeps the cadence off-screen.
Do NOT shorten it back for the agenda: its NOTICES are scheduler jobs (`nucleo/pulse/scheduler.py`, scheduled by
`widgets/agenda/reminders.py` when the row is written) firing on their own instant; the tick syncs the calendar,
rolls a series' notice on to its next DAY and drops orphans — none of which needs seconds.
"""
from __future__ import annotations

import asyncio
import importlib
import re

from loguru import logger

from . import runtime

_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
_inflight: set[str] = set()                # wids whose tick is still running (prevents overlap)
_OWNER = "widget:"                         # the owner a widget's row carries in the pulse's sync table


def parse_period(v) -> int | None:
    """Normalize a cycle spec to seconds (minimum 1). Accepts int/float seconds, a dict `{"every": ...}`, or a
    string `"90"`, `"30s"`, `"5m"`, `"1h"`, `"1d"`. Returns None when invalid."""
    if isinstance(v, dict):
        v = v.get("every")
    if isinstance(v, bool):                # bool is a subtype of int; reject it explicitly
        return None
    if isinstance(v, (int, float)):
        return max(1, int(v))
    if isinstance(v, str):
        m = re.fullmatch(r"\s*(\d+)\s*([smhd]?)\s*", v.lower())
        if m:
            return max(1, int(m.group(1)) * _UNITS.get(m.group(2) or "s", 1))
    return None


def background_period(w: dict) -> int | None:
    """The cycle in seconds declared by a widget manifest, or None if it does not run in the background."""
    return parse_period(w.get("background")) if w.get("background") is not None else None


def background_always(w: dict) -> bool:
    """`"background": {"always": true}` — the declared cadence holds with no screen open (V2-872)."""
    bg = w.get("background")
    return isinstance(bg, dict) and bg.get("always") is True


def effective_period(declared_s: int, screens_open: bool, always: bool, idle_every_s: int) -> int:
    """The period a passive widget's tick runs at NOW: the declared one for a person looking (or for a widget that
    declares `always`), and never shorter than `idle_every_s` with no screen open."""
    if always or screens_open:
        return declared_s
    return max(declared_s, int(idle_every_s))


def due(now: float, last: float | None, started: float, declared_s: int, screens_open: bool, always: bool,
        idle_every_s: int) -> bool:
    """Is a tick due at `now`? `last` is the previous tick (None: never ticked since `started`). A first tick with a
    screen open (or `always`) runs at once, as before; without one it waits a full idle period from the start —
    a boot nobody looks at is not a reason to sync."""
    period = effective_period(declared_s, screens_open, always, idle_every_s)
    if last is None:
        if always or screens_open:
            return True
        last = started
    return now - last >= period


def _screens_open() -> bool:
    """Any screen open right now. Read lazily (this module never imports `voice` at import); unreadable → True, the
    declared cadence, which is what the widget had before."""
    try:
        from voice import screens
        return bool(screens.open_screens())
    except Exception:  # noqa: BLE001
        return True


def _idle_every_s() -> int:
    try:
        from nucleo.workers import envelope
        return max(1, int(envelope.policy().get("background_idle_every_s", 300)))
    except Exception:  # noqa: BLE001
        return 300


def _paced():
    """The engine's own clock (`observability/identity.paced`): a tick is scheduled work, never a person, so nothing
    it emits, writes or spawns moves the activity clock the idle stop reads."""
    try:
        from observability import identity
        return identity.paced()
    except Exception:  # noqa: BLE001 — an unreadable identity module never stops a tick
        import contextlib
        return contextlib.nullcontext()


def _emit(label: str, wid: str, text: str = "") -> None:
    try:
        from voice.observer import emit
        with _paced():
            emit("background", label, text=(f"{wid}: {text}" if text else wid), extra={"id": wid})
    except Exception:
        pass


class TickCtx:
    """Context passed by the scheduler to `tick(ctx)`: the sanctioned layer for a passive widget to write to
    memory without importing the core from its data.py (stdlib-only by design; the generator gate enforces it).
    Mirrors the `ctx` in `widget.js`. Everything is best-effort: a write failure does not break the tick."""

    def __init__(self, wid: str):
        self.widget_id = wid

    def remember(self, text: str, *, slot: str | None = None, kind: str = "note",
                 importance: float = 0.4, level: str = "mid", **extra) -> None:
        """Write data to central memory. `slot` gives supersede: the latest value wins instead of accumulating.

        The slot is ALWAYS namespaced with this widget's id (V2-242). Memory's readers separate «the operator's
        own facts» from «pills written by a background job» BY THE SHAPE OF THE KEY — dots for the person
        (`operator.location`), a namespace for background (`<widget>:<key>`); the passive block has excluded the
        namespaced ones since the 2026-07-14 audit, and the worker dossier since `memory_agent` (2026-08-21). That
        convention was a PROMISE with no lock: nothing stopped a tick from writing `operator.location` and minting
        a fact about the person, and nothing stopped an unslotted note from landing under the header «WHAT YOU KNOW
        ABOUT THE OPERATOR». Here the lock is put on the write side, which is the only place that KNOWS a background job
        is the author.

        It is not a blanket ban: a namespaced pill still reaches the reader when the task names it («the weather in
        Soria»), which is the promise the 2026-07-14 note made and this keeps.
        """
        try:
            from memory import api as memory
            meta = {"widget": self.widget_id, **(extra.pop("meta", None) or {})}
            extra.pop("by", None)               # a tick vouches for nothing of his, whatever it asks
            memory.write(text, kind=kind, level=level, importance=importance, slot=self._own_slot(slot),
                         meta=meta, by="outside", **extra)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"background[{self.widget_id}] ctx.remember failed: {e}")

    def _own_slot(self, slot) -> str:
        """`<widget-id>:<whatever was requested>`. Without a slot, `<widget-id>:note` — because nobody filters a
        note WITHOUT a slot either: the convention is read from the key, so a pill without a key enters the
        operator's dossier as if it were theirs, and on top of that accumulates without replacing the previous one."""
        raw = " ".join(str(slot or "").split()).strip()
        base = str(self.widget_id or "widget").strip()
        if not raw:
            return f"{base}:note"
        return raw if raw.startswith(f"{base}:") else f"{base}:{raw}"

    def ingest(self, source: str, entity: str, text: str, **kw):
        """Write incoming data from a source (messaging/feed...) through the typed memory path."""
        try:
            from memory import api as memory
            return memory.ingest_message(source, entity, text, **kw)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"background[{self.widget_id}] ctx.ingest failed: {e}")
            return None

    def save(self, data: dict):
        """Persist the widget store; idempotent, so SSE emits only when it changed."""
        from . import store
        return store.save(self.widget_id, data)


def _call_tick(wid: str):
    """Call the widget's `data.py:tick(ctx)` (synchronous stdlib). Runs in a thread (`to_thread`). Accepts both
    `tick(ctx)` with memory access and `tick()` with no arguments for compatibility."""
    from . import budget, hooks
    with budget.running(wid, budget.tick_seconds(wid) or 0):
        got = hooks.call(wid, "tick", TickCtx(wid), wait=budget.tick_seconds(wid) or hooks.READ_S, strict=True)
        return None if got is hooks.NONE else got


async def _tick_once(wid: str, kind: str) -> str:
    with _paced():
        return await _tick_once_paced(wid, kind)


#: What a cycle that ran nothing returns: the pulse records no run for it (`pulse/ran`, rule 2026-12-11).
QUIET = ("stopped", "held")


#: V2-891 — the shed ladder's `pause_background` rung: while held, no cycle runs (the loops stay up, counting).
_held = {"on": False}


def hold(on: bool) -> None:
    _held["on"] = bool(on)


def held() -> bool:
    return _held["on"]


async def _tick_once_paced(wid: str, kind: str) -> str:
    """One cycle of one widget; its outcome for the pulse's record (`ok`, `owner`, `skipped`, `over`, `error: …`, or
    one of `QUIET`). Never raises but a cancel."""
    # V2-092: when the agent is stopped, cycles do not run. A "stopped agent" that keeps polling connectors and
    # writing to memory is not really stopped. The row is NOT dropped: starting again resumes its cycles.
    try:
        from nucleo import runstate
        if runstate.stopped():
            return "stopped"
    except Exception as e:  # noqa: BLE001 — unreadable: the cycle runs, as it did before
        logger.debug(f"background[{wid}] runstate unreadable: {e!r}")
    if _held["on"]:                          # the host is short of memory: background work gives it back first
        return "held"
    if wid in _inflight or f"{wid}:over" in _inflight:   # previous cycle is still running -> skip this one; do not queue slow work
        return "skipped"
    _inflight.add(wid)
    try:
        if kind == "backed":
            from . import supervisor
            supervisor.enqueue(wid, "tick", {})     # owner decides whether to handle it
            return "owner"
        from . import budget
        cycle = asyncio.ensure_future(asyncio.to_thread(_call_tick, wid))
        try:
            await asyncio.wait_for(asyncio.shield(cycle), budget.tick_seconds(wid))
        except asyncio.TimeoutError:     # it ended (`budget.late`); no new cycle starts while its thread is alive
            _inflight.add(f"{wid}:over")
            cycle.add_done_callback(lambda f: (_inflight.discard(f"{wid}:over"), f.cancelled() or f.exception()))
            return "over"
        return "ok"
    except asyncio.CancelledError:
        raise
    except Exception as e:  # noqa: BLE001
        logger.warning(f"background[{wid}] tick failed (isolated): {e}")
        return f"error: {type(e).__name__}"
    finally:
        _inflight.discard(wid)


def _row_due(period: int, kind: str, always: bool):
    """A BACKED widget's owner gets its command every period; a PASSIVE one ticks only when `due` (presence,
    V2-872) — a beat that is not due costs a dict read, never a tick."""
    idle_every = _idle_every_s()

    def row_due(now: float, last: float | None, started: float) -> bool:
        if kind == "backed":
            return last is None or now - last >= period
        return due(now, last, started, period, _screens_open(), always, idle_every)
    return row_due


def start() -> None:
    """Register, during server lifespan, a row of the pulse's sync table (`nucleo/pulse/syncs`) for every widget
    declaring `background`: the pulse is the one waker (rule 2026-12-11), this module keeps no clock. Idempotent. A passive widget with `background` MUST have `tick()` in data.py; otherwise it is skipped with a
    warning and never breaks startup."""
    from nucleo.pulse import syncs
    for w in runtime.catalog():
        period = background_period(w)
        if not period:
            continue
        wid = w.get("id") or ""
        if not wid or _OWNER + wid in syncs.owners():
            continue
        kind = "backed" if (w.get("kind") or "passive") == "backed" else "passive"
        if kind == "passive":
            if not __import__("widgets.hooks", fromlist=["x"]).has(wid, "tick"):    # absent, or data.py does not load
                logger.warning(f"background[{wid}] declares 'background' but data.py has no tick(); skipped")
                _emit("no_tick", wid)
                continue
        period = __import__("widgets.budget", fromlist=["x"]).tick_period(wid, period)   # a user's widget: a minimum
        syncs.register(_OWNER + wid, period, lambda wid=wid, kind=kind: _tick_once(wid, kind),
                       due=_row_due(period, kind, background_always(w)), empty=lambda r: r in QUIET)
        logger.info(f"background[{wid}] every {period}s ({kind})")
        _emit("start", wid, f"every {period}s ({kind})")


async def stop() -> None:
    """Drop every widget's row from the pulse's table (lifespan finally)."""
    from nucleo.pulse import syncs
    for owner in syncs.owners():
        if owner.startswith(_OWNER):
            syncs.unregister(owner)
    _inflight.clear()


def scheduled() -> list[str]:
    """Ids of widgets with a row in the pulse's sync table, for observability/tests."""
    from nucleo.pulse import syncs
    return [o[len(_OWNER):] for o in syncs.owners() if o.startswith(_OWNER)]
