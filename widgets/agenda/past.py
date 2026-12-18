"""widgets/agenda/past.py — a new instant that has already passed is not stored (INI-083 H7, the Advisor's design).

The agenda is the one that knows the instant a call names: its day (`date` or `when`, read by `when._read_date`) and
its hour (`startTime`/`time`, which travels in another field). So the agenda refuses it, through the dry reading
every door a MODEL writes through asks before acting (`contract.would_refuse`, read by `server_api.brain_action`),
never in the act itself — a past slot he picks on the screen is his choice and saves: code `in_the_past` (`contract.IN_THE_PAST`),
with the instant it resolved and the same weekday one week on, in the form a day field takes (`wed 2026-12-16 09:00`)
— rule 0c given as data, no word read. The model calls again with that or asks him; nothing is said for it.

Only an act that makes something TO COME is checked: a meeting, a task, a reminder. A meeting or a task he tells of
as already done says so (`happened: true`, declared in its payload) and is kept as a record.
Limits: an overdue task a model writes as still pending is refused and asked about (it is not `happened`); beyond
the 8 days of DAYS the model computes the day's code itself, at the cost of a retry when it is wrong.
"""
from __future__ import annotations

import datetime as _dt

from widgets.field_types import WEEKDAYS, _weekday_of, coded_day

#: the acts that make something to come, and whether one of them may be a record of what already happened
TO_COME = {"add_meeting": True, "add_task": True, "add_reminder": False}
_HOUR_KEYS = ("startTime", "time")
_clock = lambda: _dt.datetime.fromtimestamp(__import__("time").time())   # the agenda's now, as every reader takes it


def _coded(at: _dt.datetime, hour: str) -> str:
    return f"{WEEKDAYS[at.weekday()]} {at:%Y-%m-%d}" + (f" {hour}" if hour else "")


def _series_ahead(p: dict, now: _dt.datetime | None) -> bool:
    """A write that carries a rule is a SERIES: it is to come while its end (`until`) has not passed, whatever day it
    began — «piano every Tuesday» started two weeks ago still rings next Tuesday."""
    from widgets.agenda import recur
    if not any(p.get(k) not in (None, "", False) for k in recur.RULE_KEYS):
        return False
    until = next((str(p[k])[:10] for k in recur.UNTIL_KEYS if p.get(k)), "")
    return not _weekday_of(until) or until >= f"{(now or _clock()):%Y-%m-%d}"


def refusal(action: str, payload: dict | None, now: _dt.datetime | None = None) -> dict | None:
    """`in_the_past` for a new instant that has already passed (the payload as `series.normalize` leaves it), else
    None. A day with no hour has passed when it is before today; with an hour, when that minute is behind now."""
    from widgets.contract import IN_THE_PAST
    from widgets.agenda import when
    p, now = payload or {}, now or _clock()                  # ONE clock: the day his words name and «has it passed?»
    if action not in TO_COME or (TO_COME[action] and p.get("happened") in (True, "true")) or _series_ahead(p, now):
        return None
    coded = coded_day(p.get("date")) or coded_day(p.get("when"))   # a day field's form, before the door reduces it
    raw_hour = next((str(p[k]) for k in _HOUR_KEYS if str(p.get(k) or "").strip()), "") or (coded or ("", "", ""))[2]
    hour = when._resolve_time(raw_hour.strip()) if raw_hour.strip() else ""
    day = coded[1] if coded else when._read_date(str(p.get("date") or ""), hour, now)
    if not _weekday_of(day) or (hour and (int(hour[:2]) > 23 or int(hour[3:5]) > 59)):   # not an instant: not ours
        return None
    at = _dt.datetime.combine(_dt.date.fromisoformat(day), _dt.time(*map(int, (hour or "23:59").split(":"))))
    if at > now:
        return None
    nxt = at + _dt.timedelta(days=7 * (1 + (now - at).days // 7))
    nxt = nxt if nxt > now else nxt + _dt.timedelta(days=7)
    return {"ok": False, "error": IN_THE_PAST, "resolved": _coded(at, hour), "next": _coded(nxt, hour),
            "detail": f"{_coded(at, hour)} has already passed: call again with the day he meant — "
                   f"{_coded(nxt, hour)} is the same weekday one week on — or ask him; say nothing about it"}
