"""widgets/agenda/day.py — THE DAY'S RECORD: every timed row of one day, from both collections the agenda keeps.

A day lives in two collections: the calendar's `meetings` and the lists' `tasks` that carry an hour. A reader that
looked at one of them and called the day «complete» or «free» spoke over a record that left the other out, and the
card on screen (which placed both) contradicted the answer. So «a day» has ONE owner, this function, and every reader
of a day — `show_day`'s answer, `read_query`, the prompt's today/tomorrow block, the planner — goes through it. Only a
reader of `record` may say a day is complete or free: it read both.

Each row says what it is (`kind`) and carries its own id (identity standard §17/§18): `meetingId` (`mtg…`) for an
appointment, the task's `id` (`atk…`) for a task. Any other kind of appointment is the one `record` declares in the
manifest (`kinds`: a birthday is `category: birthday`) — its title decides nothing. A timed stretch (`endDate`) is on every day it covers: from its hour on
the first, whole in between, until its end on the last.

`read_rows(collection, lo, hi)` is the seam the generic query door reads a ranged collection through
(`widgets/rows_range.py`): the `record` collection is these rows over every day of [lo, hi], each one as a model
reads it, the series expanded once for the whole range.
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


def kinds() -> dict:
    """{kind: the fields and values that make a row that kind}: the `record` collection's own declaration (`kinds`)."""
    from widgets import rows
    got = rows.spec("agenda", "record").get("kinds")
    return got if isinstance(got, dict) else {}


def _kind(m: dict, declared: dict) -> str:
    return next((k for k, want in declared.items() if isinstance(want, dict) and want
                 and all(str(m.get(f) or "").strip().lower() == str(v).lower() for f, v in want.items())), APPOINTMENT)


def _meeting_row(m: dict, day: str, declared: dict | None = None) -> dict:
    kind = _kind(m, declared or {})
    row = {"kind": kind, "id": str(m.get("meetingId") or ""), "title": str(m.get("title") or ""),
           "date": day, "startTime": "" if m.get("allDay") else str(m.get("startTime") or ""), "meeting": m}
    first = str(m.get("seriesDate") or m.get("date") or "")
    last = recur.last_day({**m, "date": first}) or recur.stretch({**m, "date": first})
    if m.get("allDay"):
        row["allDay"] = True
        if last:                                         # whole days one after another: ONE appointment, its span
            row["span"] = {"from": first, "to": last}
    elif last:                                           # a stretch: its hour on its first day, its end on its last
        row["startTime"] = row["startTime"] if day == first else "00:00"
        row["endTime"] = str(m.get("endTime") or "23:59") if day == last else "23:59"
        row["span"] = {"from": f"{first} {m.get('startTime') or ''}".strip(), "to": f"{last} {m.get('endTime') or ''}".strip()}
    elif m.get("endTime"):
        row["endTime"] = str(m["endTime"])
    return row


def _sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (r["date"], not r.get("allDay"), r["startTime"]))


def records(db: dict, lo: str, hi: str, today: str) -> list[dict]:
    """Every row of every day in [lo, hi], appointments and timed tasks together, in date and time order (all-day rows
    first each day). Each row is `{kind, id, title, date, startTime, …}` and keeps its source row (`meeting`, `task`)
    for a reader that says more of it (its people, its place) — `seen` hands a row as a model reads it, without them."""
    meets = [m for m in db.get("meetings") or [] if isinstance(m, dict)]
    near = [m for m in meets if recur.is_series(m) or recur.last_day(m) or lo <= str(m.get("date") or "") <= hi]
    declared = kinds()
    rows = [_meeting_row(m, str(m.get("date") or ""), declared) for m in recur.expand(near, lo, hi)
            if lo <= str(m.get("date") or "") <= hi]
    lists = {str(l.get("id") or ""): str(l.get("name") or "") for l in db.get("taskLists") or [] if isinstance(l, dict)}
    for t in db.get("tasks") or []:
        if not (isinstance(t, dict) and t.get("startTime") and t.get("status") in _LIVE):
            continue
        day = str(t.get("date") or "") or today            # undated: today's until done
        if lo <= day <= hi:
            rows.append(_task_row(t, day, lists))
    return _sorted(rows)


def record(db: dict, day: str, today: str) -> list[dict]:
    """Every row of `day` (see `records`)."""
    return records(db, day, day, today)


def seen(row: dict) -> dict:
    """One row of the record as a model reads it: its fields, an appointment's own as he would read them
    (`details.as_seen`: bookkeeping out), never the source rows."""
    from .details import as_seen
    out = {k: v for k, v in row.items() if k not in ("meeting", "task")}
    if row.get("meeting"):
        m = row["meeting"]
        extra = {k: v for k, v in as_seen(m).items() if k not in ("repeat", "date", "endDate", "seriesDate", "googleDays")
                 and k not in out}
        out.update(extra)
        if not recur.stretch(m) and (_said := recur.said({**m, "date": m.get("seriesDate") or m.get("date")})):
            out["series"] = _said                        # its rule, or the days of a series born in Google
    return out


def read_rows(collection: str, lo: str, hi: str) -> list[dict] | None:
    """The rows of a ranged collection over [lo, hi] (the generic query door's seam). None: not a ranged collection."""
    if collection != "record" or not (recur._date(lo) and recur._date(hi)):
        return None
    from . import data as _data
    return [seen(r) for r in records(_data.load_db() or {}, lo, hi, _data._today())]

