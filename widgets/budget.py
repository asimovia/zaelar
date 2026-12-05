"""widgets/budget.py — what a widget made for a user may cost while it RUNS, applied at the doors that already exist.

The numbers live with the ones `check` measures (`widgets/check/budgets.py`); this module is how the running engine
applies them. They bind a widget whose folder is not engine source — a shipped widget is reviewed by hand.

  · `store.save`        its state file has a size (`state`), and a hook that ran past its time saves nothing (`late`);
  · a hook              `view_data`, an action or a `tick` runs with a deadline (`running`): once past it, it has ENDED —
                        the thread cannot be killed, so what it does afterwards is refused at every door;
  · `tick`              a period no shorter than a minimum (`tick_period`) and a duration (`tick_seconds`);
  · `outcome.call`      so many calls an hour to one provider (`call`);
  · an upload           its data container has a size (`container`).

A widget over a budget breaks nothing: that one call is refused (`Over`) and the widget keeps its last state.
"""
from __future__ import annotations

import contextlib
import os
import threading
import time
from contextvars import ContextVar

from widgets import paths
from widgets.check import budgets as B


class Over(Exception):
    """A budget refused this call. The widget's data is as it was."""


#: (widget id, the monotonic instant its hook ends) for the hook THIS thread runs; None outside one.
_running: ContextVar[tuple[str, float] | None] = ContextVar("widget_budget_running", default=None)
_calls: dict[tuple[str, str], list[float]] = {}
_lock = threading.Lock()


def binds(wid: str) -> bool:
    """Do the budgets bind this widget? One made for the user: its folder is not engine source."""
    folder = paths.dir_for(str(wid or "").split("::", 1)[0])
    return bool(folder) and not paths.is_repo_source(folder)


@contextlib.contextmanager
def running(wid: str, seconds: float):
    """Around one hook of `wid`: it has `seconds`. No-op for a widget the budgets do not bind."""
    if not binds(wid):
        yield
        return
    token = _running.set((str(wid).split("::", 1)[0], time.monotonic() + float(seconds)))
    try:
        yield
    finally:
        _running.reset(token)


def running_widget() -> str:
    """The widget whose hook this thread runs, or ''."""
    return (_running.get() or ("", 0.0))[0]


def late() -> None:
    """Raise when the hook this thread runs is past its time: it ended, and nothing it does now is kept."""
    cur = _running.get()
    if cur and time.monotonic() > cur[1]:
        raise Over(f"widget '{cur[0]}' ran past its time: it ended, and what it does now is not kept")


def state(wid: str, body: str) -> None:
    """The door of `store.save`: a late hook saves nothing, and a bound widget's state has a size."""
    late()
    if len(body) > B.STATE_BYTES // 4 and binds(wid) and len(body.encode("utf-8")) > B.STATE_BYTES:
        raise Over(f"widget '{wid}' state is over {B.STATE_BYTES // 1_000_000} MB: not saved, its last state stands")


def call(provider: str) -> None:
    """The door of `outcome.call`, inside a bound widget's hook: so many calls an hour to one provider."""
    cur = _running.get()
    if not cur:
        return
    late()
    from widgets import access
    if not access.host_allowed(cur[0], provider):
        raise Over(f"widget '{cur[0]}' called {provider}, a host its manifest does not declare: this call was not made")
    now, key = time.monotonic(), (cur[0], str(provider or ""))
    with _lock:
        recent = _calls[key] = [t for t in _calls.get(key, []) if now - t < 3600]
        if len(recent) >= B.CALLS_PER_HOUR:
            raise Over(f"widget '{cur[0]}' made {B.CALLS_PER_HOUR} calls to {key[1]} this hour: this one was not made")
        recent.append(now)


def tick_period(wid: str, period: int) -> int:
    return max(int(period), B.TICK_MIN_S) if binds(wid) else int(period)


def tick_seconds(wid: str) -> float | None:
    """How long one `tick` of this widget may take; None for one the budgets do not bind."""
    return float(B.TICK_SECONDS) if binds(wid) else None


def container(wid: str, folder: str, adding: int) -> str:
    """Why `adding` more bytes do not fit this widget's data container, or ''."""
    if not binds(wid):
        return ""
    held = 0
    for base, _dirs, names in os.walk(folder):
        held += sum(os.path.getsize(os.path.join(base, n)) for n in names if os.path.isfile(os.path.join(base, n)))
    over = held + int(adding) > B.DATA_BYTES
    return f"widget '{wid}' data is over {B.DATA_BYTES // 1_000_000} MB" if over else ""
