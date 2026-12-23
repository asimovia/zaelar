"""widgets/agenda/gseries.py — removing a series born in Google: ONE row (`connectors/calendar/series_fold`), ONE order.

  · the whole (`whole`, or no scope on a STRETCH — whole days one after another): ONE delete of its master (the fold
    answers to the master's id), its moved days with it, ONE trash entry; the trash keeps the master's rule, so the
    undo puts the same series back in Google, and a stretch comes back as ONE event with its real end;
  · one day (`date`): that day's own instance id in Google, and the day leaves `googleDays`;
  · from a day on (`from`): the master's rule ends the day before (`series_fold.cut_rule`); the trash keeps the rule
    it had. An RDATE past the cut would stay behind, so the cut is refused and said;
  · no scope on a TRUE series (days apart): `series_needs_scope`, as for the agenda's own series (V2-769 measured
    the model forgetting the day and the whole series going).
A refusal from Google leaves the row as it was. V2-980-T1."""
from __future__ import annotations

from connectors.calendar import series_fold as _fold

from . import gcal
from . import reminders as _rem


def folded(m: dict) -> bool:
    return isinstance(m.get("googleDays"), list) and bool(m["googleDays"])


def _days(m: dict) -> list[str]:
    return [str(d.get("date") or "") for d in m.get("googleDays") or []]


def _from(payload: dict) -> str:
    from .edit import _FROM_KEYS
    return next((str(payload[k]) for k in _FROM_KEYS if str(payload.get(k) or "").strip()), "")


def cancel(db: dict, rows: list[dict], payload: dict, day: str) -> tuple[dict, list[dict]] | None:
    """The cancellation when every row it names is a fold; None otherwise (the agenda's own path decides)."""
    from . import recur
    if not rows or not all(folded(m) for m in rows) or len(rows) != 1:
        return None
    m = rows[0]
    if (raw := _from(payload)):
        return _cut(db, m, raw)
    if day and not payload.get("whole"):
        return _one_day(db, m, day)
    if payload.get("whole") or recur.stretch(m):
        return _whole(db, m)
    days = _days(m)
    why = (f"«{m.get('title')}» se repite ({len(days)} días, del {days[0]} al {days[-1]}): para quitar UN día vuelve "
           f"a llamar con `date`; para borrar la serie entera, con `whole: true`; para dejarla de tener desde un "
           f"día, con `from`. No he borrado nada.")
    return {"ok": False, "code": "series_needs_scope", "error": why, "detail": why}, []


def _cancel_notice(db: dict, m: dict) -> None:
    from . import data as _data
    with _rem.rows_in_hand(db):
        _data._cancel_reminder(m)


def _whole(db: dict, m: dict) -> tuple[dict, list[dict]]:
    from . import meeting_trash, recur, sweep
    keep = dict(m)
    if not recur.stretch(m):                       # a true series: its rule, read before it goes, is the undo
        s = gcal.svc()
        rule = (s.series_rule(m) if s is not None and hasattr(s, "series_rule") else {"ok": False}) or {}
        if not rule.get("ok") or not rule.get("recurrence"):
            return {"ok": True, "removed": 0, "title": str(m.get("title") or ""), "failed": [m.get("title")]}, [m]
        keep["googleRecurrence"] = rule["recurrence"]
    if not gcal.delete_google(m):
        return {"ok": True, "removed": 0, "title": str(m.get("title") or ""), "failed": [m.get("title")]}, [m]
    moved = [x for x in db.get("meetings", []) if x is not m and x.get("source") == "google" and not folded(x)
             and x.get("googleSeriesId") == m.get("googleSeriesId") and x.get("googleCalendarId") == m.get("googleCalendarId")]
    meeting_trash.put(db, "delete", [keep] + moved)        # ONE entry: the series and the days moved out of it
    gone = {id(m), *map(id, moved)}
    db["meetings"] = [x for x in db.get("meetings", []) if id(x) not in gone]
    for x in [m, *moved]:
        _cancel_notice(db, x)
    days = _days(m)
    return {"ok": True, "removed": 1, "title": str(m.get("title") or ""), "date": days[0], "until": days[-1],
            "days": len(days), "cancelled": [sweep.label(m)]}, []


def _settle(db: dict, m: dict) -> None:
    """The row after its days changed: its first day, its stretch end, gone when none is left."""
    days = sorted(m["googleDays"], key=lambda d: str(d.get("date") or ""))
    m["googleDays"] = days
    if not days:
        db["meetings"] = [x for x in db.get("meetings", []) if x is not m]
        return
    m["date"] = str(days[0]["date"])
    end = _fold.stretch_end([str(d["date"]) for d in days], bool(m.get("allDay")))
    if end:
        m["endDate"] = end
    else:
        m.pop("endDate", None)


def _one_day(db: dict, m: dict, day: str) -> tuple[dict, list[dict]]:
    from . import meeting_trash
    d = next((d for d in m["googleDays"] if str(d.get("date") or "") == day), None)
    if d is None:
        return {"ok": False, "error": "not_found", "unknown": [],
                "detail": f"nothing was cancelled: «{m.get('title')}» is not on {day}"}, []
    if not gcal.delete_google({k: v for k, v in m.items() if k != "googleDays"} | {"googleId": d["googleId"]}):
        return {"ok": True, "removed": 0, "title": str(m.get("title") or ""), "failed": [m.get("title")]}, [m]
    meeting_trash.put(db, "gday", [m], day=day)
    if str(m.get("remindFor") or "") == day:
        _cancel_notice(db, m)
        for k in ("reminder_id", "remindAt", "remindAsked", "remindFor"):
            m.pop(k, None)
    m["googleDays"] = [x for x in m["googleDays"] if x is not d]
    _settle(db, m)
    return {"ok": True, "removed": 1, "title": str(m.get("title") or ""), "date": day, "series_kept": bool(m["googleDays"])}, []


def _cut(db: dict, m: dict, raw: str) -> tuple[dict, list[dict]]:
    import datetime as _dt
    from . import data as _data, meeting_trash, recur
    first, ok = recur.parse_until(raw, _dt.date.fromisoformat(_data._today()))
    first = first if ok and first else _data._resolve_date(raw)
    s = gcal.svc()
    rule = (s.series_rule(m) if s is not None and hasattr(s, "series_rule") else {"ok": False}) or {}
    if not rule.get("ok"):
        return {"ok": True, "removed": 0, "title": str(m.get("title") or ""), "failed": [m.get("title")]}, [m]
    cut, why = _fold.cut_rule(rule.get("recurrence") or [], first, bool(m.get("allDay")))
    if why:
        detail = (f"«{m.get('title')}» tiene días sueltos añadidos en Google después del {first}: cortarla dejaría "
                  f"esos días puestos. No he cambiado nada." if why == "rdate_after_cut" else
                  f"no encuentro la regla de «{m.get('title')}» en Google. No he cambiado nada.")
        return {"ok": False, "error": why, "detail": detail}, []
    res = s.set_series_rule(m, cut) or {}
    if not res.get("ok"):
        return {"ok": True, "removed": 0, "title": str(m.get("title") or ""), "failed": [m.get("title")]}, [m]
    meeting_trash.put(db, "gcut", [m], rule_before=rule["recurrence"])
    if str(m.get("remindFor") or "") >= first:
        _cancel_notice(db, m)
        for k in ("reminder_id", "remindAt", "remindAsked", "remindFor"):
            m.pop(k, None)
    m["googleDays"] = [d for d in m["googleDays"] if str(d.get("date") or "") < first]
    _settle(db, m)
    until = (_dt.date.fromisoformat(first) - _dt.timedelta(days=1)).isoformat()
    return {"ok": True, "removed": 0, "title": str(m.get("title") or ""), "until": until, "series_kept": True}, []


def restore(db: dict, entry: dict) -> dict | None:
    """Undo a day taken out of a fold (`gday`: that day again, as its own appointment) or a cut (`gcut`: the master's
    rule as it was; its days come back with the next read). None when the entry is not one of these."""
    kind, rows = entry.get("kind"), entry.get("rows") or []
    if kind not in ("gday", "gcut") or not rows:
        return None
    row = rows[0]
    if kind == "gday":
        from .meeting_trash import _TIES
        fresh = {k: v for k, v in row.items() if k not in _TIES and k not in ("endDate", "meetingId")}
        fresh.update(date=entry.get("day"), fromSeriesId=row.get("meetingId"))
        gcal.commit_meeting(db, fresh)
        return {"ok": True}
    live = next((m for m in db.get("meetings", []) if m.get("meetingId") and m.get("meetingId") == row.get("meetingId")), None)
    s = gcal.svc()
    if live is None or s is None or not (s.set_series_rule(live, entry.get("rule_before") or []) or {}).get("ok"):
        return {"ok": False, "error": "the original series has changed, or Google did not take its rule back"}
    have = set(_days(live))
    live["googleDays"] += [d for d in row.get("googleDays") or [] if str(d.get("date") or "") not in have]
    _settle(db, live)
    return {"ok": True}
