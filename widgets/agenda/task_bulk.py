"""widgets/agenda/task_bulk.py — «mark them all done except the police one»: one act over a whole list.

`done` marked ONE task. Said over a list, the model made one act per task — and each act is a moment in which he can
speak on and the rest is held (cloud session of 2026-12-03: three acts held, none done). `done {all: true}` marks every
pending task of the list he names in one act, keeping the ones he names in `keep`.

The keepers are task ids (V2-965: the door resolved his «menos la de la policía» to them), and one that names no
task of the list REFUSES the act with the list's rows as candidates — «all but that one» never becomes «all» because
that one was not found (the agenda's rule for every «except», V2-720). Nothing pending to mark is said, never an ok.
"""
from __future__ import annotations

from . import task_read


def done_all(db: dict, p: dict, which, today: str, rows_named) -> dict:
    """`which(db, why, lst)` is the module's «which one?» answer; `rows_named` its reader of a list of names."""
    raw = p.get("list") or p.get("listId")
    lst, why = task_read.list_by_id(db, raw) if str(raw or "").strip() else task_read.pick_list(db, task_read.GENERAL)
    if not lst:
        return which(db, why)
    kept: dict[str, str] = {}
    for tid in rows_named(p.get("keep")) if p.get("keep") not in (None, "", []) else ():
        t = task_read._raw_task(db, tid)
        if t is None or str(t.get("listId") or task_read.GENERAL) != lst["id"]:
            return which(db, f"«{tid}» is not the id of a task of the list «{lst['name']}»", lst)
        kept[t["id"]] = str(t.get("title") or "")
    marked = []
    for row in task_read.items(db, lst["id"]):
        if row["status"] == "done" or row["id"] in kept:
            continue
        t = task_read._raw_task(db, row["id"])
        t["status"], t["updatedAt"] = "done", today
        marked.append(row["title"])
    if not marked:
        return {"ok": False, "error": f"the list «{lst['name']}» has no pending task to mark"
                                      + (" besides the ones kept" if kept else "")}
    return {"ok": True, "list": lst["id"], "marked": marked, "kept": list(kept.values())}
