"""widgets/agenda/day.py — THE DAY'S RECORD: every timed row of one day, from both collections the agenda keeps.

A day lives in two collections: the calendar's `meetings` and the lists' `tasks` that carry an hour. A reader that
looked at one of them and called the day «complete» or «free» spoke over a record that left the other out, and the
card on screen (which placed both) contradicted the answer. So «a day» has ONE owner, this function, and every reader
of a day — `show_day`'s answer, `read_query`, the prompt's today/tomorrow block, the planner — goes through it. Only a
reader of `record` may say a day is complete or free: it read both.

Each row says what it is (`kind`) and carries its own id (identity standard §17/§18): `meetingId` (`mtg…`) for an
appointment, the task's `id` (`atk…`) for a task.
"""
from __future__ import annotations

from . import recur

APPOINTMENT, TASK = "appointment", "task"

#: a task still to do: a done or dropped one is no longer on the day
_LIVE = (None, "todo", "in_progress")


def timed_tasks(db: dict, day: str, today: str) -> list[dict]:
    """The live tasks with an hour that fall on `day`: dated that day, or undated and `day` is today (a timed task with
    no date is today's until it is done — the card and every answer place it on the same day)."""
    out = []
    for t in db.get("tasks") or []:
        if not (isinstance(t, dict) and t.get("startTime") and t.get("status") in _LIVE):
            continue
        if str(t.get("date") or "") == day or (not t.get("date") and day == today):
            out.append(t)
    return out


def _task_row(t: dict, day: str, lists: dict) -> dict:
    row = {"kind": TASK, "id": str(t.get("id") or ""), "title": str(t.get("title") or ""), "date": day,
           "startTime": str(t.get("startTime") or ""), "task": t}
    if t.get("estimateMinutes"):
        row["minutes"] = int(t["estimateMinutes"])
    lid = str(t.get("listId") or "")
    if lid:
        row["list"] = lists.get(lid, lid)
    return row


def record(db: dict, day: str, today: str) -> list[dict]:
    """Every row of `day`, appointments and timed tasks together, in time order (all-day rows first). Each row is
    `{kind, id, title, date, startTime, …}`; each keeps its source row (`meeting`, `task`) for a reader that says more
    of it (its people, its place) — `seen` hands a row as a model reads it, without them."""
    rows = []
    for m in recur.on_date(db.get("meetings") or [], day):
        row = {"kind": APPOINTMENT, "id": str(m.get("meetingId") or ""), "title": str(m.get("title") or ""),
               "date": day, "startTime": "" if m.get("allDay") else str(m.get("startTime") or ""), "meeting": m}
        if m.get("allDay"):
            row["allDay"] = True
        elif m.get("endTime"):
            row["endTime"] = str(m["endTime"])
        rows.append(row)
    lists = {str(l.get("id") or ""): str(l.get("name") or "") for l in db.get("taskLists") or [] if isinstance(l, dict)}
    rows += [_task_row(t, day, lists) for t in timed_tasks(db, day, today)]
    return sorted(rows, key=lambda r: (not r.get("allDay"), r["startTime"]))


def seen(row: dict) -> dict:
    """One row of the record as a model reads it: its fields, an appointment's own as he would read them
    (`details.as_seen`: bookkeeping out), never the source rows."""
    from .details import as_seen
    out = {k: v for k, v in row.items() if k not in ("meeting", "task")}
    if row.get("meeting"):
        extra = {k: v for k, v in as_seen(row["meeting"]).items() if k not in ("repeat", "date") and k not in out}
        out.update(extra)
    return out
