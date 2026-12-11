"""The `Tools` port's doors on the queue's ORDER (V2-941 Q5, split from `acts_tasks` by concern): his signals on a
task by its #n — urgent or not (`priority`), before another (`move`), paused or going on (`pause`); a timed row's cadence or end (`change`, INI-090 S1). Each is a signal of
his on the row (`nucleo.queue`, `dispatch.control.pause_row`); `acts_tasks.DOORS` serves them.
"""
from __future__ import annotations

from conversation.ports import ToolResult


def numbered(which):
    from nucleo.conversation_host import acts_tasks       # the one reader of a #n (`acts_tasks` serves these doors)
    return acts_tasks.numbered(which)


def _not_open(which) -> ToolResult:
    from nucleo.conversation_host import acts_tasks
    return acts_tasks._not_open(which)


def _priority(args: dict) -> ToolResult:
    from nucleo import queue
    row = numbered(args.get("task"))
    if row is None:
        return _not_open(args.get("task"))
    urgent = str(args.get("urgent", True)).lower() not in ("false", "0", "no")
    ok = queue.signal(str(row["id"]), "priority", by="him", urgent=urgent)
    return ToolResult("ok" if ok else "failed", {"task": f"#{row['num']}", "urgent": urgent} if ok
                      else {"reason": "only a pending task changes its place"})


def _move(args: dict) -> ToolResult:
    from nucleo import queue
    row = numbered(args.get("task"))
    if row is None:
        return _not_open(args.get("task"))
    before = str(args.get("before") or "").strip()
    if before not in ("first", "last"):
        other = numbered(before)
        if other is None:
            return _not_open(before)
        before = str(other["id"])
    ok = queue.signal(str(row["id"]), "move", by="him", before=before)
    return ToolResult("ok" if ok else "failed", {"task": f"#{row['num']}", "moved": True} if ok
                      else {"reason": "only a pending task of the same lane moves"})


def _pause(args: dict) -> ToolResult:
    """His pause of a task by its #n, or his «go on» (`go_on`): a signal of his on its row (`control.pause_row`)."""
    from nucleo.dispatch import control
    row, go_on = numbered(args.get("task")), str(args.get("go_on", False)).lower() in ("true", "1", "yes")
    why = control.pause_row(str(row["id"]), go_on=go_on) if row else "not_open"
    return _not_open(args.get("task")) if why == "not_open" else ToolResult(
        "failed" if why else "ok", {"task": f"#{row['num']}", **({"reason": why} if why else {"paused": not go_on})})


def _change(args: dict) -> ToolResult:
    """A timed row's cadence, end or waiting reminder's words changed by its `#n`: the same row, its receipt read back."""
    which = str(args.get("task") or "").strip()
    from nucleo.circuit import later
    row = numbered(which) if which else None
    if row is None or not later.mine(row):
        return _not_open(which)
    got = later.change(str(row["id"]), **{k: str(args.get(k) or "") for k in ("when", "until", "title")})
    return ToolResult("ok", {"changed": got["task"], "receipt": got}) if got["ok"] else \
        ToolResult("failed", {"reason": got.get("error") or "not_changed", "receipt": got})
