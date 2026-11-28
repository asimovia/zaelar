"""widgets/agenda/confirm.py — the blanks this card fills in its own questions (V2-953): what a list's deletion takes."""
from __future__ import annotations


def confirm_values(action: str, payload: dict) -> dict:
    """The blanks of a list's question (V2-953): `listed` — «: «a», «b» y 1 más», the rows that go. {} otherwise."""
    if action not in ("clear_list", "delete_list"):
        return {}
    from . import data, task_read
    from widgets.confirm_gate import listed
    db = data.load_db()
    raw = payload.get("list") or payload.get("name") or payload.get("listId")
    lst = task_read.pick_list(db, raw)[0] if str(raw or "").strip() else None
    titles = [str(t.get("title") or "?") for t in db.get("tasks", []) if lst and str(t.get("listId") or "") == lst["id"]]
    return {"listed": ": " + listed(titles)} if titles else {}
