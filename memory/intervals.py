"""WHEN an entry happens: a half-open interval of integer epochs and the clock it is read by (INI-084 step 1).

A piece declares how its time is meant, never memory:

  · `wall`    — a calendar time with no zone, what his card shows («Tuesday 10:00», «all of Tuesday»). It is kept as
                if it were UTC, so no zone is applied on the way in and a day is the same day wherever he asks from:
                a trip never moves «Tuesday» to Monday. An all-day entry is that day's midnight to the next one.
  · `instant` — a moment (a message that went out). It is read against his zone at the time of the question.

`ends` NULL is an open series: the piece that declared it says which days it falls on (`recall(on=)`).
"""
from __future__ import annotations

import calendar
import time as _clock
from datetime import date, datetime, time, timedelta, timezone

WALL, INSTANT = "wall", "instant"
CLOCKS = (WALL, INSTANT)
DAY_S = 86400


def _ints(text: str, sep: str, widths: tuple[int, ...]) -> tuple[int, ...] | None:
    """`text` as numbers of these widths joined by `sep` (a width 0 is 1 or 2 digits); None when it is not."""
    parts = text.split(sep)
    ok = len(parts) == len(widths) and all(p.isascii() and p.isdigit() and (len(p) == w if w else len(p) in (1, 2))
                                           for p, w in zip(parts, widths))
    return tuple(int(p) for p in parts) if ok else None


def day_of(day) -> date | None:
    """`day` (YYYY-MM-DD, anything after it ignored) as a date; None when it is not one."""
    got = _ints(str(day or "")[:10], "-", (4, 2, 2))
    if not got:
        return None
    y, mo, d = got
    return date(y, mo, d) if 1 <= mo <= 12 and 1 <= d <= calendar.monthrange(y, mo)[1] else None


def _hm(hhmm) -> time | None:
    text = str(hhmm or "").strip() or "00:00"
    got = _ints(text, ":", (0, 2)) or (_ints(text, ":", (0, 2, 2)) or (99, 99, 0))[:2]
    return time(*got[:2]) if got[0] < 24 and got[1] < 60 else None


def wall(day: str, hhmm: str = "") -> int | None:
    """The wall epoch of `day` (YYYY-MM-DD) at `hhmm` (HH:MM, midnight when empty); None when unreadable."""
    d, t = day_of(day), _hm(hhmm)
    return calendar.timegm(datetime.combine(d, t).timetuple()) if d and t else None


def wall_interval(day: str, start: str = "", end: str = "", all_day: bool = False) -> tuple[int, int] | None:
    """(starts, ends) of an entry on `day`: all day, or `start`→`end` (an end at or before the start runs past
    midnight; no end is the start's own minute)."""
    s = wall(day)
    if s is None:
        return None
    if all_day or not str(start or "").strip():
        return s, s + DAY_S
    a, b = wall(day, start), wall(day, end) if str(end or "").strip() else None
    if a is None:
        return s, s + DAY_S
    if b is None:
        return a, a + 60
    return a, b if b > a else b + DAY_S


def day_span(day: str, clock: str) -> tuple[int, int] | None:
    """[start, end) of `day` in `clock`: its wall midnight to the next, or his local midnight to the next for an
    instant (his zone at the time of the question)."""
    if clock == WALL:
        s = wall(day)
        return (s, s + DAY_S) if s is not None else None
    d = day_of(day)
    if d is None:
        return None
    a, b = d.timetuple(), (d + timedelta(days=1)).timetuple()
    return int(_clock.mktime(a)), int(_clock.mktime(b))     # his zone now, its own offset on each midnight


def as_day(epoch: int, clock: str) -> str:
    """The day an epoch falls on, read in its clock."""
    if clock == WALL:
        return datetime.fromtimestamp(int(epoch), timezone.utc).date().isoformat()
    return datetime.fromtimestamp(int(epoch)).date().isoformat()
