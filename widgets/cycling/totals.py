"""Cycling — what a period adds up to: ONE function, `totals(db, period)`, read by the home («this week»), the rides
list's month headers and the stats screen (every period, `stats.py`). A period is a calendar span in local time: `week`
(Monday to Sunday), `month`, `year`, or `all` (from the first ride). Only saved rides count (a ride being recorded is
not a total yet). Local time is HIS zone: its owner is the engine's settings (`config/settings.py` `user_zone`, the
zone his screen says, applied to the process), so `astimezone()` here reads it; nothing in the widget decides it.

It answers the span's distance, riding time (the rides' MOVING time, `moving_sec`), climb and number of rides, one bar of km
per sub-period (a week's days, a month's days, a year's months, every year), and the same four figures for the span
before it (none for `all`), so a screen says the change without a second read.
"""
from __future__ import annotations

import calendar
from datetime import datetime, timedelta

from . import engine as E

PERIODS = ("week", "month", "year", "all")
WEEK_STARTS = 0            # Monday (`datetime.weekday()`): the engine has no owner of the week's first day yet


def week_start(day: datetime) -> datetime:
    day = day.replace(hour=0, minute=0, second=0, microsecond=0)
    return day - timedelta(days=(day.weekday() - WEEK_STARTS) % 7)


def _start(period: str, now: datetime, first: datetime | None) -> datetime:
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "week":
        return week_start(day)
    if period == "month":
        return day.replace(day=1)
    if period == "year":
        return day.replace(month=1, day=1)
    return (first or day).replace(hour=0, minute=0, second=0, microsecond=0)


def _previous(period: str, start: datetime) -> datetime | None:
    if period == "week":
        return start - timedelta(days=7)
    if period == "month":
        return (start - timedelta(days=1)).replace(day=1)
    return start.replace(year=start.year - 1) if period == "year" else None


def _bar(period: str, start: datetime, now: datetime, t: datetime | None = None) -> int:
    """The sub-period `t` falls in (with no `t`: how many there are)."""
    if t is None:
        return {"week": 7, "month": calendar.monthrange(start.year, start.month)[1], "year": 12}.get(period,
                                                                                         now.year - start.year + 1)
    return {"week": (t.date() - start.date()).days, "month": t.day - 1, "year": t.month - 1}.get(period, t.year - start.year)


def local(iso) -> datetime | None:
    """An ISO instant as an aware datetime in his zone (see above), or None."""
    ms = E.ts_ms(iso) if iso else None
    return datetime.fromtimestamp(ms / 1000).astimezone() if ms else None


def _moving(r: dict) -> float:
    """A ride's riding time: its moving time (`engine.moving_s`); a ride with no track to read it from, its clock."""
    return r["moving_sec"] if r.get("moving_sec") is not None else r.get("duration_sec") or 0


def add_up(rides: list[dict]) -> dict:
    return {"km": E.jround(sum(r.get("distance_km") or 0 for r in rides), 2),
            "time_sec": int(sum(_moving(r) for r in rides)),
            "climb_m": int(round(sum(r.get("elevation_gain_m") or 0 for r in rides))),
            "rides": len(rides)}


def window(db: dict, period: str, now: datetime | None = None) -> tuple:
    """(period, start, now, the saved rides in it, those of the span before it) — what every figure of a period counts."""
    period = period if period in PERIODS else "week"
    now = (now or datetime.now()).astimezone()
    done = [(s, local(s.get("started_at"))) for s in db.get("sessions") or [] if s.get("status") == "done"]
    done = [(s, t) for s, t in done if t]
    start = _start(period, now, min((t for _, t in done), default=None))
    before = _previous(period, start)
    return (period, start, now, [(s, t) for s, t in done if start <= t <= now],
            [s for s, t in done if before and before <= t < start])


def totals(db: dict, period: str = "week", now: datetime | None = None) -> dict:
    """The figures of the `period` that holds `now` (default: this one), with the span before it."""
    period, start, now, cur, prev = window(db, period, now)
    bars = [0.0] * _bar(period, start, now)
    for s, t in cur:
        bars[_bar(period, start, now, t)] += s.get("distance_km") or 0
    return {"period": period, "start": start.date().isoformat(), **add_up([s for s, _ in cur]),
            "previous": add_up(prev) if period != "all" else None, "bars": [E.jround(k, 2) for k in bars]}
