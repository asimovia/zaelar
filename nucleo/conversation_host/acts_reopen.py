"""nucleo/conversation_host/acts_reopen.py — bringing an ended task back: by its #number to WORK (the same row, on
his words), by what it was about only to FIND it (its result shown). Split from `acts_tasks` by concern."""
from __future__ import annotations

from conversation.ports import COVER, ToolResult


def _acts_tasks():
    from nucleo.conversation_host import acts_tasks
    return acts_tasks


#: What a find by words did, for the model that reads the receipt: it SHOWED the result; the task did not run again.
SHOWN = "its result is on his screen; the task did NOT run again and is not running — never say it is"


def _reopen(args: dict) -> ToolResult:
    """Bring a task back to WORK by its `task` (#n): the same row, through `numbered` (an ended one is reopened on his
    words, `_reopen_it`; an open one has nothing to reopen). By `query` it only FINDS: the result is shown and the
    receipt says so (INI-083 N10-rest, N17: a find said «reopened», and the model told him the task ran again)."""
    from nucleo.acts import canvas
    from nucleo.conversation_host import routing
    from nucleo.errands import task_recall
    query = str(args.get("query") or "").strip()
    if not query and (which := str(args.get("task") or "").strip()):
        row = _acts_tasks().numbered(which)
        if row is None:
            return _acts_tasks()._not_open(which)
        if row.get("state") not in __import__("nucleo.queue", fromlist=["x"]).ARCHIVED:
            return ToolResult("failed", {"reason": "still_open", "task": f"#{row['num']}", "state": row.get("state")})
        return _reopen_it(row, routing.said() or which, number=which)
    if not query:       # one of the two, always: no find runs on nothing
        return ToolResult("failed", {"reason": "task_or_query", "needs": ["task", "query"]})
    v = task_recall.voice_turn(query, query)
    if v.get("found"):
        return ToolResult("ok", {**v["found"], "note": "Found only. Nothing ran. Check the goal against his words, "
                                 "even for a single hit. Ask for detail if uncertain. Only a new order can restart it."})
    if v.get("show"):
        canvas.apply("show", v["show"], src=f"recall:{v['show']}")
        ended = _ended(str(v.get("id") or ""))                       # how it ended: the row's own words (N9, N17)
        return ToolResult("ok", {"shown": v.get("title") or v["show"], "rebuilt": bool(v.get("rebuilt")),
                                 **({"ended": ended} if ended else {}), "note": SHOWN})
    if v.get("ask"):
        return ToolResult("failed", {"reason": "which_one", "candidates": v["ask"]})
    return ToolResult("failed", {"reason": "nothing_like_it", "start_it_again": bool(v.get("escalate"))})


def _ended(uid: str) -> str:
    """How row `uid` ended, as the row says it: its receipt's sentence (`spoken_delivery.told`, the ONE source, N9),
    else its outcome — so a find answers «how did it end» from the row, never from the model's guess (INI-083 N17)."""
    from nucleo.circuit import ledger
    from nucleo.workers.spoken_delivery import told
    return "" if not uid else told(uid) or str((ledger.store().task_get(uid) or {}).get("outcome") or "")


def _reopen_it(row: dict, words: str, *, number: str = "") -> ToolResult:
    """His words to a task archived a moment ago bring the SAME task back with what it kept (`circuit.reopen.on_words`):
    a worker's errand is relaunched on its row. A message that went, or one dropped, is not brought back."""
    from nucleo.circuit import ending, reopen
    tag, kept = f"#{row['num']}", ending.of(str(row.get("id") or ""))
    if row.get("owner") != "worker":
        return ToolResult("failed", {"reason": "archived", "task": tag, "ended": row.get("state"),
                                     "outcome": str(row.get("outcome") or ""), **({"ending": kept} if kept else {})})
    if ending.refused(row):
        from nucleo.conversation_host import routing
        from nucleo.request import asked
        if number != tag or asked.read(routing.said(), "reopen_task", task=row) != asked.REQUESTED:
            return ToolResult("failed", {"reason": _acts_tasks().NOT_ASKED, "task": tag})
    tid = reopen.on_words(row, words)
    return ToolResult("ok" if tid else "failed", {"task": tag, "reopened": bool(tid), "title": row.get("title"),
                                                  "says": COVER}     # his words handed over: the cover answers
                      if tid else {"reason": "the errand door did not reopen it", "task": tag})
