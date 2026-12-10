"""The lanes of the queue: as many tasks at a time per owner as its declared WIDTH, in order (INI-078 Q-5, `LANES`).

A task of the queue does not start by itself. Its owner waits for its TURN (`my_turn`), and the pulse's beat (`tick`)
gives it: in every lane running fewer than its width (`config/resources.default.json` → `lane_width`, 1 when a lane
declares none), the first `pending` task whose owner is waiting for it is started — a `start` signal, by the pulse —
unless the lane's gate says why not now (the worker lane's is the resource envelope: the voice never starves). Of the
tasks done ON a site (`kind` web: the one browser), at most `browser_width` run at once. A task that leaves its lane
running (it waits for him, or it ends) lets the next one start at once.
"""
from __future__ import annotations

import asyncio
import threading
from typing import Callable

from loguru import logger

from nucleo import queue as _q

#: one lane per owner, each as wide as it declares (`width`)
LANES = _q.OWNERS
#: the task kind that runs ON a site, in the one browser (`start_task` `kind`)
BROWSER_KIND = "web"


def width(lane: str) -> int:
    """How many tasks of this lane run at once (`lane_width`, at least 1)."""
    from nucleo.workers import envelope
    try:
        return max(1, int((envelope.policy().get("lane_width") or {}).get(lane, 1)))
    except (TypeError, ValueError):
        return 1


def _browser_width() -> int:
    from nucleo.workers import envelope
    try:
        return max(1, int(envelope.policy().get("browser_width", 1)))
    except (TypeError, ValueError):
        return 1

_lock = threading.Lock()
#: task id → (its loop, its event, what to tell while it is held) — the owners waiting for a task's turn
_waiters: dict[str, tuple] = {}
#: task id → the last reason told while it waits (told once per change)
_told: dict[str, str] = {}
#: lane → why a task of it cannot start NOW ("" when it can): declared by the lane's owner
_gates: dict[str, Callable[[], str]] = {}


def gate(lane: str, why_not: Callable[[], str]) -> None:
    """The lane's owner declares what may hold its next task (read at every tick)."""
    _gates[lane] = why_not


class Left(Exception):
    """The task left the queue while its owner waited for its turn (cancelled, or archived): it never runs. `second`: it
    did not leave — another session of the same task already waits its turn, and that one runs it."""

    def __init__(self, task_id: str, second: bool = False) -> None:
        super().__init__(task_id)
        self.second = second


async def my_turn(task_id: str, held: Callable[[str], None] | None = None) -> None:
    """Wait until the queue gives this task its turn (`running`). Returns at once when it already has it (a relay, or
    a session resumed on a task that never left its lane). Raises `Left` when the task leaves the queue while it waits:
    a waiter is never left waiting for good."""
    row = _q._store().task_get(task_id) or {}
    if not row.get("owner") or row.get("state") not in (_q.PENDING, _q.RUNNING, _q.WAITING):
        raise Left(task_id)                       # archived (cancelled before its session got here), or not a task
    if row.get("state") == _q.RUNNING:
        return
    if row.get("state") == _q.WAITING:            # resumed while it waited (his answer, a died worker relaunched):
        _q.signal(task_id, "back", by="owner")    # back to the head of its lane, to run when its turn comes
    ev = asyncio.Event()
    with _lock:
        if task_id in _waiters:                   # a second session for a task already waiting: it never runs beside
            raise Left(task_id, second=True)      # the first, nor takes its place — what it brought goes on the row
        _waiters[task_id] = (asyncio.get_running_loop(), ev, held)
    try:
        tick()
        if not ev.is_set() and task_id not in _told:
            _held(task_id, "queued_behind")          # behind the task its lane runs (a gate that held it said why)
        await ev.wait()
        if (_q._store().task_get(task_id) or {}).get("state") != _q.RUNNING:
            raise Left(task_id)
    finally:
        with _lock:
            if _waiters.get(task_id, (None, None))[1] is ev:
                _waiters.pop(task_id, None)
                _told.pop(task_id, None)


def is_task(task_id: str) -> bool:
    """Is this id a task of the queue (a row with an owner, open or archived)? Internal work is not, and never waits for
    a turn."""
    return bool(task_id and (_q._store().task_get(task_id) or {}).get("owner"))


def not_tasks(sessions: list[dict]) -> list[dict]:
    """The sessions that are not tasks of the queue: the queue takes its own back at boot (`queue/boot`)."""
    return [s for s in sessions if not is_task(str(s.get("uid") or ""))]


def waiting(task_id: str) -> bool:
    with _lock:
        return task_id in _waiters


def left(task_id: str) -> None:
    """The task left the queue: whoever waited for its turn is woken, to find it gone (`Left`)."""
    _wake(task_id)


def _wake(task_id: str) -> None:
    with _lock:
        got = _waiters.get(task_id)
    if got is not None:
        loop, ev, _held = got
        loop.call_soon_threadsafe(ev.set)


def _held(task_id: str, why: str) -> None:
    with _lock:
        got = _waiters.get(task_id)
        if got is None or _told.get(task_id) == why:
            return
        _told[task_id] = why
    if got[2] is not None:
        try:
            got[2](why)
        except Exception as e:  # noqa: BLE001 — telling why it waits never decides whether it starts
            logger.debug(f"queue: the held reason of {task_id} not told ({e!r})")


def tick() -> list[str]:
    """Start, in each lane running fewer than its width, its first pending tasks whose owners wait for them — a task on
    a site only while fewer than `browser_width` run. Returns the ids started. Called on the pulse's beat and whenever
    a task leaves its lane's running place.

    CRIT-R19 🔒 · Admission is a limit, not a delay. — nodes 3.178, 3.194"""
    started = []
    lanes = _q.view()
    for lane in LANES:
        running = list(lanes[lane][_q.RUNNING])
        tried: set = set()
        while len(running) < width(lane):
            on_site = sum(str(r.get("kind") or "") == BROWSER_KIND for r in running)
            nxt = next((r for r in lanes[lane][_q.PENDING] if str(r["id"]) not in tried and waiting(str(r["id"]))
                        and not (str(r.get("kind") or "") == BROWSER_KIND and on_site >= _browser_width())), None)
            if nxt is None:
                break
            tried.add(str(nxt["id"]))
            why = ""
            try:
                why = str((_gates.get(lane) or (lambda: ""))() or "")
            except Exception as e:  # noqa: BLE001 — a gate that cannot be read holds nothing
                logger.debug(f"queue: the {lane} lane's gate unread ({e!r})")
            if why:
                _held(str(nxt["id"]), why)
                break
            if _q.signal(str(nxt["id"]), "start", by="pulse"):
                _wake(str(nxt["id"]))
                started.append(str(nxt["id"]))
                running.append(nxt)
    return started
