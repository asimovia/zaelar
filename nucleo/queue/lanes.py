"""Only a waiting owner can start. Tick and explicit safe-point handoffs share the queue writer lock."""
from __future__ import annotations

import asyncio
from typing import Callable

from loguru import logger

from nucleo import queue as _q

LANES = _q.OWNERS
BROWSER_KIND = "web"


def width(lane: str) -> int:
    from nucleo.workers import envelope
    return _capacity((envelope.policy().get("lane_width") or {}).get(lane, 1))


def _browser_width() -> int:
    from nucleo.workers import envelope
    return _capacity(envelope.policy().get("browser_width", 1))


def _capacity(value):
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return 1


_lock = _q._lock
#: task id → (its loop, its event, what to tell while it is held) — the owners waiting for a task's turn
_waiters: dict[str, tuple] = {}
_told: dict[str, str] = {}
_gates: dict[str, Callable[[], str]] = {}


def gate(lane: str, why_not: Callable[[], str]) -> None:
    _gates[lane] = why_not


class Left(Exception):
    """Archived, or a duplicate waiter when second is set."""
    def __init__(self, task_id: str, second: bool = False) -> None:
        super().__init__(task_id)
        self.second = second


async def my_turn(task_id: str, held: Callable[[str], None] | None = None) -> None:
    """Wait for running, return on relay, or raise Left if archived while waiting."""
    ev = asyncio.Event()
    with _lock:
        row = _q._store().task_get(task_id) or {}
        if not row.get("owner") or row.get("state") not in (_q.PENDING, _q.RUNNING, _q.WAITING):
            raise Left(task_id)                       # archived (cancelled before its session got here), or not a task
        if row.get("state") == _q.RUNNING:
            return
        if row.get("state") == _q.WAITING:            # resumed while it waited (his answer, a died worker relaunched):
            _q.signal(task_id, "back", by="owner")    # back to the head of its lane, to run when its turn comes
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
    return bool(task_id and (_q._store().task_get(task_id) or {}).get("owner"))


def not_tasks(sessions: list[dict]) -> list[dict]:
    return [s for s in sessions if not is_task(str(s.get("uid") or ""))]


def waiting(task_id: str) -> bool:
    with _lock:
        return task_id in _waiters


def left(task_id: str) -> None:
    """Wake a task that left pending. Its owner checks whether it started or left the queue."""
    if got := _waiters.get(task_id):  # always under the writer lock
        got[0].call_soon_threadsafe(got[1].set)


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


def wants_turn(uid: str) -> bool:
    """Only explicit requests can stop a worker, never ordinary queue position."""
    with _lock:
        return bool(_handoff(uid))


def _handoff(uid: str) -> str:
    if _q._first not in _waiters:
        return ""
    lane = _q.view()["worker"]
    pending, running = lane[_q.PENDING], lane[_q.RUNNING]
    owner = next((r for r in running if r["id"] == uid), None)
    if not pending or pending[0]["id"] != _q._first or not owner or owner.get("phase") == _q.FOLLOWING:
        return ""
    free = width("worker") - len(running)
    slots = _browser_width() - sum(r["kind"] == BROWSER_KIND for r in running) if pending[0]["kind"] == BROWSER_KIND else 1
    if free < 0 or slots < 0 or (not slots and owner["kind"] != BROWSER_KIND):
        return ""
    try:
        # Closing the owner can itself free the missing memory. Only tick admits the replacement.
        hold = _gates["worker"]() if "worker" in _gates else ""
        if uid in _waiters or (hold != "waiting_room" and (hold or (free and slots))):
            return ""
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"queue: cannot transfer a turn ({exc!r})")
        return ""
    return pending[1]["id"] if len(pending) > 1 else "last"


def yield_to_first(uid: str) -> bool:
    """Revalidate after checkpoint and shutdown. Resume by id behind the chosen task."""
    with _lock:
        before = _handoff(uid)
        if not before or not _q.signal(uid, "back", by="owner", _behind=before):
            return False
        if (_q._store().task_get(uid) or {}).get("state") != _q.PENDING:
            return False
        _q._first = ""
        tick()
        return True


def tick() -> list[str]:
    """Admit in lane order, respecting browser capacity and the owner's gate.
    CRIT-R19 🔒 · Admission is a limit, not a delay. — nodes 3.178, 3.194"""
    started = []
    with _lock:
        for lane, rows in _q.view().items():
            running = rows[_q.RUNNING]
            limit = width(lane)
            for nxt in rows[_q.PENDING]:
                if len(running) >= limit:
                    break
                tid = str(nxt["id"])
                if tid not in _waiters:
                    continue
                if nxt["kind"] == BROWSER_KIND and sum(r["kind"] == BROWSER_KIND for r in running) >= _browser_width():
                    continue
                try:
                    why = _gates[lane]() if lane in _gates else ""
                except Exception as e:  # noqa: BLE001
                    logger.debug(f"queue: the {lane} lane's gate unread ({e!r})")
                    why = "waiting_host"  # No sample is not permission to consume memory.
                if why:
                    _held(tid, why)
                    break
                if _q.signal(tid, "start", by="pulse"):
                    left(tid)
                    started.append(tid)
                    running.append(nxt)
    return started
