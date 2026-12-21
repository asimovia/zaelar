"""Render end states using the same dates, hours and identities the agenda stores."""
from __future__ import annotations

from . import edit
from .when import _resolve_date, _resolve_time

def spec_call(action: str, payload: dict) -> tuple[str, dict]:
    p = dict(payload or {})
    if action == "show_day":
        import datetime as dt
        from .meeting_views import view_target
        lens, anchor = view_target(p)
        if lens == "week":
            day = dt.date.fromisoformat(anchor)
            return action, {"lens": lens, "shown": (day - dt.timedelta(days=day.weekday())).isoformat()}
        if lens in ("month", "list"):
            return action, {"lens": lens, "shown": anchor[:7]}
        return action, {"lens": "day", "shown": lens}
    if action in ("clear_list", "delete_list"):
        return _the_list(action, p)
    if action == "add_meeting":
        from . import actions, data, series, writes
        # Preview on a copy: only the booking may spend the proposed slot.
        p = actions.booking(dict(data.load_db()), series.normalize(p, instant=True))
        if p is None:
            return action, {"schedule": "invalid"}
        row, why = actions.meeting_shape(p, str(p.get("title") or "").strip())
        if not any(p.get(k) for k in ("endTime", *edit._DUR_KEYS)):
            row.pop("endTime", None)  # a default hour is not a request to resize an existing twin
        # An omitted hour allows a richer timed twin. An explicit all-day request does not.
        return action, {**row, "allDay": True if p.get("allDay") is True else None,
                        "schedule": "invalid" if why else writes.schedule(row)}
    if action == "add_reminder":
        return action, _the_notice(p)
    if action == "update_task":
        p = _the_task_change(p)
    if action == "done" and p.get("all") is True:      # a whole list: what it owes is read in THAT list
        from . import data, task_read
        raw = p.get("list") or p.get("listId")
        lst = (task_read.list_by_id(data.load_db(), raw) if str(raw or "").strip()
               else task_read.pick_list(data.load_db(), task_read.GENERAL))[0]
        p = {**p, **({"doneListId": lst["id"]} if lst else {})}
    if action == "update_meeting" and any(str(p.get(k) or "").strip() for k in edit.TIME_KEYS):
        action = "move_meeting"
    for k in ("startTime", "newTime", "endTime", "newEndTime"):     # the act's own fields
        if isinstance(p.get(k), str) and p[k].strip():
            p[k] = _resolve_time(p[k])
    at = str(p.get("newTime") or p.get("startTime") or "")
    for k in ("date", "newDate") + (("from",) if action == "cancel_meeting" else ()):   # there `from` is a DAY
        if isinstance(p.get(k), str) and p[k].strip():
            p[k] = _resolve_date(p[k], at=at)
    return action, p


def _the_list(action: str, p: dict) -> tuple[str, dict]:
    """A list named by its id owes its end state over that id (`listId`), read by the same `list_by_id` the act and its
    radius use (V2-965: the door resolved his name or number to it): no task left in it, and for `delete_list` the list
    gone too. General is only emptied, so its delete owes `clear_list`'s end state. An id no list has leaves `listId`
    out: the end state stays unverifiable."""
    raw = p.get("list") or p.get("name") or p.get("listId")
    if not str(raw or "").strip():
        return action, p
    from . import data, task_read
    lst = task_read.list_by_id(data.load_db(), raw)[0]
    if lst is None:
        return action, p
    p["listId"] = lst["id"]
    return ("clear_list" if action == "delete_list" and lst["id"] == task_read.GENERAL else action), p


def _the_task_change(p: dict) -> dict:
    """What an `update_task` owes is what it CHANGED, as the row keeps it: its hour by the act's own reader, its status
    in the row's two words, the list it moved to by its id (the day is resolved below, as every act's). A change the
    call does not carry owes nothing — its key is left out of the clause."""
    from . import data, task_read, tasklists
    raw = str(p.get("time") or p.get("startTime") or p.get("at") or "").strip()
    p["time"] = _resolve_time(raw) if raw else ""
    p["status"] = tasklists.status_of(p.get("status"), "")
    moved = p.get("newList") or p.get("new_list") or p.get("toList")
    dest = task_read.pick_list(data.load_db(), moved)[0] if str(moved or "").strip() else None
    return {**p, **({"newListId": dest["id"]} if dest else {})}


def _the_notice(p: dict) -> dict:
    """A loose notice owes its row in the agenda (`reminders`, the card's `systemTasks`): the day, hour and name the act
    will schedule, read by the act's own readers (`series.normalize`, `notice.in_the_cards_shape`, `bound`, `entry_name`). «Set» is said
    from that row re-read, never from the scheduler's ok (H6). A call the act would ask about owes nothing: no keys."""
    from . import notice, series
    shaped = notice.in_the_cards_shape(series.normalize(p, instant=True))    # as `data._apply_action` hands it over
    b = notice.bound(shaped)
    if b["verdict"] != "met" or not notice.entry_name(shaped):
        return p
    day, _, hour = b["at"].partition(" ")
    return {**p, "notice_day": day, "notice_hour": hour, "notice_name": notice.entry_name(shaped)}

