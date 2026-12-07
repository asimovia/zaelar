"""The agenda's `record` hook (INI-084 step 1): which days an open series falls on.

The manifest declares `meetings` a record of kind `appointment` whose time is wall time (what the card shows) and
whose `repeat` makes a row an open series. Memory keeps the series' first start and asks `occurs` for the days of a
question — the same rule every other reader of a series asks (`recur.occurrences`), so memory never says a day the
card does not show. Pure: a row and a range in, intervals out.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import recur


def _day(epoch: int) -> str:
    return datetime.fromtimestamp(int(epoch), timezone.utc).date().isoformat()


def occurs(row: dict, start: int, end: int) -> list[list[int]]:
    """The wall intervals of `row`'s occurrences inside [start, end) (wall epochs)."""
    from memory import api as memory
    last = _day(int(end) - 1)
    first = (datetime.fromisoformat(_day(int(start))) - timedelta(days=1)).date().isoformat()   # one ending past midnight
    out = []
    for day in recur.occurrences(row, first, last):
        got = memory.wall_interval(day, str(row.get("startTime") or ""), str(row.get("endTime") or ""),
                                   bool(row.get("allDay")))
        if got and got[0] < int(end) and got[1] > int(start):
            out.append([got[0], got[1]])
    return out
