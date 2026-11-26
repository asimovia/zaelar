"""widgets/agenda/edit.py — the everyday edits an appointment gets after it is written (V2-770).

Four ordinary edits had no door, and a missing door is a promise the model narrates (the V2-540 rule):
  · open / close the DETAIL card by voice (`open_meeting` / `close_meeting`, a counter in `view`, honoured once);
  · an END time («que dure hasta las cinco»), which `update_meeting` silently dropped;
  · moving ONE day of a series: the series skips it and a single appointment holds the new day and hour;
  · cutting a series from a date on («a partir de enero ya no hay piano»).

And one inconsistency: the same reference now finds the same row whatever the verb (`find`), tolerantly.
`data.py` sits at its line ceiling; every piece lives here and it calls in.
"""
from __future__ import annotations

import re
import time as _t
from datetime import date as _date

from . import details as _details, recur
from widgets.agenda import series as _series_m
from .when import _m2, _resolve_date, _resolve_time, _today

#: The keys that say WHEN — present in an `update_meeting`, they are a reschedule and go through the one
#: door that owns the notice (`move_meeting`), instead of being dropped.
TIME_KEYS = ("newDate", "new_date", "newTime", "new_time", "startTime", "time", "endTime", "newEndTime",
             "new_end_time", "duration", "durationMinutes")
_END_KEYS = ("newEndTime", "new_end_time", "endTime", "end")
_DUR_KEYS = ("duration", "durationMinutes", "duration_minutes", "minutes", "length")
_FROM_KEYS = ("from", "fromDate", "from_date", "since", "desde", "startingFrom", "a_partir_de")


#: How long «the one we are talking about» stays the one. A conversation about one appointment runs over a few
#: turns; after that a bare «ponle una nota» is about nothing in particular and asks.
FOCUS_TTL_S = 600


def find(db: dict, payload: dict) -> list[dict]:
    """The rows a spoken reference names — the SAME tolerant matcher `cancel_meeting` uses.

    With NO title at all, the appointment this conversation is on: the one last written, opened, moved or
    edited, for `FOCUS_TTL_S`. Measured live (V2-770): «y apúntale en la descripción que lleve las
    radiografías», «y que dure hasta la una» — a person says «it» about the appointment he just touched, and
    the model sent exactly that: an edit with no title. Only the NON-destructive edits call this; a deletion
    still needs a named selector (`widgets/contract.py`)."""
    from .sweep import _matches
    if str(payload.get("title") or "").strip():
        return _likeliest_first(db, _matches(db, payload))
    f = db.get("focus") or {}
    if not f.get("title") or _t.time() - float(f.get("at") or 0) > FOCUS_TTL_S:
        return []
    return _matches(db, {"title": f["title"], **({"date": payload["date"]} if payload.get("date") else {}),
                         **({"currentTime": f["startTime"]} if f.get("startTime") else {})})


def _likeliest_first(db: dict, hits: list[dict]) -> list[dict]:
    """Several rows under one title, the one he means first: the appointment this conversation is on, then the
    upcoming ones by nearness, then the past ones. Demo pass 124 (2026-10-14), C4: «move it half an hour later»
    sent `{title: Catch up with Rowan}` right after booking it for tomorrow, and the move took a week-old row of
    the same name — the order of the calendar's list, not of the conversation."""
    if len(hits) < 2:
        return hits
    f = db.get("focus") or {}
    fresh = bool(f.get("title")) and _t.time() - float(f.get("at") or 0) <= FOCUS_TTL_S
    today = _today()

    def _key(m: dict):
        day = (recur.next_occurrence(m, today) if isinstance(m.get("repeat"), dict) else "") or str(m.get("date") or "")
        on_focus = (fresh and str(m.get("title") or "") == f["title"] and (not f.get("date") or f["date"] == m.get("date"))
                    and (not f.get("startTime") or f["startTime"] == str(m.get("startTime") or "")))
        try:
            gap = (_date.fromisoformat(day) - _date.fromisoformat(today)).days
        except ValueError:
            gap = 10 ** 6                                # an unreadable day goes last
        return (0 if on_focus else 1, 0 if gap >= 0 else 1, abs(gap))   # past ones: the most recent first
    return sorted(hits, key=_key)


def touch(db: dict, m: dict | None) -> None:
    """Remember which appointment the conversation is on (see `find`) — its day too, so two rows of one title are
    told apart."""
    if isinstance(m, dict) and m.get("title"):
        db["focus"] = {"title": str(m["title"]), "date": str(m.get("date") or ""),
                       "startTime": str(m.get("startTime") or ""), "at": _t.time()}


def which(db: dict, hits: list[dict], payload: dict) -> dict | None:
    """The refusal that ASKS, when the rows a reference finds are two appointments of one title on the SAME day at
    different hours and nothing tells them apart: no `currentTime`, and the appointment this conversation is on is
    not one of them. None when the first row is the one meant. Multi-turn bench 2026-11-12: «mueve la reunión con
    Marta de mañana a las diez» over a 10:00 and a 17:00 took whichever the list held first, and «no, la otra» moved
    the row it had just moved."""
    if len(hits) < 2 or str(payload.get("currentTime") or "").strip():
        return None
    day = str(hits[0].get("date") or "")
    same = [m for m in hits if str(m.get("date") or "") == day and not isinstance(m.get("repeat"), dict)]
    if len({str(m.get("startTime") or "") for m in same}) < 2:
        return None
    f = db.get("focus") or {}
    if (f.get("startTime") and _t.time() - float(f.get("at") or 0) <= FOCUS_TTL_S
            and str(hits[0].get("startTime") or "") == f["startTime"] and str(hits[0].get("title") or "") == f.get("title")):
        return None
    opts = sorted(f"«{m.get('title')}» {day} {m.get('startTime') or ''}".strip() for m in same)
    return {"ok": False, "error": "ambiguous", "options": opts[:8],
            "detail": "several appointments with that title on that day — call again with `currentTime` (the hour "
                      "the one he means starts at now)"}


#: How long «where it was before the move» stays on the row's line in the digest: the conversation about it.
MOVED_FROM = "movedFrom"


def remember_where(m: dict) -> None:
    """Keep where the row was BEFORE this move on the row itself, so «leave the other one as it was» has the old hour in
    front of the model (the digest says it while `FOCUS_TTL_S` lasts) and a move back is one ordinary move."""
    m[MOVED_FROM] = {"date": str(m.get("date") or ""), "startTime": str(m.get("startTime") or ""),
                     "endTime": str(m.get("endTime") or ""), "at": _t.time()}


def where_it_was(m: dict) -> dict:
    """The row's place before its last move, while the conversation about it lasts; {} otherwise."""
    w = m.get(MOVED_FROM) if isinstance(m.get(MOVED_FROM), dict) else {}
    return w if w and _t.time() - float(w.get("at") or 0) <= FOCUS_TTL_S else {}


def undo_of(action: str, last: dict, nxt: dict) -> tuple[str, dict] | None:
    """The card's answer to «undo your last act, he is correcting it onto ANOTHER row» (`nucleo/acts/correction_undo`):
    for a move, the move back of the row that move wrote, to where it was (`where_it_was`). None when the act is not a
    move, nothing was moved in this conversation, or the correcting act is about that very row (he is moving it again,
    not another one)."""
    if action != "move_meeting":
        return None
    from .data import load_db
    rows = [m for m in load_db().get("meetings") or [] if where_it_was(m)]
    title = str((last or {}).get("title") or "").strip().lower()
    rows = [m for m in rows if not title or title in str(m.get("title") or "").lower()]
    if not rows or _put_back(last):
        return None                          # nothing moved, or that move's row is already back (the model's own undo)
    m = max(rows, key=lambda r: float(where_it_was(r).get("at") or 0))
    at = str((nxt or {}).get("currentTime") or "").strip()
    if not at:
        return None                          # nothing says the correcting act is about ANOTHER row
    if _resolve_time(at) == str(m.get("startTime") or ""):
        return None
    was = where_it_was(m)
    return "move_meeting", {"title": str(m.get("title") or ""), "date": str(m.get("date") or ""),
                            "currentTime": str(m.get("startTime") or ""), "newDate": was.get("date") or "",
                            "newTime": was.get("startTime") or "", "endTime": was.get("endTime") or ""}


def _put_back(last: dict) -> bool:
    """A row of the last move's title sits again where that move took it from: the move is already undone. A move
    back rewrites `movedFrom`, so the newest moved row is no longer «the row that move wrote» — the record is."""
    got = correction_owed("move_meeting", last)
    return bool(got) and not any(c[1].get("newTime") == _resolve_time(str((last or {}).get("currentTime") or ""))
                                 for c in got["calls"])


def correction_owed(action: str, last: dict) -> dict | None:
    """The card's END STATE read against «that move went to the wrong row» (`nucleo/acts/correction_undo.complete`):
    what is still owed for the correction to be whole — the row the last move wrote back where it was, and the OTHER
    row of that title, from that day, where the last move put its row (left where it was, or sent somewhere else by a
    wrong call: it is moved from where it sits now). `{"calls": [(action, payload), …], "open": [hours]}`: `open` lists
    the candidates when more than one row could be «the other» — nothing is guessed. None when the act is not a move or
    its record no longer reads against the calendar."""
    if action != "move_meeting":
        return None
    from .data import load_db
    last = dict(last or {})
    title = str(last.get("title") or "").strip().lower()
    day = _resolve_date(str(last["date"])) if str(last.get("date") or "").strip() else ""
    was = _resolve_time(str(last.get("currentTime") or "")) or ""
    to_day = _resolve_date(str(last["newDate"])) if str(last.get("newDate") or "").strip() else day   # "" is today
    to = _resolve_time(str(last.get("newTime") or "")) or ""
    if not (title and day and was and to) or (day, was) == (to_day, to):
        return None
    rows = [m for m in load_db().get("meetings") or [] if title in str(m.get("title") or "").lower()
            and not isinstance(m.get("repeat"), dict)]
    place = lambda m: (str(m.get("date") or ""), str(m.get("startTime") or ""))  # noqa: E731
    came = lambda m: ((w.get("date"), w.get("startTime")) if (w := where_it_was(m)) else place(m))  # noqa: E731
    back = [m for m in rows if place(m) == (day, was)]
    moved = [m for m in rows if place(m) == (to_day, to) and came(m) == (day, was)]
    mine = (back or moved or [None])[0]
    if mine is None:
        return None                            # nothing reads as that move's row any more
    calls: list = []
    if not back:
        w = where_it_was(mine)
        calls.append(("move_meeting", {"title": str(mine.get("title") or ""), "date": to_day, "currentTime": to,
                                       "newDate": day, "newTime": was, "endTime": w.get("endTime") or ""}))
    others = [m for m in rows if m is not mine and came(m)[0] == day and came(m)[1] not in (was, to)]
    if len(others) != 1:
        return {"calls": calls, "open": sorted(came(m)[1] for m in others)}
    o = others[0]
    if place(o) != (to_day, to):
        calls.append(("move_meeting", {"title": str(o.get("title") or ""), "date": place(o)[0],
                                       "currentTime": place(o)[1], "newDate": to_day, "newTime": to}))
    return {"calls": calls, "open": []}


def unchanged(m: dict, date: str, start: str, end: str) -> dict | None:
    """The refusal for a move that would leave the row where it already is: nothing changed, so nothing is «done»
    (the mouth never claims an act that changed nothing). None when the move changes the day, the start or the end."""
    if (str(m.get("date") or ""), str(m.get("startTime") or ""), str(m.get("endTime") or "")) != (date, start, end):
        return None
    return {"ok": False, "error": "no_change",
            "detail": f"«{m.get('title')}» is already on {date} at {start}-{end}: nothing moved — if he meant another "
                      "appointment, call again with its `currentTime`"}


def missing(db: dict, payload: dict) -> str:
    """Why nothing matched, said so the model can fix its next call: a right title on a wrong DAY names the
    days it does fall on, instead of «I can't find it» about an appointment he can see."""
    if str(payload.get("date") or "").strip():
        undated = find(db, {k: v for k, v in payload.items() if k != "date"})
        if undated:
            m = undated[0]
            when = (recur.describe(m["repeat"]) if isinstance(m.get("repeat"), dict) else str(m.get("date") or ""))
            return (f"«{m.get('title')}» no cae el {_resolve_date(str(payload['date']))} — es {when}. "
                    f"Dime qué día es, o sin `date` si es la cita entera.")
    return "no encuentro esa cita en la agenda — dime el título tal como está apuntada (y la fecha si hay varias)"


def not_found(db: dict, payload: dict) -> dict:
    """The refusal when no row matches an edit (move, update, cancel, remind): a QUESTION to him (`ASKS_WHICH`), so
    no other act of this answer runs until his next words, with that day's appointments to name one by — else the
    next ones. Without the mark the model retried with a looser selector until another row fit, and moved the
    dentist instead of Thursday's meeting (V2-950 T3)."""
    from widgets.contract import ASKS_WHICH
    raw = str(payload.get("date") or "").strip()
    day = _resolve_date(raw) if raw else ""
    rows = sorted(db.get("meetings", []), key=lambda m: (str(m.get("date") or ""), str(m.get("startTime") or "")))
    rows = [m for m in rows if (str(m.get("date") or "") == day if day else str(m.get("date") or "") >= _today())]
    return {"ok": False, "error": missing(db, payload), **ASKS_WHICH,
            "candidates": [f"«{m.get('title')}» {m.get('date', '')} {m.get('startTime', '')}".strip() for m in rows][:8]}


def _day_of(m: dict, payload: dict) -> str:
    """The day the operator means: the one he said, else the series' next day, else the row's own."""
    raw = str(payload.get("date") or "").strip()
    if raw:
        return _resolve_date(raw)
    if isinstance(m.get("repeat"), dict):
        return recur.next_occurrence(m, _today()) or str(m.get("date") or "")
    return str(m.get("date") or _today())


def _push(db: dict, **fields) -> None:
    db["view"] = {**fields, "n": int((db.get("view") or {}).get("n", 0)) + 1, "at": _t.time()}


def open_detail(db: dict, payload: dict) -> dict:
    """Show ONE appointment's card on screen, on its day. Writes nothing but the view."""
    hits = find(db, payload)
    if not hits:
        return {"ok": False, "error": missing(db, payload)}
    m = hits[0]
    day = _day_of(m, payload)
    if day and not _series_m.on(m, day):
        day = _day_of(m, {})
    _push(db, sel=day, open={"title": str(m.get("title") or ""), "date": day})
    touch(db, m)
    # …and it ANSWERS with that appointment (demo pass 46, R2: «when does anna's vacation start? show me in the
    # calendar» opened it and was answered «there's no entry for it» — with no `result`, the answer was composed
    # from the whole view, this week's meetings). The same shape `show_day` answers with.
    row = _details.as_seen(m)          # the row, not a hand-picked subset (V2-834 T27, S1 audit H7)
    row.pop("repeat", None)            # said as `repeats` below, in words
    if isinstance(m.get("repeat"), dict):
        row["repeats"] = recur.describe(m["repeat"])
    return {"ok": True, "opened": str(m.get("title") or ""), "date": day, "result": {"meeting": row}}


def close_detail(db: dict) -> dict:
    """Close the appointment card, leaving the calendar exactly where it was."""
    _push(db, close=True)
    return {"ok": True}


def end_of(m: dict, payload: dict, new_start: str) -> str:
    """The new END: said outright («hasta las cinco»), as a length («que dure hora y media»), or the old
    length kept. Always after the start."""
    raw_end = next((str(payload[k]) for k in _END_KEYS if str(payload.get(k) or "").strip()), "")
    if raw_end:
        end = _resolve_time(raw_end, "")
        if end and _m2(end) > _m2(new_start):
            return end
    raw_dur = next((payload[k] for k in _DUR_KEYS if str(payload.get(k) or "").strip()), None)
    try:
        dur = int(float(str(raw_dur).split()[0])) if raw_dur is not None else 0
    except (ValueError, IndexError):
        dur = 0
    if dur <= 0:
        try:
            dur = (_m2(m.get("endTime")) - _m2(m.get("startTime"))) or 60
        except Exception:  # noqa: BLE001
            dur = 60
    e = (_m2(new_start) + max(15, dur)) % (24 * 60)
    return f"{e // 60:02d}:{e % 60:02d}"


def detach(db: dict, series: dict, day: str) -> dict | None:
    """Take ONE day out of a series as an appointment of its own, and return it (None if that day is not one
    of the series'). The series skips the day; the copy keeps every detail and loses the rule and the
    Google ids that belong to the series — it is a new event there, if it goes anywhere."""
    if not recur.skip(series, day):
        return None
    one = {k: v for k, v in series.items()
           if k not in ("repeat", "googleSeriesId", "googleId", "reminder_id", "remindAt", "remindFor")}
    one["date"], one["fromSeries"] = day, str(series.get("date") or "")
    return one


def cut_from(m: dict, payload: dict) -> bool:
    """«A partir de enero ya no hay piano»: end the series the day BEFORE the one said. True when it did."""
    raw = next((str(payload[k]) for k in _FROM_KEYS if str(payload.get(k) or "").strip()), "")
    if not raw or not isinstance(m.get("repeat"), dict):
        return False
    import datetime as _dt
    day, ok = recur.parse_until(raw, _dt.date.fromisoformat(_today()))
    if ok and not re.search(r"\b\d{1,2}\b", raw):
        day = day[:8] + "01"                           # «a partir de enero» is its FIRST day, not its last
    elif not ok:
        day = _resolve_date(raw)
    try:
        prev = (_dt.date.fromisoformat(day) - _dt.timedelta(days=1)).isoformat()
    except ValueError:
        return False
    cur = str(m["repeat"].get("until") or "")
    m["repeat"]["until"] = min(cur, prev) if cur else prev     # a cut never EXTENDS a series
    return True


_DATED_TAIL = None


def day_out_of_title(payload: dict) -> dict:
    """«Piano de Abril del martes 2026-10-13» → {title: "Piano de Abril", date: "2026-10-13"} when no `date` came
    (V2-781, agenda-everyday-edits: the model put the day in the title and a one-day move moved the whole series).
    Only an ISO day, or a day with its month AND year («20 de octubre de 2026»), is read out of a title."""
    global _DATED_TAIL
    import re
    if _DATED_TAIL is None:
        _DATED_TAIL = re.compile(r"^(?P<t>.+?)[\s,]+(?:(?:del?|el|on|for|the)\s+)?(?:\w+\s+)?"
                                 r"(?P<d>\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:de\s+)?\w+\s+(?:de\s+)?20\d{2})\s*$", re.I)
    title = str((payload or {}).get("title") or "").strip()
    m = _DATED_TAIL.match(title)
    if not m or str(payload.get("date") or "").strip():
        return payload
    day = m.group("d")
    if not re.match(r"\d{4}-", day):
        from .when import _calendar_date, _strip_accents
        day = _calendar_date(_strip_accents(day.lower()))
    return {**payload, "title": m.group("t").strip(), "date": day} if day else payload
