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
import unicodedata


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))


def _today() -> str:
    return _t.strftime("%Y-%m-%d")


# Relative spoken date/time normalization (V2-026). English joined in V2-639: the engine is multilingual
# (V2-613) and an EN operator says «tomorrow»/«monday» — a resolver that only hears Spanish silently files
# their appointment TODAY, which is the same class of lie as the defaulted write.
_WEEKDAYS = {"lunes": 0, "martes": 1, "miercoles": 2, "miércoles": 2, "jueves": 3, "viernes": 4,
             "sabado": 5, "sábado": 5, "domingo": 6,
             "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4,
             "saturday": 5, "sunday": 6}


def _m2(hhmm) -> int:
    """'HH:MM' -> minutes; tolerant of junk (0)."""
    try:
        h, m = str(hhmm or "0:0").split(":")[:2]
        return int(h) * 60 + int(m)
    except Exception:  # noqa: BLE001
        return 0


#: A time-of-day phrase, in either language, read OUT of the text before the day is looked for: the «mañana»
#: inside «por la mañana» is the morning, not tomorrow. Accent-free, like the text it is applied to.
_TIME_OF_DAY = re.compile(r"\b(?:(?:por|de|a|en)\s+la\s+manana|esta\s+manana|(?:in\s+the\s+)?morning|"
                          r"por\s+la\s+(?:tarde|noche)|esta\s+(?:tarde|noche)|(?:in\s+the\s+)?(?:afternoon|evening)|"
                          r"at\s+night|tonight)\b", re.I)


def coming_offset(weekday: int, today_weekday: int, at: str = "", now_hm: str = "") -> int:
    """ONE rule for a named weekday (V2-886 0c, measured 2026-11-11: «football game wednesday 12:00» said at 11:58 on a
    Wednesday was written for the NEXT Wednesday): the day it names is TODAY when today is that weekday and the hour
    said (`at`, HH:MM) is still ahead or none was said; otherwise the next one. Days from today, 0-7."""
    delta = (int(weekday) - int(today_weekday)) % 7
    if delta == 0 and at and now_hm and str(at).strip()[:5].zfill(5) <= str(now_hm)[:5]:
        return 7
    return delta


def _resolve_date(raw: str, at: str = "") -> str:
    """Convert a spoken relative date (tomorrow, today, the day after tomorrow, a weekday, or already 'YYYY-MM-DD') into
    'YYYY-MM-DD'. Sensible default: today. This keeps a relative-date appointment correctly placed even when the
    model does not calculate the date itself."""
    return _read_date(raw, at) or _today()


def _read_date(raw: str, at: str = "") -> str:
    """The day `raw` names as 'YYYY-MM-DD', or "" when it names none this reader knows — for a caller that must not
    take today for an answer (a notice: `notice.in_the_cards_shape`)."""
    import time as _t
    s = (raw or "").strip().lower()
    if not s:
        return ""
    if len(s) >= 8 and s[:4].isdigit() and "-" in s:      # already comes as YYYY-MM-DD
        return s[:10]
    n = _TIME_OF_DAY.sub(" ", _strip_accents(s))
    if (_named := _calendar_date(n)):
        return _named
    today = _t.localtime()
    base = _t.mktime(today)
    day = 86400
    # «hoy» is read before «mañana» and before a weekday: «hoy jueves» is today, and the morning of a day is an
    # hour of that day — «hoy por la mañana» and «el jueves por la mañana» resolved to TOMORROW until 2026-10-16
    # (audit V2-783 P1-1), in Spanish only, since «morning» is not «tomorrow».
    if "hoy" in n or "today" in n:
        return _today()
    if "pasado manana" in n or "day after tomorrow" in n:
        return _t.strftime("%Y-%m-%d", _t.localtime(base + 2 * day))
    if "manana" in n or "tomorrow" in n:
        return _t.strftime("%Y-%m-%d", _t.localtime(base + day))
    for name, wd in _WEEKDAYS.items():
        nn = _strip_accents(name)
        if nn in n:
            delta = coming_offset(wd, today.tm_wday, at, _t.strftime("%H:%M", today))   # today is today (0c)
            return _t.strftime("%Y-%m-%d", _t.localtime(base + delta * day))
    return ""


_MONTHS = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
           "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
           "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
           "september": 9, "october": 10, "november": 11, "december": 12}


def _calendar_date(n: str) -> str:
    """«el 14 de octubre», «October 14th», «14/10» → the next such day (V2-770). Before this, any date said by
    its NAME fell through to TODAY: «pásame el dentista al 14 de octubre» moved it to the day it was said."""
    import datetime as _dt
    m = re.search(r"\b(\d{1,2})\s*/\s*(\d{1,2})(?:\s*/\s*(\d{2,4}))?\b", n)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
    else:
        mo = next((v for k, v in _MONTHS.items() if re.search(rf"\b{k}\b", n)), 0)
        m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th|º)?\b(?!\s*[:h.]\d)", n) if mo else None
        if not m:
            return ""
        d = int(m.group(1))
        y = (re.search(r"\b(20\d{2})\b", n) or [None, None])[1]
    t = _dt.date.today()
    year = (int(y) + (2000 if int(y) < 100 else 0)) if y else t.year
    try:
        day = _dt.date(year, mo, d)
    except ValueError:
        return ""
    if not y and day < t:
        day = day.replace(year=t.year + 1)
    return day.isoformat()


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


#: Where the card's writers read WHAT a row is: the card's own `title`, then the names its other writes give it (a
#: task's `task`/`item`, a notice's `commitment`) and the plain ones a model reaches for (`text`, `what`).
WHAT_KEYS = ("title", "task", "item", "text", "what", "commitment")
#: …and WHEN: the day, the hour, or `when` — the whole instant in one value (`YYYY-MM-DD HH:MM`, ISO 8601).
DAY_KEYS = ("date", "day")
HOUR_KEYS = ("time", "startTime", "at")


def common_shape(payload: dict | None) -> dict:
    """ONE shape for «what» and «when» across the card's writers (`add_task`, `add_meeting`, `add_reminder`): the call
    with `title`, `date`, `time` and `startTime` filled from whichever of the card's names for them it carries. A
    whole instant in `when` is its day and its hour; any other `when` is a day for the resolvers to read. A key that
    arrived filled is never overwritten. Measured: «what» and «when» had a different name in each writer, and the
    model, generalising from the one it knew, was refused by the next."""
    p = dict(payload) if isinstance(payload, dict) else {}

    def first(keys):
        return next((str(p[k]).strip() for k in keys if isinstance(p.get(k), (str, int, float)) and str(p[k]).strip()), "")
    if (what := first(WHAT_KEYS)) and not first(("title",)):
        p["title"] = what
    w = first(("when",))
    if w and not first(DAY_KEYS + HOUR_KEYS):
        m = re.match(r"^\s*(\d{4}-\d{2}-\d{2})(?:[T ](\d{1,2}:\d{2}))?", w)
        p["date"], hour = (m.group(1), m.group(2) or "") if m else (w, "")
        if hour:
            p["time"] = hour
    day, hour = first(DAY_KEYS), first(HOUR_KEYS)
    if day and not first(("date",)):
        p["date"] = day
    for k in ("time", "startTime"):
        if hour and not first((k,)):
            p[k] = hour
    return p
