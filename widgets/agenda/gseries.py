"""widgets/agenda/gseries.py — removing a series born in Google: ONE row (`connectors/calendar/series_fold`), ONE order.

  · the whole (`whole`, or no scope on a STRETCH — whole days one after another): ONE delete of its master (the fold
    answers to the master's id), its moved days with it, ONE trash entry; the trash keeps the master's rule, so the
    undo puts the same series back in Google, and a stretch comes back as ONE event with its real end;
  · one day (`date`): that day's own instance id in Google, and the day leaves `googleDays`;
  · from a day on (`from`): the master's rule ends the day before (`series_fold.cut_rule`); the trash keeps the rule
    it had. An RDATE past the cut would stay behind, so the cut is refused and said;
  · no scope on a TRUE series (days apart): `series_needs_scope`, as for the agenda's own series (V2-769 measured
    the model forgetting the day and the whole series going).
  · a window cleared over it (`take_days`): those days' instances, or ONE delete when the window holds all of them;
  · a move: one day → that instance in Google, then a row of its own with `fromSeriesId`; every day at a new hour →
    its master. A new day for the whole series is Google's to give: refused and said.
WHICH of these an order means is `reach.scope`'s answer, never decided here. A refusal from Google leaves the row as
it was. V2-980-T1."""
from __future__ import annotations

from connectors.calendar import series_fold as _fold

from widgets.say import say

from . import gcal
from . import reminders as _rem


def folded(m: dict) -> bool:
    return isinstance(m.get("googleDays"), list) and bool(m["googleDays"])


def _days(m: dict) -> list[str]:
    return [str(d.get("date") or "") for d in m.get("googleDays") or []]


def cancel_one(db: dict, m: dict, what: str, val: str, into: list | None = None) -> tuple[dict, list[dict]]:
    """Cancel what `reach.scope` read of this fold: the whole, one day, or from a day on."""
    from . import reach
    if what == reach.FROM:
        return _cut(db, m, val, into)
    if what == reach.DAY:
        return _one_day(db, m, val, into)
    return _whole(db, m, into)


def take_days(db: dict, m: dict, days: list[str], into: list) -> tuple[int, list[dict]]:
    """A window cleared over this fold: every day of it inside → ONE delete of the master; else each day's instance.
    `(removed, stuck)`."""
    have = set(_days(m))
    if have and have <= set(days):
        res, stuck = _whole(db, m, into)
        return int(res.get("removed") or 0), stuck
    gone, stuck = 0, []
    for d in sorted(set(days) & have):
        res, st = _one_day(db, m, d, into)
        gone += int(res.get("removed") or 0) if res.get("ok") else 0
        stuck += st
    return gone, stuck


def move(db: dict, m: dict, payload: dict, day: str, rawnew: str, rawtime: str) -> dict:
    """Move one day of a fold (its instance in Google, then a row of its own with `fromSeriesId`) or every day of it
    to a new hour (its master in Google). What Google cannot take from here is refused and said; nothing changes."""
    from . import data as _d, edit
    title = m.get("title")
    from . import reach
    if day and not reach.whole(payload):
        d = next((x for x in m["googleDays"] if str(x.get("date") or "") == day), None)
        if d is None:
            return {"ok": False, "error": say(
                "agenda", "fold_not_on_day",
                "«{title}» doesn't fall on {day} — tell me which day it is", title=title, day=day)}
        new_date = _d._resolve_date(rawnew, at=_d._resolve_time(rawtime) if rawtime else "") if rawnew else day
        if m.get("allDay") and rawtime:
            return {"ok": False, "error": say(
                "agenda", "fold_all_day_no_hour_on_a_day",
                "«{title}» takes whole days: I don't put an hour on one of its "
                "days. I haven't changed anything.", title=title)}
        start = "" if m.get("allDay") else (_d._resolve_time(rawtime) if rawtime else str(m.get("startTime") or ""))
        end = "" if m.get("allDay") else edit.end_of(m, payload, start)
        if (new_date, start, end) == (day, str(m.get("startTime") or "") if start else "", str(m.get("endTime") or "") if end else ""):
            return edit.unchanged({**m, "date": day}, new_date, start, end) or {"ok": False, "error": "no_change"}
        one = {k: v for k, v in m.items() if k not in ("googleDays", "endDate", "meetingId", "reminder_id", "remindAt",
                                                       "remindAsked", "remindFor", "googleUpdated")}
        one.update(date=new_date, googleId=d["googleId"], fromSeriesId=m.get("meetingId"),
                   googleOriginal=day if m.get("allDay") else f"{day} {m.get('startTime') or ''}".strip())
        if not m.get("allDay"):
            one.update(startTime=start, endTime=end)
        if not gcal.patch_google(one) or one.get("patchPending"):
            return {"ok": False, "error": say(
                "agenda", "fold_google_refused_the_day",
                "Google didn't accept moving that day of «{title}». I haven't "
                "changed anything.", title=title)}
        if str(m.get("remindFor") or "") == day:
            _cancel_notice(db, m)
            for k in ("reminder_id", "remindAt", "remindAsked", "remindFor"):
                m.pop(k, None)
        m["googleDays"] = [x for x in m["googleDays"] if x is not d]
        _settle(db, m)
        if start:
            jid, at = _d._schedule_reminder(str(title or "Cita"), new_date, start)
            if jid:
                one["reminder_id"], one["remindAt"] = jid, at
        db.setdefault("meetings", []).append(one)
        return {"ok": True, "row": one}
    if rawnew:
        return {"ok": False, "error": say(
            "agenda", "fold_days_are_googles",
            "«{title}» repeats in Google: here I move ONE of its days (with "
            "`date`) or the hour of all of them; changing the series' days is"
            " done in Google. I haven't changed anything.", title=title)}
    if m.get("allDay"):
        return {"ok": False, "error": say(
            "agenda", "fold_all_day_no_hour",
            "«{title}» takes whole days: it has no hour to move. I haven't "
            "changed anything.", title=title)}
    start = _d._resolve_time(rawtime) if rawtime else str(m.get("startTime") or "")
    end = edit.end_of(m, payload, start)
    if (_same := edit.unchanged(m, str(m.get("date") or ""), start, end)):
        return _same
    s = gcal.svc()
    if s is None or not hasattr(s, "set_series_time") or not (s.set_series_time(m, start, end) or {}).get("ok"):
        return {"ok": False, "error": f"Google no ha aceptado la hora nueva de «{title}». No he cambiado nada."}
    edit.remember_where(m)
    _cancel_notice(db, m)
    for k in ("reminder_id", "remindAt", "remindAsked", "remindFor"):
        m.pop(k, None)
    m["startTime"], m["endTime"] = start, end
    nxt = _rem.upcoming(m) or str(m.get("date") or "")
    jid, at = _d._schedule_reminder(str(title or "Cita"), nxt, start)
    if jid:
        m["reminder_id"], m["remindAt"], m["remindFor"] = jid, at, nxt
    return {"ok": True, "row": m}


def _cancel_notice(db: dict, m: dict) -> None:
    from . import data as _data
    with _rem.rows_in_hand(db):
        _data._cancel_reminder(m)


def _whole(db: dict, m: dict, into: list | None = None) -> tuple[dict, list[dict]]:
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
    meeting_trash.put(db, "delete", [keep] + moved, into=into)   # ONE entry: the series and the days moved out of it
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


def _one_day(db: dict, m: dict, day: str, into: list | None = None) -> tuple[dict, list[dict]]:
    from . import meeting_trash
    d = next((d for d in m["googleDays"] if str(d.get("date") or "") == day), None)
    if d is None:
        return {"ok": False, "error": "not_found", "unknown": [],
                "detail": f"nothing was cancelled: «{m.get('title')}» is not on {day}"}, []
    if not gcal.delete_google({k: v for k, v in m.items() if k != "googleDays"} | {"googleId": d["googleId"]}):
        return {"ok": True, "removed": 0, "title": str(m.get("title") or ""), "failed": [m.get("title")]}, [m]
    meeting_trash.put(db, "gday", [m], into=into, day=day)
    if str(m.get("remindFor") or "") == day:
        _cancel_notice(db, m)
        for k in ("reminder_id", "remindAt", "remindAsked", "remindFor"):
            m.pop(k, None)
    m["googleDays"] = [x for x in m["googleDays"] if x is not d]
    _settle(db, m)
    return {"ok": True, "removed": 1, "title": str(m.get("title") or ""), "date": day, "series_kept": bool(m["googleDays"])}, []


def _cut_plan(m: dict, raw: str) -> tuple[str, list, list, dict | None]:
    """`(first day gone, rule now, rule after the cut, refusal)` for «from a day on», read before anything is touched."""
    import datetime as _dt
    from . import data as _data, recur
    first, ok = recur.parse_until(raw, _dt.date.fromisoformat(_data._today()))
    first = first if ok and first else _data._resolve_date(raw)
    s = gcal.svc()
    rule = (s.series_rule(m) if s is not None and hasattr(s, "series_rule") else {"ok": False}) or {}
    if not rule.get("ok"):
        return first, [], [], {"ok": False, "error": "no_rule",
                               "detail": f"no he podido leer la regla de «{m.get('title')}» en Google. No he cambiado nada."}
    cut, why = _fold.cut_rule(rule.get("recurrence") or [], first, bool(m.get("allDay")))
    if why:
        detail = (f"«{m.get('title')}» tiene días sueltos añadidos en Google después del {first}: cortarla dejaría "
                  f"esos días puestos. No he cambiado nada." if why == "rdate_after_cut" else
                  f"no encuentro la regla de «{m.get('title')}» en Google. No he cambiado nada.")
        return first, [], [], {"ok": False, "error": why, "detail": detail}
    return first, list(rule.get("recurrence") or []), cut, None


def check(m: dict, what: str, val: str) -> dict | None:
    """The refusal this fold would answer to the order, found BEFORE any row of it is touched; None when it can go."""
    from . import reach
    if what == reach.FROM:
        return _cut_plan(m, val)[3]
    if what == reach.DAY and val not in _days(m):
        return {"ok": False, "error": "not_found", "unknown": [],
                "detail": f"nothing was cancelled: «{m.get('title')}» is not on {val}"}
    return None


def _cut(db: dict, m: dict, raw: str, into: list | None = None) -> tuple[dict, list[dict]]:
    import datetime as _dt
    from . import meeting_trash
    first, before, cut, refusal = _cut_plan(m, raw)
    if refusal is not None:
        return refusal, []
    s = gcal.svc()
    rule = {"recurrence": before}
    res = s.set_series_rule(m, cut) or {}
    if not res.get("ok"):
        return {"ok": True, "removed": 0, "title": str(m.get("title") or ""), "failed": [m.get("title")]}, [m]
    meeting_trash.put(db, "gcut", [m], into=into, rule_before=rule["recurrence"])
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
