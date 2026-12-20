"""Amend an existing row through its own door. Worker input, queued notes and parked starts stay on
the named task. Timers use task_change and ended rows require explicit reopening. When a parked
start changes, store the new context before the answer door judges it. A lost write stops delivery.
"""
from __future__ import annotations

from conversation.ports import ToolResult


def amended(args: dict, request: str) -> ToolResult | None:
    """What his words did to the row `amends` names; None when the call names none (a new task, as before)."""
    which = str(args.get("amends") or "").strip()
    return amend(which, args, request) if which else None


def amend(which: str, args: dict, request: str) -> ToolResult:
    from nucleo import queue
    from nucleo.circuit import later
    from nucleo.conversation_host import acts_tasks
    from nucleo.dispatch import confirm
    row = acts_tasks.numbered(which)
    if row is not None and later.mine(row) and row.get("state") not in queue.ARCHIVED:
        return ToolResult("failed", {"task": f"#{row['num']}", "title": row.get("title"), "delivered": False,
                                     "scheduled": True, "change": {"act": "task_change", "task": f"#{row['num']}"}})
    if confirm.restate(str(row["id"]) if row else which.lstrip("#"), acts_tasks.errand_context(args), row) is False:
        return ToolResult("failed", {"task": which, "delivered": False})
    return acts_tasks._say_one(which, {"text": request, "reads": "changes"})
