"""The door a spoken or model-written reference takes to an agenda act (V2-965): `refs.resolve_ids` turns a title, a
list's name or the number the screen prints into the row's id, and the act reads only the id. A test that speaks the
way he does calls the act through here; a test of the act itself passes the id."""
from __future__ import annotations


def door(action: str, payload: dict) -> dict:
    """`action` as the voice door runs it: its reference resolved to the row's id first, the act's answer after; a
    reference that names no row comes back as the door's refusal (`needs`, the rows it offers), and nothing runs."""
    from widgets import refs
    from widgets.agenda import data
    got = refs.resolve_ids("agenda", action, dict(payload or {}))
    if not got.ok:
        return {"ok": False, "error": "which_one", "needs": got.needs, "rows": got.rows}
    return data.apply_action(action, got.payload)


def mid(title: str, date: str = "") -> str:
    """The `meetingId` of the stored appointment titled `title` (on `date` when given) — what the door would resolve."""
    from widgets.agenda import data
    rows = [m for m in data.load_db().get("meetings") or [] if m.get("title") == title
            and (not date or m.get("date") == date)]
    assert rows, f"no appointment «{title}» {date}"
    return str(rows[0]["meetingId"])


MEETING_ACTS = ("cancel_meeting", "move_meeting", "update_meeting", "open_meeting", "rsvp_meeting", "set_reminder",
                "dedupe_meetings", "invite")
TASK_ACTS = ("update_task", "delete_task", "done", "drop", "snooze", "not_now")
LIST_ACTS = ("rename_list", "clear_list", "delete_list", "show_tasks", "done")


def _list_said(db: dict, said: str) -> dict | None:
    """The list he names: the number he reads beside it is a place (`pos`, resolved by its printed `no`), else the
    list key's own resolver (its id or name; identity standard S1)."""
    from widgets.agenda import task_read
    n = task_read.number_in(str(said))
    if n is not None:
        return next((l for l in task_read.lists(db) if l["no"] == n), None)
    return task_read.pick_list(db, said)[0]


def said(action: str, payload: dict) -> dict:
    """`action` with the payload a model holding the ids would write for what he SAID: a title (with its day and the
    hour it is at now) → that appointment's `meetingId`; a task's number or name in its list → its `taskId`; a list's
    number or name → its id. The test's stand-in for the door's resolution, so a test about what the act DOES keeps
    speaking his words. A reference that names nothing is left out, and the act refuses it."""
    from widgets.agenda import data, task_read
    from widgets.agenda import series
    p = dict(payload or {})
    db = data.load_db()
    if action in MEETING_ACTS:
        ref = str(p.pop("title", None) or p.pop("meeting", None) or "").strip().lower()
        at = str(p.pop("currentTime", None) or "")
        day = data._resolve_date(str(p["date"])) if str(p.get("date") or "").strip() else ""
        if ref:
            rows = [m for m in db.get("meetings") or [] if ref in str(m.get("title") or "").lower()
                    or str(m.get("title") or "").lower() in ref]
            rows = [m for m in rows if not day or series.on(m, day)] or rows
            rows = [m for m in rows if not at or str(m.get("startTime") or "") == at] or rows
            exact = [m for m in rows if str(m.get("title") or "").lower() == ref]
            rows = exact or rows
            if rows:
                p["meetingId"] = rows[0]["meetingId"]
    if action in LIST_ACTS and str(p.get("list") or "").strip() and not (action == "done" and not p.get("all")):
        lst = _list_said(db, p["list"])
        p["list"] = lst["id"] if lst else p["list"]
    if action in TASK_ACTS:
        lst = _list_said(db, p.get("list") or "")
        for k in ("task", "item", "title"):
            if str(p.get(k) or "").strip() and not p.get("taskId"):
                t = task_read.pick_task(db, lst, p[k])[0] if lst else None
                p["taskId"] = t["id"] if t else p[k]
            p.pop(k, None)
        if action != "done" or not p.get("all"):
            p.pop("list", None)
        if action == "done" and p.get("keep") not in (None, "", []):
            keep = p["keep"] if isinstance(p["keep"], list) else [p["keep"]]
            got = [task_read.pick_task(db, lst, k)[0] for k in keep]
            p["keep"] = [t["id"] if t else k for t, k in zip(got, keep)]
    return data.apply_action(action, p)
