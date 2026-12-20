"""A moved day has its own meetingId and keeps its parent's ID across edits and renames.
Older rows have only a date. A possible match can prompt clarification but cannot authorize deletion.
"""
from __future__ import annotations


def series_of(row: dict, series: list[dict]) -> dict | None:
    parent = None if row.get("repeat") else row.get("fromSeriesId")
    return next((s for s in series if parent and s.get("meetingId") == parent), None)


def uncertain(rows: list[dict], series: list[dict]) -> list[dict]:
    from .. import textmatch
    titles = {textmatch.fold(s.get("title")) for s in series}
    starts = {s.get("date") for s in series}
    return [m for m in rows if m.get("fromSeries") and not m.get("fromSeriesId") and not m.get("repeat")
            and (m["fromSeries"] in starts or textmatch.fold(m.get("title")) in titles)]


def left_behind(db: dict, series: list[dict]) -> list[dict]:
    """Verify the actual remaining IDs independently of the selection that preceded deletion."""
    ids = {s["meetingId"] for s in series if s.get("meetingId")}
    return [m for m in db.get("meetings", []) if m.get("meetingId") in ids or
            (not m.get("repeat") and m.get("fromSeriesId") in ids)]
