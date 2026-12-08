"""widgets/agenda/reminders.py — the appointment's NOTICE: scheduled when it is written, cancelled with it.

Extracted from `data.py` byte for byte (V2-705): that file sat 56 lines over the 900-line architecture
ceiling and the ratchet is paid by extracting, never by raising the number. Nothing here changed —
`data.py` re-exports both names, so every caller and every test seam (`data._schedule_reminder`,
`data._cancel_reminder`) keeps working. The notice is a concern of its own: V2-473 gave every meeting a
~2 h alarm by default, and an orphan alarm «fires a ghost appointment», which is why cancelling one is
part of every erase path (`sweep.py`).
"""
from __future__ import annotations

import contextlib


def _schedule_reminder(title: str, date: str, start: str, at: str = "", before_minutes: int = 120) -> tuple:
    """Schedule the appointment's notice. Returns (job_id, display) — ("", reason) when nothing was scheduled.

    V2-473: by default it falls `before_minutes` before the appointment (the operator's «avisos por
    defecto, en plan, dos horas antes»); `at` overrides with an absolute «YYYY-MM-DD HH:MM».
    The prompt is RESOLVED content — what to say when it fires — never the user's raw sentence (the
    remember-and-remind lesson: a raw prompt re-asks the agent to schedule instead of reminding). A notice
    whose instant already passed is not scheduled: an alarm for the past is a fabrication with a bell.
    """
    import time as _t
    # An all-day item has no hour, and its notice is only ever an asked one (V2-781 T513): the item lasts the
    # whole day, so the «already over» check measures against its last minute.
    said, asked = start, bool(at)
    at = at or ("" if start else f"{str(date)[:10]} 09:00")    # all-day: 09:00 that day (operator, 2026-10-10)
    start = start or ("23:59" if at else "")
    try:
        target = _t.mktime((int(date[:4]), int(date[5:7]), int(date[8:10]),
                            int(start[:2]), int(start[3:5]), 0, 0, 1, -1))
    except Exception:  # noqa: BLE001 — unreadable date/time → no notice, the write itself still lands
        return "", "fecha/hora ilegibles"
    if at:
        try:
            when = _t.mktime((int(at[:4]), int(at[5:7]), int(at[8:10]),
                              int(at[11:13]), int(at[14:16]), 0, 0, 1, -1))
        except Exception:  # noqa: BLE001
            return "", "instante del aviso ilegible"
        if asked:
            # An ASKED notice for today whose hour is gone rings soon today, never next week (2026-10-14),
            # and never after the item it announces.
            from nucleo.pulse import notice_today as _nt
            when = _nt.ring_at(when, _t.time(), before=target)
            if when > target:
                return "", "el aviso caería después de la cita"
    else:
        when = target - before_minutes * 60
        if when <= _t.time() + 60 < target:
            when = _t.time() + 60                      # appointment within the window → notice now-ish
    if when <= _t.time() or target <= _t.time() - 60:
        return "", "el instante ya pasó"
    stamp = _t.strftime("%Y-%m-%d %H:%M", _t.localtime(when))
    # The LOW layer, not the motor's internals: `i18n.langs` is the facade every widget reads the language
    # through (the direction ratchet, test_dependency_directions_only_improve). The words are the `voice`
    # pack's, so a generated language gets its own and an unknown one English, never Spanish.
    from i18n import langs as _langs
    # an all-day item has no hour to say (the 23:59 above is only the «already over» line)
    prompt = (_langs.words("agenda.remind_prompt_at", default="").format(title=title, date=date, time=said) if said
              else _langs.words("agenda.remind_prompt", default="").format(title=title, date=date))
    name = f"aviso: {title[:80]}"
    try:
        from nucleo.pulse import scheduler as _sched
        # `origin="agenda"` keeps this notice OUT of the calendar's system-task band (V2-728): it already
        # has a place on screen — the appointment it belongs to — and painting it again would show the
        # operator two things where he wrote one.
        # E0: identical twins (same words, same instant) ring ONCE, as one job — the scheduler's keyed door
        r = _sched.once(prompt, stamp, name, key=_sched.key_for(name), origin="agenda")
    except Exception as e:  # noqa: BLE001 — the scheduler must never lose the agenda WRITE
        return "", str(e)
    if not (r or {}).get("ok"):
        return "", str((r or {}).get("error") or "scheduler")
    if r.get("existed"):
        return str(r.get("id") or ""), stamp
    try:
        _sched.supersede_loose_notices(r.get("display") or stamp)   # V2-781 T519: one alert, the one with a name
    except Exception:  # noqa: BLE001 — the notice itself stands; a loose twin may ring once more
        __import__("logging").getLogger("zaelar.agenda").warning("supersede_loose_notices failed", exc_info=True)
    return str(r.get("id") or ""), stamp


def notice_fields(title: str, date: str, start: str = "") -> dict:
    """`{reminder_id, remindAt}` of the default notice just scheduled, or {} when none could be."""
    jid, at = _schedule_reminder(title, date, start)
    return {"reminder_id": jid, "remindAt": at} if jid else {}


#: The keys a write uses to say WHEN its notice rings («apúntalo el jueves y avísame el miércoles»). Measured in
#: the pair `remember-and-remind-deadline` (V2-781 T513): EN sent `reminder` (dropped as unknown) and ES, with
#: no field to put it in, wrote a second all-day entry named «Aviso» — a calendar line, never an alert.
ASK_KEYS = ("remind", "reminder", "remindAt", "remind_at", "remindOn", "notice", "aviso")
_DAY_BEFORE = ("day before", "dia antes", "dia anterior", "vispera", "the eve")


def asked_instant(raw, date: str, start: str, resolve_date) -> str:
    """The instant («YYYY-MM-DD HH:MM») of the notice he asked for, "" when the value names none.

    A bare DAY rings at the item's own hour — or 09:00 for an all-day item, which has none; a bare HOUR rings
    on the item's day; «the day before» is counted from the item, not from today. A LEAD (`field_types.lead_minutes`:
    `30`, `1h`, `1d`) rings that long before the item's hour (09:00 for an all-day item). A value it cannot read is no
    instant: "" — never the item's own hour (`remind: "60"` rang when the appointment began)."""
    import re
    import time as _t
    from widgets import field_types
    if (lead := field_types.lead_minutes(raw)) is not None:
        at = _t.mktime(_t.strptime(f"{str(date)[:10]} {start or '09:00'}", "%Y-%m-%d %H:%M")) - lead * 60
        return _t.strftime("%Y-%m-%d %H:%M", _t.localtime(at))
    s = str(raw if isinstance(raw, str) else "").strip()
    m = re.match(r"^\s*(?:(.+?)[T ,]+(?:a las |at )?)?(\d{1,2})[:h](\d{2})\s*$", s)
    day, hour = (m.group(1) or "", f"{int(m.group(2)):02d}:{m.group(3)}") if m else (s, "")
    if not (day or hour):
        return ""
    folded = day.lower().translate(str.maketrans("áéíóú", "aeiou"))
    if any(w in folded for w in _DAY_BEFORE):
        try:
            noon = _t.mktime((int(date[:4]), int(date[5:7]), int(date[8:10]), 12, 0, 0, 0, 1, -1))
        except Exception:  # noqa: BLE001
            return ""
        day = _t.strftime("%Y-%m-%d", _t.localtime(noon - 86400))
    elif day and not re.match(r"^\d{4}-\d{2}-\d{2}$", day.strip()):
        # A phrase with no day of its own («el mismo día por la mañana», «ese día», «the same day») is the item's
        # day: the resolver falls back to TODAY, and «por la mañana» read as «mañana» rang TOMORROW (V2-781 pair 3).
        from nucleo.pulse import scheduler as _sched
        day = (_sched.parse_when(_sched._RE_MORNING_NOUN.sub(" ", folded)) or "")[:10]
        if not (day or hour):
            return ""                              # unreadable, with no hour of its own: no instant, never its hour
    day = day or date
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(day)):
        return ""
    return f"{day} {hour or start or '09:00'}"


def ring_as_asked(m: dict, raw, resolve_date) -> str:
    """Move `m`'s notice to the instant he asked for. Returns "" when it rings there, else why it does not."""
    at = asked_instant(raw, str(m.get("date") or ""), str(m.get("startTime") or ""), resolve_date)
    if not at:
        return "no entiendo cuándo quiere el aviso — `remind` es un instante `<code> YYYY-MM-DD[ HH:MM]` o una antelación (30, 1h, 1d)"
    _cancel_reminder(m)
    m.pop("reminder_id", None)
    m.pop("remindAt", None)
    jid, disp = _schedule_reminder(m.get("title", "Cita"), str(m.get("date") or ""), str(m.get("startTime") or ""),
                                   at=at)
    if not jid:
        return disp
    m["reminder_id"], m["remindAt"] = jid, disp
    m["remindAsked"] = True        # V2-796: he asked for it — it goes up to Google as its popup (V2-953)
    from . import gcal
    gcal.patch_google(m)           # Google's echo carries `googlePopups`: only then does Google ring it (`covered_by`)
    #                                a refusal leaves it `patchPending`: the sync pass offers it again, ours rings meanwhile
    return ""


def move_with(m: dict, old: dict, db: dict | None = None) -> None:
    """The row moved outside (its day or hour changed in Google): its notice moves with it (plan estado-UI X8) — the
    old one cancelled, the new one at the same lead: the one he asked for keeps its lead and stays his, else the
    default. `old` is the notice as the row carried it before (`reminder_id`, `remindAt`, `remindAsked`, its day and
    hour). A notice left at the old hour rings over an appointment that is not there."""
    import time as _t
    _cancel_reminder(old, db)
    for k in ("reminder_id", "remindAt", "remindAsked"):
        m.pop(k, None)
    at = ""
    if old.get("remindAsked") and old.get("remindAt") and old.get("startTime") and m.get("startTime"):
        try:
            instant = lambda d, h: _t.mktime(_t.strptime(f"{str(d)[:10]} {h}", "%Y-%m-%d %H:%M"))  # noqa: E731
            lead = instant(old["date"], old["startTime"]) - instant(*str(old["remindAt"]).split(" ")[:2])
            at = _t.strftime("%Y-%m-%d %H:%M", _t.localtime(instant(m["date"], m["startTime"]) - lead))
        except (ValueError, TypeError):
            at = ""                                # an unreadable asked notice gets the default one
    if m.get("allDay") and not at:
        return
    jid, disp = _schedule_reminder(m.get("title", "Cita"), str(m.get("date") or ""), str(m.get("startTime") or ""), at=at)
    if jid:
        m["reminder_id"], m["remindAt"] = jid, disp
        if at:
            m["remindAsked"] = True


def _same_row(a: dict, b: dict) -> bool:
    """The same appointment, in memory or read back from the store: by `id` or `googleId` when either carries one,
    else by what it says and when (a local row has no id of its own)."""
    if a is b:
        return True
    keys = [k for k in ("id", "googleId") if a.get(k) not in (None, "") or b.get(k) not in (None, "")]
    if keys:
        return any(a.get(k) == b.get(k) for k in keys)
    return all(a.get(k) == b.get(k) for k in ("title", "date", "startTime"))


#: The rows a bulk sweep holds while it cancels (`rows_in_hand`): `_cancel_reminder` reads them instead of the store.
_ROWS: dict = {"db": None}


@contextlib.contextmanager
def rows_in_hand(db: dict | None):
    """`with reminders.rows_in_hand(db): …` — the cancels inside read these rows for twins, never the store."""
    prev, _ROWS["db"] = _ROWS["db"], db
    try:
        yield
    finally:
        _ROWS["db"] = prev


def _shared(ref: str, meeting: dict, db: dict | None) -> bool:
    """Does ANOTHER row of the agenda carry this notice? In the rows the caller HOLDS a row is itself by identity —
    twin local rows are equal dicts, and one read as the other took the job the survivor rings by; read back from the
    store (nobody holds rows) the meeting's own copy is the one equal row (`_same_row`)."""
    try:
        if not (held := db is not None):
            from . import data as _d
            db = _d.load_db()
        rows = [m for m in (db or {}).get("meetings", []) if str(m.get("reminder_id") or "") == ref]
        return len(rows) > int(any((m is meeting) if held else _same_row(m, meeting) for m in rows))
    except Exception:  # noqa: BLE001 — unreadable: cancel as before
        __import__("logging").getLogger("zaelar.agenda").warning(f"agenda rows unreadable, notice {ref} cancelled as before", exc_info=True)
        return False


def _cancel_reminder(meeting: dict, db: dict | None = None) -> None:
    """Cancel the meeting's scheduled notice, if it has one and no other row shares it (E0: twins ring as one job).
    Best-effort: an orphan alarm fires a ghost."""
    ref = str((meeting or {}).get("reminder_id") or "").strip()
    if not ref or _shared(ref, meeting or {}, db if db is not None else _ROWS["db"]):
        return
    try:
        from nucleo.pulse import scheduler as _sched
        _sched.cancel(ref)
    except Exception:  # noqa: BLE001 — an orphan alarm fires a ghost: say so
        __import__("logging").getLogger("zaelar.agenda").warning(f"could not cancel notice {ref}", exc_info=True)


def _rang(m: dict) -> bool:
    """Has the notice stored for `remindFor` stopped waiting — rung, cancelled, or never scheduled at all? An id the
    scheduler does not know as its own is left be (unknown is not «rang»)."""
    ref = str(m.get("reminder_id") or "").strip()
    if not ref:
        return True
    try:
        from nucleo.pulse import scheduler as _sched
        return _sched.is_pending(ref) is False
    except Exception:  # noqa: BLE001 — unreadable: leave the stored notice as it is
        __import__("logging").getLogger("zaelar.agenda").warning(f"notice {ref} unreadable, left as it is",
                                                                 exc_info=True)
        return False


def upcoming(m: dict, today: str) -> str:
    """The occurrence a series' notice belongs to now: the first day ≥ today — or, when the notice for that day has
    already rung (or could not be scheduled), the occurrence after it (V2-872 F2). "" when none is left."""
    import datetime as _dt
    from . import recur
    nxt = recur.next_occurrence(m, today)
    if nxt and nxt == m.get("remindFor") and _rang(m):
        try:
            after = (_dt.date.fromisoformat(nxt) + _dt.timedelta(days=1)).isoformat()
        except ValueError:
            return nxt
        nxt = recur.next_occurrence(m, after)
    return nxt


def roll_series(load, save) -> bool:
    """A REPEATING appointment's notice moves on to its next occurrence (V2-769). A series stores ONE notice — the
    next one. Once it has RUNG, the next occurrence's is scheduled at once (V2-872 F2): not when the day changes, since
    an engine woken only for that notice may sleep long before then, and the series would then never ring again.
    Called from the agenda's tick, right after one of its notices rang, and when the pulse starts (`roll_notices`).
    `remindFor` marks which occurrence the stored notice belongs to, so a notice that could not be scheduled is
    not retried on every tick. True when something changed."""
    import time as _t
    db = load()
    today, changed = _t.strftime("%Y-%m-%d"), False
    for m in db.get("meetings", []):
        if not isinstance(m.get("repeat"), dict) or m.get("allDay") or not m.get("startTime"):
            continue
        nxt = upcoming(m, today)
        if not nxt or m.get("remindFor") == nxt:
            continue
        _cancel_reminder(m)
        m.pop("reminder_id", None)
        m.pop("remindAt", None)
        m.pop("remindAsked", None)         # the next occurrence gets the DEFAULT notice
        jid, at = _schedule_reminder(m.get("title", "Cita"), nxt, m.get("startTime", ""))
        if jid:
            m["reminder_id"], m["remindAt"] = jid, at
        m["remindFor"] = nxt
        changed = True
    if changed:
        save(db)
    return changed


def drop_orphans(db: dict) -> list[str]:
    """Cancel every pending agenda notice that NO row carries, and return their ids.

    A notice is a derivative of its appointment's row (`reminder_id`): the row is the one writer, and a job the
    row no longer points at is an alarm for a ghost — it rings the old hour of a moved appointment or announces
    a cancelled one. The writers now move or cancel it with the row; this is the self-heal for a job left behind
    before that, or by a write that scheduled and then could not land. Called under the widget's own lock, so
    a notice an action is scheduling at this very moment is never read as unowned."""
    carried = {str(m.get("reminder_id") or "") for m in db.get("meetings", []) if m.get("reminder_id")}
    gone: list[str] = []
    try:
        from nucleo.pulse import scheduler as _sched
        for e in _sched.pending_carrying("origin"):
            if (e.get("detail") or {}).get("origin") != "agenda" or str(e.get("id")) in carried:
                continue
            if _sched.cancel(str(e["id"])):
                gone.append(str(e["id"]))
    except Exception:  # noqa: BLE001 — the heal is best-effort; the next tick tries again
        __import__("logging").getLogger("zaelar.agenda").warning("drop_orphans failed", exc_info=True)
    return gone


def covered_by(job_id, db: dict | None = None) -> str:
    """`"google"` when the notice `job_id` belongs to an appointment Google Calendar alarms on its own, else "".

    V2-796 — the operator's rule: «si Google Calendar ya avisa al usuario, no tenemos que lanzar un aviso desde el
    propio agente». Asked AT FIRE TIME, never at schedule time, because he can remove the Google alarm in between.
    A notice he ASKED for («avísame el miércoles») went up to Google as its own popup (`meeting_to_event`, V2-953): it
    yields only once Google's read brings that minute back (`googlePopups`), else it is ours. An unknown alarm state
    answers "" — a notice too many is better than a lost one."""
    ref = str(job_id or "").strip()
    if not ref:
        return ""
    if db is None:
        from . import data
        db = data.load_db()
    m = next((x for x in db.get("meetings", []) if str(x.get("reminder_id") or "") == ref), None)
    if not m or (m.get("source") != "google" and not m.get("googleSeriesId")):
        return ""
    if m.get("remindAsked"):     # his asked minute rings from Google ONLY once Google read it back (V2-953)
        from connectors.calendar.google_calendar import asked_minutes
        mins = asked_minutes(m)
        return "google" if mins is not None and mins in (m.get("googlePopups") or []) else ""
    mode = str(m.get("googleReminders") or "")
    if mode == "popup":
        return "google"
    if mode == "default":
        cal = next((c for c in (db.get("google") or {}).get("calendars", [])
                    if c.get("id") == m.get("googleCalendarId")), None)
        if cal and cal.get("alarms") is True:
            return "google"
    return ""
