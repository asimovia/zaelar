"""query.py — the agenda ANSWERING A QUESTION, instead of handing over its first page (V2-704).

`data.prompt_digest()` is the always-on summary: it rides every turn's prompt while the card is open, so it is bounded
to the next twelve appointments and ends in «… y N citas más». Right for what it is, wrong for a question — «¿a qué hora
es lo del dentista?» about the fifty-fifth appointment gets a block that does not contain it, and a model reading a block
whose first lines claim to be the agenda says there is no such appointment: a summary answering as if it were the record.

So a QUESTION gets its own door: the rows that MATCH it, wherever they are in the calendar, with the fields the digest
trims. The seam is `data.read_query(question)`, declared in `widgets/read.py` and generic — nothing there
knows this module exists. Its own file because `data.py` is over the architecture ratchet's ceiling (extract, never grow).
"""
from __future__ import annotations

from .details import stated

import re
import unicodedata as _ud

#: How many matches an answer may carry. Past this the honest reply is a count plus the nearest few — reading
#: forty appointments out loud answers nothing.
_MAX_ROWS = 8

#: Words that are scaffolding, not subject. A question is mostly these, and matching on them would return the
#: whole calendar — which is what the summary already does, and the reason this door exists.
_STOP = {
    "que", "qué", "cual", "cuál", "cuando", "cuándo", "donde", "dónde", "como", "cómo", "quien", "quién",
    "hora", "horas", "dia", "día", "dias", "días", "fecha", "cita", "citas", "reunion", "reunión", "reuniones",
    "tengo", "tienes", "tiene", "hay", "es", "son", "esta", "está", "este", "esta", "ese", "esa", "eso",
    "del", "de", "la", "el", "los", "las", "un", "una", "y", "o", "con", "para", "por", "en", "a", "al",
    "mi", "me", "se", "lo", "su", "sobre", "acerca", "dime", "dame",
    "what", "when", "where", "which", "who", "time", "date", "day", "days", "meeting", "meetings",
    "appointment", "appointments", "event", "events", "calendar", "agenda", "the", "a", "an", "is", "are",
    "was", "were", "do", "does", "did", "have", "has", "i", "my", "of", "on", "at", "in", "for", "with",
    "and", "or", "about", "tell", "show", "give", "next", "any", "there",
}


def _norm(s) -> str:
    s = _ud.normalize("NFKD", str(s or "").lower())
    return "".join(c for c in s if not _ud.combining(c))


def _terms(question: str) -> list[str]:
    """The words a question is actually ASKING ABOUT. A bare number is never one: «2026» sat in the haystack of
    EVERY row (its date), so a question about one afternoon came back «7 appointments match» (V2-773 audit).
    Dates are read by `_dates_in` and scope the answer instead."""
    words = [w for w in re.split(r"[^\wÁÉÍÓÚÜÑáéíóúüñ]+", _norm(question)) if len(w) > 2 and not w.isdigit()]
    return [w for w in dict.fromkeys(words) if w not in _STOP][:8]


_ISO_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_RELATIVE = (
    (re.compile(r"\bpasado ma[nñ]ana\b|\bday after tomorrow\b"), 2),
    (re.compile(r"\btomorrow\b|(?<!por la )(?<!de la )(?<!esta )(?<!por )(?<!pasado )\bma[nñ]ana\b"), 1),
    (re.compile(r"\btoday\b|\bhoy\b"), 0),
    (re.compile(r"\byesterday\b|\bayer\b"), -1),
)


def _dates_in(question: str) -> list[str]:
    """The DAYS a question is about: ISO dates written in it, and today/tomorrow/yesterday resolved against
    the clock. A question that names a day is answered with that day's record — all of it, or its emptiness —
    never with whatever rows happen to share a word with it."""
    q = _norm(question)
    found = list(dict.fromkeys(_ISO_DATE.findall(q)))
    import datetime as _dt
    try:
        base = _dt.date.fromisoformat(_today())
    except ValueError:
        return found
    for pat, delta in _RELATIVE:
        if pat.search(q):
            d = (base + _dt.timedelta(days=delta)).isoformat()
            if d not in found:
                found.append(d)
    for d in _named_dates(q):
        if d not in found:
            found.append(d)
    return found


def _named_dates(q: str) -> list[str]:
    """Dates written by their month's NAME («December 20, 2026», «el 4 de enero»), through the calendar's own
    resolver (`when._calendar_date`, the table the calendar already writes with) — one per month named."""
    from . import when as _when
    out = []
    months = "|".join(sorted(_when._MONTHS, key=len, reverse=True))
    day = r"\d{1,2}(?:st|nd|rd|th|º)?"
    year = r"(?:,?\s*(?:de\s+|del\s+)?20\d{2})?"
    for m in re.finditer(rf"\b(?:{day}\s+(?:de\s+)?(?:{months})|(?:{months})\s+{day}\b){year}", q):
        d = _when._calendar_date(m.group(0))
        if d and d not in out:
            out.append(d)
    return sorted(out)


_MAX_SPAN_DAYS = 62


def _span(days: list[str]) -> list[str]:
    """Two dates or more are a PERIOD: every day from the first to the last. Demo pass 34 (R3): «find me five
    days in her vacation where i'm free» read the agenda for «December 20, 2026 and January 4, 2027», got the
    next eight appointments instead (the dates were not understood) and answered it could not tell. A day
    between the two ends is exactly as much the question as the ends are."""
    import datetime as _dt
    try:
        ds = sorted(_dt.date.fromisoformat(d) for d in days)
    except ValueError:
        return []
    if len(ds) < 2 or (ds[-1] - ds[0]).days > _MAX_SPAN_DAYS:
        return []
    return [(ds[0] + _dt.timedelta(days=i)).isoformat() for i in range((ds[-1] - ds[0]).days + 1)]


def _period_record(db: dict, days: list[str]) -> str:
    """The whole period, day by day, from each day's record (`day.record`: appointments AND timed tasks): what has an
    hour on each day, which days have none, and the all-day rows (a trip, somebody's holiday) said once — they cover
    the days, the reader decides whether they block him."""
    from . import day as _day
    timed, whole, seen = {}, {}, {}
    for d in days:
        for r in _day.record(db, d, _today()):
            if r.get("allDay"):
                whole.setdefault((r["id"], r["title"]), r)
            else:
                timed.setdefault(d, []).append(r)
    free = [d for d in days if d not in timed]
    lines = [f"Periodo {days[0]} → {days[-1]} ({len(days)} días) — el registro COMPLETO de esos días "
             "(citas del calendario y tareas con hora):"]
    for d in days:
        lines += [_line(r, seen) for r in timed.get(d, [])]
    lines.append(f"Días SIN ninguna cita ni tarea con hora ({len(free)}): " + (", ".join(free) if free else "ninguno"))
    if whole:
        lines.append("De todo el día en ese periodo (no tienen hora; cubren esos días):")
        lines += [_line(r, seen) for r in whole.values()]
    return "\n".join(lines)


def _line(r: dict, seen: dict) -> str:
    """One row of a day's record as the read says it: an appointment as `_row` does, a timed task as what it is — both
    with their kind and their own id (identity §18), so «the 10:00» is never a fact without its row."""
    if r.get("meeting") is not None:
        m = r["meeting"]
        return _row(m, seen).replace(f"· {m.get('date', '?')}", f"· {r['date']}", 1) .replace(f" · id={r['id']}", f" · cita id={r['id']}")
    row = f"· {r['date']} {r['startTime']} «{r['title']}» · TAREA"
    if r.get("list"):
        row += f" de la lista «{r['list']}»"
    if r.get("minutes"):
        row += f" · {r['minutes']} min"
    return row + f" · id={r['id']}"


def _coming(db: dict, terms: list[str]) -> str:
    """No day placed and no row named: TIME this door cannot place («la semana que viene», «this weekend»). The coming
    days to the end of next month, dated; the turn places the period on them as on its day list (CRIT-C4e), no word
    read here. Desktop, 2026-11-14: «semana que viene, ¿qué tengo que hacer?» was answered from today's summary."""
    import datetime as _dt
    today = _dt.date.fromisoformat(_today())
    last = ((today.replace(day=1) + _dt.timedelta(days=62)).replace(day=1) - _dt.timedelta(days=1)).isoformat()
    said = ", ".join(f"«{t}»" for t in terms)
    return (f"Ninguna cita del calendario entero lleva {said}; si pregunta por un periodo, sitúalo en estas fechas:\n"
            if said else "") + _period_record(db, _span([today.isoformat(), last]))


def _on_day(m: dict, day: str) -> bool:
    if isinstance(m.get("repeat"), dict):
        from . import recur
        return recur.next_occurrence(m, day) == day
    return str(m.get("date") or "") == day


def _hits(terms: list[str], hay: str) -> int:
    """How many of the question's words this appointment carries. Not plain containment: his calendar holds «Dentist»
    (Google, in English) and he asks «¿a qué hora es lo del dentista?» — a substring test said «no tienes nada del
    dentista», false and certain. A shared five-letter prefix covers that family (dentist/dentista, meeting/meetings,
    reunion/reuniones) without a stemmer per language, and five is long enough not to match unrelated words."""
    n = 0
    words = hay.split()
    for t in terms:
        if t in hay:
            n += 1
            continue
        if len(t) >= 5 and any(w.startswith(t[:5]) or t.startswith(w[:5]) for w in words if len(w) >= 5):
            n += 1
    return n


def _people(m: dict, seen: dict | None) -> list[str]:
    """Who is coming, as the directory names each one: a calendar gives an attendee as it likes (an address, an
    account nobody would read as her), and the read says the person the same verdict ties in memory, or the value
    itself when no one row carries it. `seen` keeps the verdicts across one read's rows."""
    from widgets import rows
    from nucleo.memory_agent import record_relations
    rec = rows.spec("agenda", "meetings").get("record") or {}
    return record_relations.named(m, rec, seen) if rec.get("people") else [str(w) for w in m.get("attendees") or []]


def _haystack(m: dict, seen: dict) -> str:
    """Everything about one appointment a question could name — including WHO is coming, because «¿cuándo
    quedé con Marta?» names a person, not a title."""
    parts = [m.get("title"), m.get("location"), m.get("notes"), m.get("date"), " ".join(_people(m, seen))]
    return _norm(" ".join(str(p or "") for p in parts))


def _row(m: dict, seen: dict | None = None) -> str:
    hour = "todo el día" if m.get("allDay") else str(m.get("startTime") or "")
    row = f"· {m.get('date', '?')} {hour} «{m.get('title', 'Cita')}»"
    if m.get("endTime") and not m.get("allDay"):
        row += f"–{m['endTime']}"
    if m.get("location"):
        row += f" en {str(m['location'])[:80]}"
    who = [w for w in _people(m, seen) if w.strip()]
    if who:
        row += f" · con {', '.join(who[:8])}"
    if stated(m) == "pending":
        row += " · SIN confirmar por la otra parte"
    elif stated(m) == "confirmed" and who:
        row += " · confirmada"
    for label, key in (("aviso", "remindAt"), ("enlace", "meetUrl"), ("enlace", "hangoutLink")):
        if m.get(key):
            row += f" · {label} {m[key]}"
            break
    from . import recur
    if recur.stretch(m):                                     # V2-980-T1 — one appointment over several days
        row += f" · {recur.said(m)}"
    elif recur.is_series(m):                                 # V2-769 — one row, many days: say which
        row += f" · SE REPITE {recur.said(m)}"
        nxt = recur.next_occurrence(m, _today())
        row += f" · próxima {nxt}" if nxt else " · ya no quedan días"
    if m.get("notes"):
        row += f" — {str(m['notes'])[:200]}"
    return row + (f" · id={m['meetingId']}" if m.get("meetingId") else "")    # the id an edit names it by (V2-965)


def _today() -> str:
    import time
    return time.strftime("%Y-%m-%d")


def read_query(question: str) -> str:
    """The appointments this question is about, wherever they sit in the calendar. "" when it names none. The WHOLE
    calendar, past included: «¿cuándo fue lo del notario?» is about the agenda whether or not the date has gone by,
    and the summary — which only ever looks forward — is precisely what cannot answer it."""
    terms = _terms(question)
    days = _dates_in(question)
    seen: dict = {}
    if not terms and not days:
        return ""
    try:
        from . import data as _data
        db = _data.load_db() or {}
        meets = list(db.get("meetings") or [])
    except Exception:                                    # noqa: BLE001 — a broken read answers nothing
        return ""
    period = _span(days)
    if period:
        return _period_record(db, period)
    if days:
        # A DAY is asked about: its whole record (`day.record`: appointments AND timed tasks), in time order — «What do
        # I have tomorrow afternoon?» over an empty Sunday used to return every row of the calendar (the year matched
        # them all). An empty day is an answer, not an absence — and only a record that read both collections says it.
        from . import day as _day
        rows = [r for d in days for r in _day.record(db, d, _today())]
        if terms:
            named = [r for r in rows if _hits(terms, _haystack(r["meeting"], seen) if r.get("meeting") is not None
                                              else _norm(r["title"]))]
            rows = named or rows
        when = ", ".join(days)
        if not rows:
            return (f"Ningún compromiso el {when}: ni citas ni tareas con hora — ese día está LIBRE (esto SÍ es el "
                    "registro completo del día: calendario y tareas).")
        return "\n".join([f"El {when} — el registro COMPLETO de ese día, citas y tareas con hora ({len(rows)}):"]
                         + [_line(r, seen) for r in rows[:_MAX_ROWS * 2]])
    if not meets:
        return ""
    scored = []
    for m in meets:
        hay = _haystack(m, seen)
        hits = _hits(terms, hay)
        if hits:
            scored.append((hits, str(m.get("date") or ""), str(m.get("startTime") or ""), m))
    if not scored:
        return _coming(db, terms)
    scored.sort(key=lambda t: (-t[0], t[1], t[2]))
    # THE SAME APPOINTMENT TWICE IS ONE APPOINTMENT, and saying how many copies there are beats repeating it.
    # The operator's calendar holds seven identical «renovar el seguro del coche» and five «Dentist» at the same
    # hour (a duplication whose cause is still open); without this, every one of the eight rows an answer may
    # carry went to one meeting and there was no room left for the others — and read out loud it would be the
    # same sentence seven times. Collapsing also makes the duplication AUDIBLE instead of hiding it.
    copies: dict = {}
    for hits, date, start, m in scored:
        key = (_norm(m.get("title")), date, start, bool(m.get("allDay")))
        if key in copies:
            copies[key][1] += 1
        else:
            copies[key] = [m, 1]
    rows = []
    for m, n in list(copies.values())[:_MAX_ROWS]:
        rows.append(_row(m, seen) + (f"   ⚠️ el calendario guarda {n} copias IDÉNTICAS de esta cita" if n > 1 else ""))
    total = len(copies)
    head = ("La cita por la que se pregunta, del calendario ENTERO (esto SÍ es el registro):"
            if total == 1 else
            f"{total} citas del calendario encajan con lo que se pregunta"
            + (f" — las {len(rows)} más cercanas:" if total > len(rows) else ":"))
    return "\n".join([head] + rows)
