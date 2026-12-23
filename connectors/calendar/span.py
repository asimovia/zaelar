"""connectors/calendar/span.py — where an appointment over several days ends: ONE reader for every writer and drawer.

`endDate` (YYYY-MM-DD, INCLUSIVE) is the last day of a stretch, all-day («away from the 20th to the 4th») or timed
(«Friday 18:00 to Sunday 20:00», with `endTime` the hour on that last day). Rows stored before it was the one key
carry `lastDay` (imported all-day events): it is read here and written nowhere. Nothing else decides a stretch's
end — the Google body, the ics file, the agenda's readers and the card all ask this function.

Not to be confused with `endDate` as a WRITE key beside a rule (`widgets/agenda/recur.UNTIL_KEYS`): there, with a
`repeat`/`days` in the same call, it is the series' `until`; on a stored row with no rule it is this.

Stdlib only, pure."""
from __future__ import annotations


def last_day(m: dict) -> str:
    """The stretch's last day, or "" when the row is on one day only."""
    first = str((m or {}).get("date") or "")
    end = str((m or {}).get("endDate") or (m or {}).get("lastDay") or "")[:10]
    return end if first and end > first else ""
