"""Cycling — what a period adds up to: ONE function, `totals(db, period)`, read by the home («this week») and, later,
by the stats screen (the other periods). A period is a calendar span in the engine's local time: `week` (Monday to
Sunday), `month`, `year`. Only saved rides count (a ride being recorded is not a total yet).

It answers the span's distance, riding time, climb and number of rides, one bar per day (week) for the chart, and the
same four figures for the span before it, so the screen can say the change without a second read.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import engine as E

PERIODS = ("week", "month", "year")


def _start(period: str, now: datetime) -> datetime:
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "week":
        return day - timedelta(days=day.weekday())
    if period == "month":
        return day.replace(day=1)
    return day.replace(month=1, day=1)


def _previous(period: str, start: datetime) -> datetime:
    if period == "week":
        return start - timedelta(days=7)
    if period == "month":
        return (start - timedelta(days=1)).replace(day=1)
    return start.replace(year=start.year - 1)


def local(iso) -> datetime | None:
    """An ISO instant as an aware datetime in the engine's zone (the known limit in notes.md), or None."""
    ms = E.ts_ms(iso) if iso else None
    return datetime.fromtimestamp(ms / 1000).astimezone() if ms else None


def _sum(rides: list[dict]) -> dict:
    return {"km": E.jround(sum(r.get("distance_km") or 0 for r in rides), 2),
            "time_sec": int(sum(r.get("duration_sec") or 0 for r in rides)),
            "climb_m": int(round(sum(r.get("elevation_gain_m") or 0 for r in rides))),
            "rides": len(rides)}


def totals(db: dict, period: str = "week", now: datetime | None = None) -> dict:
    """The figures of the `period` that holds `now` (default: this one), with the span before it."""
    period = period if period in PERIODS else "week"
    now = (now or datetime.now()).astimezone()
    start = _start(period, now)
    before = _previous(period, start)
    done = [(s, local(s.get("started_at"))) for s in db.get("sessions") or [] if s.get("status") == "done"]
    cur = [s for s, t in done if t and start <= t <= now]
    prev = [s for s, t in done if t and before <= t < start]
    out = {"period": period, "start": start.date().isoformat(), **_sum(cur), "previous": _sum(prev)}
    if period == "week":
        days = [0.0] * 7
        for s, t in done:
            if t and start <= t <= now:
                days[t.weekday()] += s.get("distance_km") or 0
        out["days"] = [E.jround(k, 2) for k in days]
    return out
