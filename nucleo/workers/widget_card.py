"""A widget's card on demand: its declared actions and their fields, WITHOUT its data.

Measured: the worker's only way to learn a widget's actions was `read_widget`, which returns the manifest AND the
widget's data (up to 12 KB) — paid in context every time it only needed to know which action takes which field.
`card(wid)` is the declaration alone: what the widget is for, each action with its description, its declared
fields, whether it asks first and whether it leaves the machine, and each collection's fields (the shape the
generic `rows.*` door needs, no rows). The data stays behind `read`. L7 (2026-11-24): also each action's `hint` and
`done_when` and the widget's `worker_guide` — how the app ends a task, so a worker never guesses «the list exists».
"""
from __future__ import annotations

from loguru import logger


def card(wid: str) -> dict:
    """`{"ok": True, "result": {...}}` with the widget's declaration, or `{"ok": False, "error": …}`."""
    try:
        from widgets import naming, runtime
        man = runtime.get(wid)
        if not man:
            _id, several = naming.resolve(wid)
            man = runtime.get(_id) if _id else None
            if not man:
                return {"ok": False, "error": naming.not_found(wid, several)}
            wid = _id
        from widgets import effects, field_types, rows
        acts, notice = {}, False
        for name, spec in (man.get("actions") or {}).items():
            spec = spec if isinstance(spec, dict) else {}
            pay, types = dict(spec.get("payload") or {}), spec.get("types") or {}
            notice |= field_types.key_line(pay, types)[1]
            # each key typed day/notice: its type beside its prose, so the form maps to the key (the key unchanged)
            acts[name] = {"desc": str(spec.get("desc") or ""), "fields": {
                k: (f"({types[k]}) {v}" if types.get(k) in (field_types.DAY, field_types.NOTICE) else v)
                for k, v in pay.items()},
                          **({"hint": str(spec["hint"])} if spec.get("hint") else {}),
                          **({"done_when": spec["done_when"]} if spec.get("done_when") else {}),
                          **({"asks_first": True} if spec.get("confirm") else {}),
                          **({"leaves": True} if effects.leaves(wid, name) else {})}
        out = {"id": wid, "title": str(man.get("title") or wid), "for": str(man.get("whenToUse") or ""),
               "actions": acts, **({"notice_form": field_types.NOTICE_FORM} if notice else {}),
               **({"worker_guide": str(man["worker_guide"])} if man.get("worker_guide") else {})}
        if (schema := rows.schema(wid)):
            out["collections"] = schema
        return {"ok": True, "result": out}
    except Exception as e:  # noqa: BLE001 — the card unread is said, never an empty success
        logger.debug(f"widget_card: {wid} unread ({e!r})")
        return {"ok": False, "error": f"card failed: {type(e).__name__}: {e}"}
