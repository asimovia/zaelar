"""nucleo/conversation_host/acts_amend.py — `start_task{amends}` (INI-090 S2): his words are the order of the open row
the model names. Split from `acts_tasks` by concern.

The model names the row — its `#n`, or a question's key in OPEN — and his words reach it by its own doors as a change
(`acts_tasks._say_one`, `reads: changes`): a running worker's next words, a queued row's note, a waiting question's
answer door, a parked start's new order (`confirm.amend_start`, with this call's verdicts on it: `confirm.restate`).
Nothing new opens; an ended row answers how it ended and names `reopen_task`; a live timed row (INI-090 S1: it rings on
its clock, no worker reads words) answers by its `#n` and names `task_change`, the door that changes its cadence or its
lifetime; an id OPEN does not hold gives OPEN back.
The row is the model's identity, never read from his words.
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
    confirm.restate(str(row["id"]) if row else which.lstrip("#"), acts_tasks.errand_context(args))   # a parked start's
    return acts_tasks._say_one(which, {"text": request, "reads": "changes"})
