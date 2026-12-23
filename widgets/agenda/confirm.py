"""widgets/agenda/confirm.py — the blanks this card fills in its own questions (V2-953): what a list's deletion takes,
and which appointments a cancellation, a move or an invitation names (V2-965)."""
from __future__ import annotations


def confirm_values(action: str, payload: dict) -> dict:
    """The blanks of a question: `listed` — «: «a», «b» y 1 más», the rows a list's deletion takes; `item` — EVERY
    appointment a cancellation names, each with its day and hour; `meeting` — the one an invitation is for. {} otherwise."""
    if action in ("cancel_meeting", "move_meeting", "invite"):
        return _meetings(action, payload)
    if action not in ("clear_list", "delete_list"):
        return {}
    from . import data, task_read
    from widgets.confirm_gate import listed
    db = data.load_db()
    raw = payload.get("list") or payload.get("name") or payload.get("listId")
    lst = task_read.list_by_id(db, raw)[0] if str(raw or "").strip() else None
    titles = [str(t.get("title") or "?") for t in db.get("tasks", []) if lst and str(t.get("listId") or "") == lst["id"]]
    return {"listed": ": " + listed(titles)} if titles else {}


def _meetings(action: str, payload: dict) -> dict:
    """`item`: the appointments a cancellation names by id, ALL of them (never «and N more»: a yes to a batch is a yes to
    what he heard), each «title (day hour)». {} when one id names nothing — the question cannot be asked whole."""
    from . import data, invite, sweep
    from widgets.confirm_gate import _day, listed
    db = data.load_db()
    if action != "cancel_meeting":                       # one appointment, said by its name in the sentence
        if action == "invite":                           # its selector is WHO; the meeting is its own blank
            m = invite.find_meeting(db, payload)
            return {"meeting": str(m.get("title") or "")} if m else {}
        m = next(iter(sweep.named(db, payload)[0]), None)
        return {"item": str(m.get("title") or "")} if m else {}
    rows, unknown = sweep.named(db, payload)
    if unknown or not rows:
        return {}
    day = str(payload.get("date") or "").strip()
    day = data._resolve_date(day) if day else ""
    from . import recur
    # a stretch is named ONCE, by its first and last day (V2-980-T1): never one question per day of it
    names = [f"{m.get('title') or '?'} ({_day(day or str(m.get('date') or ''))}"
             f"{' – ' + _day(recur.stretch(m)) if recur.stretch(m) and not day else ''}"
             f"{'' if m.get('allDay') else ' ' + str(m.get('startTime') or '')})" for m in rows]
    return {"item": listed(names, cap=len(names))}
