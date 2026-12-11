"""The pulse's table of SYSTEM syncs (operator rule 2026-12-11: the pulse is the one waker; T-pulse-one-waker).

An owner (a widget's cycle, later a connector's sync or a keepalive) declares its cadence ONCE, in its own
declaration (a widget's manifest `background`), and registers a row here at boot: `register(owner, every_s, run,
due=)`. Nothing else keeps a clock: each beat of the pulse calls `beat`, and a row whose turn came is started as a task
of its own through the pulse's one dispatch point (`pulse/ran`), so a slow sync never holds the beat and every run is
one record. The table lives in RAM on purpose: a row restarts from now after downtime (no catch-up), so it has no
next instant to persist, and a sync every few seconds never writes the journal.
"""
from __future__ import annotations

import asyncio
import time

_rows: dict[str, dict] = {}
_running: set[asyncio.Task] = set()


def register(owner: str, every_s: float, run, *, due=None, why: str = "cadence", empty=None) -> None:
    """One row: `run()` (sync or async) every `every_s`. `due(now, last, started) -> bool` overrides the plain
    cadence (a widget's presence rule); `empty(result)` says a run did nothing (no record)."""
    _rows[owner] = {"every": max(1.0, float(every_s)), "run": run, "due": due, "why": why, "empty": empty,
                    "started": time.monotonic(), "last": None}


def unregister(owner: str) -> None:
    _rows.pop(owner, None)


def clear() -> None:
    _rows.clear()
    for t in list(_running):
        t.cancel()
    _running.clear()


def owners() -> list[str]:
    return sorted(_rows)


def _due(row: dict, now: float) -> bool:
    if row["due"] is not None:
        return bool(row["due"](now, row["last"], row["started"]))
    return row["last"] is None or now - row["last"] >= row["every"]


def beat(now: float | None = None) -> int:
    """Start every row whose turn came; the number started. Never awaits a sync: each one runs as its own task."""
    from nucleo.pulse import ran
    now = time.monotonic() if now is None else now
    n = 0
    for owner, row in list(_rows.items()):
        if not _due(row, now):
            continue
        row["last"] = now
        task = asyncio.ensure_future(ran.run("sync", owner, row["why"], row["run"], empty=row["empty"]))
        _running.add(task)
        task.add_done_callback(_settled)
        n += 1
    return n


def _settled(task: asyncio.Task) -> None:
    _running.discard(task)
    if not task.cancelled():
        task.exception()          # recorded by `ran` as `error: …`; read here so the loop never warns of it
