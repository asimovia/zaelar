"""widgets/agenda/when.py — a spoken date or hour, turned into one the calendar can store.

Extracted from `data.py` under the architecture ratchet (V2-744): that file sat at 899 of its 900-line
ceiling and the tasks section needed room in `apply_action`. The ratchet's answer to a file at its ceiling
is «extract a module, never raise the number», and this is the cohesive thing to cut — four pure functions
over strings with no state, no IO and no knowledge of what a meeting is.

It is also the half the TASKS section needs (V2-744): «apúntame comprar pan mañana» resolves its day the
same way an appointment does, and a second copy of this table is how «jueves» ends up meaning one thing in
the calendar and another in a list. Moved byte for byte; `data.py` re-exports every name, so
`invite.py`, `sweep.py` and every test that reaches `data._resolve_date` keep working unchanged.
"""
from __future__ import annotations

import re
import time as _t

from widgets.days import (_MONTHS, _TIME_OF_DAY, _WEEKDAYS, _calendar_date, _read_date,  # noqa: F401
                          _strip_accents, _today, coming_offset)


def _m2(hhmm) -> int:
    """'HH:MM' -> minutes; tolerant of junk (0)."""
    try:
        h, m = str(hhmm or "0:0").split(":")[:2]
        return int(h) * 60 + int(m)
    except Exception:  # noqa: BLE001
        return 0


def _resolve_date(raw: str, at: str = "") -> str:
    """Convert a spoken relative date (tomorrow, today, the day after tomorrow, a weekday, or already 'YYYY-MM-DD') into
    'YYYY-MM-DD'. Sensible default: today. This keeps a relative-date appointment correctly placed even when the
    model does not calculate the date itself."""
    return _read_date(raw, at) or _today()


def _resolve_time(raw: str, default: str = "17:00") -> str:
    """Normalize a spoken time (natural language hour, meridiem, '17h', or '17:00') into 'HH:MM'. Defaults 1-7 without an
    explicit meridiem to afternoon, because appointments are more often requested for evening than early morning."""
    s = (raw or "").strip().lower()
    if not s:
        return default
    m = re.search(r"(\d{1,2})[:h\.](\d{2})", s)
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    if re.search(r"\b(?:mediodia|mediodía|noon|midday)\b", s):
        return "12:00"                                     # noon is twelve, never the afternoon default
    m = re.search(r"\b(\d{1,2})\b", s)
    if m:
        h = int(m.group(1))
        pm = any(w in s for w in ("tarde", "noche", "pm", "afternoon", "evening", "night"))
        am = any(w in s for w in ("manana", "mañana", "madrugada", "am", "morning"))
        if pm and h < 12:
            h += 12
        elif not am and 1 <= h <= 7:                       # bare 1-7 without am/pm -> afternoon
            h += 12
        return f"{h % 24:02d}:00"
    return default


# Public names for readers outside the widget.
WEEKDAYS = _WEEKDAYS
calendar_date = _calendar_date
strip_accents = _strip_accents


#: The payload key that names a row by the hour it is AT NOW — two «Reunión con Marta» on one day are two rows, and
#: title + date cannot tell them apart (multi-turn bench 2026-11-12: «no, la otra» moved the row it had just moved).
CURRENT_TIME = "currentTime"


def by_current_time(rows: list[dict], payload: dict) -> list[dict]:
    """`rows` narrowed to the one(s) starting at `payload[CURRENT_TIME]`; untouched when the key is absent. It only
    ever NARROWS: an hour no row starts at is a reference that names nothing (the caller says what does)."""
    raw = str((payload or {}).get(CURRENT_TIME) or "").strip()
    if not raw:
        return rows
    try:
        want = _resolve_time(raw)
    except Exception:  # noqa: BLE001 — an unreadable hour narrows nothing
        return rows
    return [m for m in rows if str(m.get("startTime") or "")[:5] == str(want or "")[:5]]
