"""Each landed write gets a fresh receipt, even when it settles an existing appointment.
The baseline excludes older receipts. askedId identifies the original target when moving
one occurrence creates a separate meetingId. Only the latest KEEP receipts survive.
"""
from __future__ import annotations

import contextvars
import time
import uuid

KEY = "writes"
KEEP = 40

#: The title as the CALL said it, set by `data.apply_action` before any normalisation (`series.normalize`,
#: `edit.day_out_of_title`, `title_when.said_when` all rewrite it): the end state is rendered from the call's raw
#: payload, so that is the spelling the entry must carry. The outermost call wins (an `update_meeting` that hands
#: its hour to `move_meeting` re-enters with a payload already rewritten).
ASKED: contextvars.ContextVar = contextvars.ContextVar("agenda_asked_title", default=None)
#: The appointment id the call named (`meetingId`), set the same way: the outermost call wins.
ASKED_ID: contextvars.ContextVar = contextvars.ContextVar("agenda_asked_id", default=None)


def batch_of(payload: dict) -> str:
    """The ids a batch call named (`meetingIds`), spelled as its end state renders them (`circuit.spec._fill`: a list
    of plain values is told as one, «a, b, c»): the entry and the clause read the SAME batch, every id of it."""
    raw = (payload or {}).get("meetingIds")
    if isinstance(raw, (list, tuple)):
        return ", ".join(str(x) for x in raw)
    return str(raw or "").strip()


def schedule(row: dict) -> str:
    """Compare the actual rule, including interval, weekdays and limit, in its calendar format."""
    from . import recur
    return recur.to_rrule(row.get("repeat")) or row.get("endDate") or "once"


def note(db: dict, action: str, row: dict | None = None, *, title: str = "", asked: str = "", mid: str = "",
         batch: str = "") -> dict:
    """Record that `action` landed on `row` (or on `title` when the row is gone, as in a cancel). `asked` is the
    title as the call said it: the card finds a meeting tolerantly («the dentist» → «Dentist»), and an end state
    rendered from the call's words matches `title|asked~`, so the tolerance of the finder is never read as
    «not done». Returns the entry."""
    r = row if isinstance(row, dict) else {}
    mid = str(r.get("meetingId") or mid or "")
    entry = {"id": uuid.uuid4().hex[:12], "action": str(action or ""), "meetingId": mid,
             "askedId": str(ASKED_ID.get() or mid), "askedIds": str(batch or ""),
             "title": str(r.get("title") or title or ""), "asked": str(ASKED.get() or asked or "")[:160],
             "date": str(r.get("date") or ""),
             "startTime": str(r.get("startTime") or ""), "at": round(time.time(), 3)}
    if action == "add_meeting":
        entry.update(schedule=schedule(r), allDay=r.get("allDay") is True, endTime=r.get("endTime", ""))
    log = db.get(KEY) if isinstance(db.get(KEY), list) else []
    db[KEY] = (log + [entry])[-KEEP:]
    return entry
