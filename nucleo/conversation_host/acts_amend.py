"""nucleo/conversation_host/acts_amend.py — `start_task{amends}` (INI-090 S2): his words are the order of the open row
the model names. Split from `acts_tasks` by concern.

The model names the row — its `#n`, or a question's key in OPEN — and his words reach it by its own doors as a change
(`acts_tasks._say_one`, `reads: changes`): a running worker's next words, a queued row's note, a waiting question's
answer door, a parked start's new order (`confirm.amend_start`, with this call's verdicts on it: `confirm.restate`).
Nothing new opens; an ended row answers how it ended and names `reopen_task`; an id OPEN does not hold gives OPEN back.
The row is the model's identity, never read from his words.
"""
from __future__ import annotations

from conversation.ports import ToolResult


def amend(which: str, args: dict, request: str) -> ToolResult:
    from nucleo.conversation_host import acts_tasks
    from nucleo.dispatch import confirm
    row = acts_tasks.numbered(which)
    confirm.restate(str(row["id"]) if row else which.lstrip("#"), acts_tasks.errand_context(args))   # a parked start's
    return acts_tasks._say_one(which, {"text": request, "reads": "changes"})
