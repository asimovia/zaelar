"""Change a parked start: its context write precedes delivery, and the owner reads his words (INI-103-T14)."""
from conversation.ports import ToolResult


def amend(which: str, args: dict, request: str) -> ToolResult:
    from nucleo import queue
    from nucleo.circuit import asker, later, ledger
    from nucleo.conversation_host import acts_tasks
    from nucleo.dispatch import confirm
    row = acts_tasks.numbered(which)
    if row is not None and later.mine(row) and row.get("state") not in queue.ARCHIVED:
        return ToolResult("failed", {"task": f"#{row['num']}", "title": row.get("title"), "delivered": False,
                                     "scheduled": True, "change": {"act": "task_change", "task": f"#{row['num']}"}})
    uid = str(row["id"]) if row else which.lstrip("#")
    row = row or ledger.get(uid) or {}
    if row.get("state") == "waiting" and row.get("waiting_for") == ledger.USER_ANSWER:
        art = asker.artefact(uid)
        if not confirm.restate(uid, acts_tasks.errand_context(args), row, art):
            return ToolResult("failed", {"task": which, "delivered": False})
    return acts_tasks._say_one(which, {"text": request}, changes=True)     # `amends` IS the change (CRIT-T13g)
