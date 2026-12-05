"""widgets/days.py — the day a person's words name, read ONCE for every widget that stores a day.

Moved out of `widgets/agenda/when.py` (H7): a day said in words is not agenda knowledge. Any manifest that declares
a field `"types": {"<field>": "day"}` has it resolved here by the one door (`field_types.coerce`), so «jueves» means
the same day in the calendar, a list or a widget the user made. Pure functions over strings; no state, no IO.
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



def _read_date(raw: str, at: str = "") -> str:
    """The day `raw` names as 'YYYY-MM-DD', or "" when it names none this reader knows — for a caller that must not
    take today for an answer (a notice: `notice.in_the_cards_shape`)."""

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


