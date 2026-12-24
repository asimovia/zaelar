#
# sweep.py — CLEARING A WINDOW OF THE CALENDAR, KEEPING WHAT HE NAMES (V2-693), and the bulk half of a cancellation.
#
# `clear_all` taught (2026-08-14) that an intention with no action behind it cannot be gotten right by the model; on
# 2026-09-14 «limpia todo los items de esta semana, menos lo de mañana a las 15h» met the same wall one size down —
# «menos estos» is not a nuance of «todo», it is a different action. Its own module because `data.py` sits on its
# ceiling (a ratchet is paid by EXTRACTING); back-imports are lazy and one-directional (`data.py` calls in here).
#
from __future__ import annotations

from . import gcal
from . import reminders as _rem


def keep_list(payload: dict) -> list[dict]:
    """What the operator asked to KEEP, as rows of `{title?, date?, time?}`.

    Three shapes reach here and all three are how a person says it: a plain string («el kickoff»), a list of
    strings, or rows carrying a date and an hour («mañana a las 15h»). Anything unreadable is DROPPED rather
    than guessed — a keeper we cannot read must never silently become a deletion."""
    from . import data as _data

    raw = payload.get("keep")
    if raw is None:
        raw = payload.get("except")
    if raw is None:
        return []
    rows = raw if isinstance(raw, (list, tuple)) else [raw]
    out = []
    for r in rows:
        if isinstance(r, str) and r.strip():
            out.append({"title": r.strip()})
        elif isinstance(r, dict):
            row = {}
            if str(r.get("title") or "").strip():
                row["title"] = str(r["title"]).strip()
            if str(r.get("date") or "").strip():
                row["date"] = _data._resolve_date(str(r["date"]))
            t = str(r.get("time") or r.get("startTime") or "").strip()
            if t:
                row["time"] = t
            if row:
                out.append(row)
    return out


def kept(m: dict, keep: list[dict]) -> bool:
    """Does this appointment match ANY keeper? A keeper with several fields must match all of the ones it
    names — «mañana a las 15h» is a date AND an hour, and matching on the date alone would keep the rest of
    that day."""
    from . import data as _data

    for k in keep or []:
        if "date" in k and str(m.get("date") or "") != k["date"]:
            continue
        if "time" in k and str(m.get("startTime") or "") != k["time"]:
            continue
        if "title" in k and not _data._titles_overlap(k["title"], m.get("title")):
            # `_titles_overlap`, NOT plain containment (V2-473 round 6): it drops the filler words a person says, so
            # «el kickoff» finds «Laura/Alex kickoff product intro» — the sentence he actually said.
            continue
        return True
    return False


def window(payload: dict) -> tuple[str, str]:
    """The closed date window the sweep applies to. With no end, the window is the single day he named; an
    inverted pair is swapped rather than refused, because «del viernes al lunes» is a window either way."""
    from . import data as _data

    lo = _data._resolve_date(str(payload.get("from") or payload.get("start") or ""))
    hi = _data._resolve_date(str(payload.get("to") or payload.get("end") or "")) if (
        payload.get("to") or payload.get("end")) else lo
    return (hi, lo) if hi < lo else (lo, hi)


def in_window(db: dict, payload: dict) -> list[dict]:
    """The appointments the window covers, kept and doomed alike — what any decision about this sweep has to
    be measured against, and the list the refusal below reads its options from."""
    lo, hi = window(payload)
    # V2-769 — a SERIES contributes the days it has inside the window (copies carrying `seriesDate`), so
    # the count, the keepers and the refusal all see what the calendar shows.
    from . import recur
    from widgets.agenda import series as _series_m
    return [m for m in recur.expand(db.get("meetings", []), lo, hi) if lo <= str(m.get("date") or "") <= hi]


def unmatched(rows: list[dict], keep: list[dict]) -> list[dict]:
    """The keepers that match NOTHING in the window (V2-720).

    Measured 2026-09-17 22:01, session `e22cdba8`. «Can you delete all the items but the meeting with Ivan?
    Please do not delete the meeting with Ivan» arrived as:

        clear_range {from: "hoy", to: "hoy", keep: {title: "Approval rules: who signs off"}}

    A real keeper, correctly shaped, naming an appointment that WAS NOT THERE. `kept()` answered False for
    every row, so the exception silently evaporated and the day went — Ivan's ten o'clock included, the one
    thing he had said twice not to touch. The model then told him the tool «didn't let me specify an
    exception», which was never true: it had specified one, at a phantom.

    An exception that matches nothing is NOT the same call minus the exception — it is a call built on a
    wrong belief about the data, and the one thing that must never follow from it is the full deletion. So
    it refuses and hands back what the window really holds, which is the list the keeper should have been
    picked from. Same rule as `rows.plan`'s `nothing_matched`, one floor down: on a destructive op, «nothing
    matched» never quietly means «no change», and here it must never mean «everything»."""
    return [k for k in (keep or []) if not any(kept(m, [k]) for m in rows)]


def radius(action: str, payload: dict, db: dict) -> int | None:
    """How many appointments this call would actually delete — the widget's own answer to «how much does
    this touch», read by `nucleo/acts/act_policy._scope` before the consent rule decides (V2-720).

    The rail was already written («the gate is the RADIUS, not the verb», V2-707) and this sweep walked
    straight past it: `clear_range`'s selector is `from`, a DATE, so a filled `from` read as «names one
    thing» and a whole day of deletions was charged the friction of a single appointment — `confirm: true`
    in the manifest, `fast` in the call, no question asked, while the operator was in the middle of saying
    «and ask me for confirmation». A window is not an item, and only the widget can count what its own
    window holds. `None` means «I cannot count this one», and the caller keeps whatever it decided before."""
    try:
        if action == "cancel_meeting":                     # the appointments it names by id: one each (V2-965)
            return len(ids_of(payload)) or None
        if action in ("clear_range", "clear"):
            return len([m for m in in_window(db, payload) if not kept(m, keep_list(payload))])
        if action == "clear_all":
            return len(db.get("meetings", []) or []) + len(db.get("tasks", []) or [])
        if action in ("clear_list", "delete_list"):        # a named LIST is a container: its rows are what goes
            raw = payload.get("list") or payload.get("name") or payload.get("listId")
            from . import task_read
            lst = task_read.list_by_id(db, raw)[0] if str(raw or "").strip() else None   # none named: the handler refuses
            # `delete_list` takes the list too (one thing more, as the video card counts it); General is only emptied
            return None if lst is None else (len([t for t in db.get("tasks", []) if str(t.get("listId") or "") == lst["id"]])
                                             + (action == "delete_list" and lst["id"] != task_read.GENERAL))
    except Exception:  # noqa: BLE001 — an uncountable radius is not a smaller one
        return None
    return None


def clear_range(db: dict, payload: dict) -> tuple[dict, list[dict]]:
    """Run the sweep over `db` IN PLACE and answer `(result, stuck)`.

    A row Google REFUSED to delete STAYS. Dropping it locally anyway would report a deletion the cloud never
    made, and the next sync pulls it straight back — which is exactly what happened the first time this ran
    against his real calendar: 42 reported gone, four still there."""
    from . import data as _data

    lo, hi = window(payload)
    keep = keep_list(payload)
    rows = in_window(db, payload)
    missing = unmatched(rows, keep)
    if missing:
        # NOTHING is deleted and nothing is written: the caller answers the refusal, the operator hears which
        # keeper did not exist, and the next call is aimed at a title that is really there.
        have = [str(m.get("title") or "") for m in rows if str(m.get("title") or "")]
        names = ", ".join(f"«{k.get('title') or k.get('date') or '?'}»" for k in missing[:3])
        return {"ok": False, "error": "keep_not_found", "removed": 0, "from": lo, "to": hi,
                "missing": [k.get("title") or k.get("date") or "?" for k in missing],
                "options": have[:12],
                "detail": (f"No he borrado nada: {names} no está en ese tramo, así que no podía conservarlo. "
                           f"Ahí hay: {'; '.join(have[:12]) or '(nada)'}.")}, []
    doomed = [m for m in rows if not kept(m, keep)]
    # V2-769 / V2-980-T1 — a row with many days loses the DAYS inside the window, never the rest: «vacía esta semana»
    # leaves next week's piano. WHICH row a drawn day is, and how Google takes losing it, is `reach`'s answer.
    from . import gseries, meeting_trash, reach, recur
    parts: list[dict] = []
    days_of: dict[int, tuple[dict, list[str]]] = {}
    plain = []
    for occ in doomed:
        row = reach.row_of(db, occ)
        if row is None:
            plain.append(occ)
        else:
            days_of.setdefault(id(row), (row, []))[1].append(str(occ["date"]))
    skipped, stuck, partly = 0, [], []
    for row, days in days_of.values():
        what = reach.kind(row)
        if what == reach.SERIES:
            for d in sorted(set(days)):
                if recur.skip(row, d):
                    meeting_trash.put(db, "skip", [row], into=parts, day=d)
                    skipped += 1
            gcal.patch_google(row)                     # the skipped days leave Google too (V2-770)
        elif what == reach.FOLD:
            n, st = gseries.take_days(db, row, days, parts)
            skipped += n
            stuck += st
        elif set(recur.occurrences(row, row.get("date") or "", recur.stretch(row) or row.get("date") or "")) <= set(days):
            plain.append(row)                          # a stretch the window holds whole: ONE event goes
        else:
            partly.append(label(row))                  # part of a stretch: one event in Google, never cut in silence
    gone, stuck_plain = gcal.delete_many(plain)
    stuck += stuck_plain
    meeting_trash.put(db, "delete", gone, into=parts)
    meeting_trash.put_parts(db, parts)       # ONE trash entry for the sweep: `restore_meeting` brings all of it back
    db["meetings"] = [m for m in db.get("meetings", []) if m not in gone]
    with _rem.rows_in_hand(db):              # E0: a notice a surviving twin still carries stays
        for m in gone:
            _data._cancel_reminder(m)
    for b in list(db.get("blocks", [])):
        if lo <= str(b.get("date") or "") <= hi:
            db["blocks"].remove(b)
    res = {"removed": len(gone) + skipped, "from": lo, "to": hi,
           "kept": [m.get("title") for m in db.get("meetings", [])
                    if lo <= str(m.get("date") or "") <= hi and kept(m, keep)]}
    if partly:                                 # said: the window holds only part of a stretch, and it stays whole
        res["partly"] = partly
    if stuck:
        # NAMED, not counted: «no pude con 4» is a number he can do nothing with.
        res["failed"] = [m.get("title") for m in stuck]
    return res, stuck


# ── the appointments a call NAMES, by their ids (V2-965) ─────────────────────────────────────────────────
ID, IDS = "meetingId", "meetingIds"


def ids_of(payload: dict) -> list[str]:
    """Every id the call names — `meetingId` and the list `meetingIds` (a list, or one text of ids between commas) —
    once each, in the order given."""
    raw = (payload or {}).get(IDS)
    many = raw if isinstance(raw, (list, tuple)) else str(raw or "").split(",")
    return list(dict.fromkeys(x for x in (str(y or "").strip() for y in [(payload or {}).get(ID), *many]) if x))


def named(db: dict, payload: dict) -> tuple[list[dict], list[str]]:
    """`(rows, unknown)`: the rows whose `meetingId` the call names, and the ids no row has. A place, a title or a
    word is never read here: the door (`widgets/refs.resolve` against `index.ref_index`) turned his words into ids."""
    by_id = {str(m.get(ID) or ""): m for m in db.get("meetings", []) if m.get(ID)}
    ids = ids_of(payload)
    return [by_id[i] for i in ids if i in by_id], [i for i in ids if i not in by_id]


def _matches(db: dict, payload: dict) -> list[dict]:
    """The meetings a call names by id, kept only where they fall on its `date` when it gives one (one day of a
    series names the series; a row that is not on that day is not the one meant)."""
    from . import data as _data
    from widgets.agenda import series as _series_m
    rows, _unknown = named(db, payload)
    date = _data._resolve_date(str(payload["date"])) if str(payload.get("date") or "") else ""
    return [m for m in rows if not date or _series_m.on(m, date)]


def label(m: dict) -> str:
    """«Dentist» thu 2026-12-10 17:00 — how a question or a refusal names one appointment. A stretch names its first
    and last day once («Away» 2026-12-20–2027-01-04), never each day of it."""
    from . import recur
    day = f"{m.get('date', '')}–{recur.stretch(m)}" if recur.stretch(m) else m.get("date", "")
    return f"«{m.get('title') or '?'}» {day} {'' if m.get('allDay') else m.get('startTime', '')}".strip()


def with_copies(db: dict, rows: list[dict]) -> list[dict]:
    """`rows` and every identical copy of each (one `dup_key`, BY IDENTITY): an id names the whole appointment."""
    keys, seen = {dup_key(m) for m in rows}, {id(m) for m in rows}
    return list(rows) + [m for m in db.get("meetings", []) if id(m) not in seen and dup_key(m) in keys]


def dup_key(m: dict) -> tuple:
    """The index, dedupe and cancellation share this identity. A detached day cannot be
    a copy of a different parent's day or of a standalone appointment at the same time."""
    from . import reach
    owner = ("series", m.get("meetingId")) if reach.by_rule(m) else (
        m.get("fromSeriesId") or (m.get("meetingId") if m.get("fromSeries") else None))
    return (str(m.get("title") or "").strip().lower(), str(m.get("date") or ""),
            str(m.get("startTime") or ""), owner, m.get("googleCalendarId"))


def dedupe_meetings(db: dict, payload: dict) -> tuple[dict, list[dict]]:
    """KEEP ONE of each identical group and remove the copies. The action «simplify to one» needed (V2-710).

    «Simplify to one» once removed BOTH: `cancel_meeting` removes every identical copy on purpose (eleven copies
    of one «Dentist» are a sync artifact), and there was no way to say «leave one». The gap was VOCABULARY.

    `meetingId`/`date` NARROW which groups are touched (the group of the appointment named by its id); with neither,
    every duplicate group in the calendar is collapsed. A group is identical title + day + hour.
    """
    groups: dict[tuple, list[dict]] = {}
    one, unknown = named(db, payload)
    if unknown:
        return {"ok": False, "error": "not_found", "unknown": unknown, "detail": "no appointment has that id"}, []
    keys = {dup_key(m) for m in one}
    pool = [m for m in db.get("meetings", []) if not keys or dup_key(m) in keys]
    if not pool:
        return {"ok": False, "error": "not_found", "detail": "no appointment matches that"}, []
    from . import data as _data
    raw_date = str(payload.get("date") or "")
    date = _data._resolve_date(raw_date) if raw_date else ""
    for m in pool:
        if date and str(m.get("date") or "") != date:
            continue
        groups.setdefault(dup_key(m), []).append(m)
    extra = [m for rows in groups.values() for m in rows[1:]]
    if not extra:
        return {"ok": True, "removed": 0, "kept": len(groups),
                "detail": "no duplicates to collapse — nothing was touched"}, []
    gone, stuck = [], []
    for m in extra:                                        # the same order as `cancel_meeting`: Google first
        if gcal.delete_google(m):
            with _rem.rows_in_hand(db):      # E0: the surviving row keeps the one job the twins shared
                _data._cancel_reminder(m)
            gone.append(m)
        else:
            stuck.append(m)
    # BY IDENTITY, never by value: identical copies are EQUAL dicts, so `m not in gone` removes the one
    # this action exists to keep. (`cancel_meeting` can use `in` because it wants every copy gone.)
    _gone_ids = {id(m) for m in gone}
    db["meetings"] = [m for m in db.get("meetings", []) if id(m) not in _gone_ids]
    res = {"ok": True, "removed": len(gone), "kept": len(groups),
           "titles": sorted({str(m.get("title") or "") for m in gone})[:6]}
    if stuck:
        res["failed"] = [m.get("title") for m in stuck]
    return res, stuck


def every(payload: dict, hits: list[dict]) -> bool:
    """EVERY match: `all: true`, or `whole: true` over SEPARATE appointments (no series) — «whole» is the whole of what the
    title names; the model reached for it in both languages (live 2026-10-28, «quítalas todas» / «kill all entries like this»)."""
    from . import reach
    return reach.yes(payload.get("all")) or (reach.yes(payload.get("whole")) and not any(reach.by_rule(m) for m in hits))


def cancel_every(db: dict, hits: list[dict], *, plural: bool = False) -> tuple[dict, list[dict]]:
    """Delete `hits` — every one when the order was plural (live 2026-10-28: 176 one-day «Comedor» rows and four
    turns of «quitarlas todas» answered with «which one?»), and the tail of `cancel_meeting` otherwise. One trash
    entry holds the set (`restore_meeting` brings it all back); a row Google refuses STAYS (the `clear_range` lesson)."""
    from . import data as _data, meeting_trash
    gone, stuck = gcal.delete_many(hits)                 # one Google client for the whole set (node 2.918)
    meeting_trash.put(db, "delete", gone)
    db["meetings"] = [m for m in db.get("meetings", []) if m not in gone]
    with _rem.rows_in_hand(db):                          # E0: a notice a surviving twin still carries stays
        for m in gone:
            _data._cancel_reminder(m)
    dates = sorted({str(m.get("date") or "") for m in gone})
    res = {"ok": True, "removed": len(gone), "title": str((gone or hits)[0].get("title") or ""),
           "date": dates[0] if dates else str(hits[0].get("date") or ""), "cancelled": [label(m) for m in gone]}
    if plural:
        res.update({"all": True, "until": dates[-1] if dates else "", "days": len(dates)})
    if stuck:
        res["failed"] = [m.get("title") for m in stuck]
    return res, stuck


def cancel_meeting(db: dict, payload: dict) -> tuple[dict, list[dict]]:
    """Cancel the appointments the payload NAMES BY ID (`meetingId`, or several in `meetingIds`), IN PLACE, and
    answer `(result, stuck)`. Nothing that is not named by its id is ever cancelled (V2-965): a title, a place or a
    word never reaches this function — the door resolved them to ids, and several ids were asked as ONE question
    that named each one (`confirm.confirm_values`).

    Refusals, each a sentence the model can act on, none of them a deletion:
      · no id → `selector_missing` (the contract upstream already refuses it; belt and braces here);
      · ONE id no row has → `not_found` naming it — the whole batch is refused, nothing goes;
      · a SERIES with no day, no `whole` and no `from` → `series_needs_scope`.
    A row Google refuses to delete STAYS (the `clear_range` lesson: 42 reported gone, four still there).
    """
    from . import data as _data, edit, meeting_trash, reach, recur, series_days
    if not ids_of(payload):
        return {"ok": False, "error": "selector_missing",
                "detail": "cancel_meeting needs `meetingId` (or `meetingIds`) — an empty selector never means «every meeting»"}, []
    rows, unknown = named(db, payload)
    hits = with_copies(db, _matches(db, payload))
    _gday = _data._resolve_date(str(payload.get("date") or "")) if str(payload.get("date") or "").strip() else ""
    # WHICH days of each named row go is `reach`'s answer, row by row (V2-980-T1): one row whose days the order does not
    # settle (a true series with no day, one day inside a stretch) stops the whole call, before anything is touched.
    if not unknown and (_ask := reach.needs_scope(rows, payload, _gday)) is not None:
        return _ask, []
    if unknown or not set(map(id, rows)) <= set(map(id, hits)):
        off = [label(m) for m in rows if id(m) not in set(map(id, hits))]
        return {"ok": False, "error": "not_found", "unknown": unknown,     # `actions` asks him which (V2-950 T3)
                "detail": ("nothing was cancelled: " + (f"no appointment has the id {', '.join(unknown)}" if unknown
                           else f"{'; '.join(off)} is not on that day"))}, []
    if (_folds := [m for m in rows if reach.kind(m) == reach.FOLD]):
        return _with_folds(db, payload, rows, _folds, _gday)
    if every(payload, hits):                               # the plural: the whole set it names, no question
        return cancel_every(db, hits, plural=True)
    # Our own series by the same reading (`reach.scope`): its whole, a day of it, or from a day on.
    _scope = {id(m): reach.scope(m, payload, _gday)[0] for m in hits if reach.kind(m) == reach.SERIES}
    _sers = [m for m in hits if id(m) in _scope]
    if _sers and any(_scope[id(m)] in (reach.WHOLE, reach.FROM) for m in _sers):
        if uncertain := series_days.uncertain(db["meetings"], _sers):
            return {"ok": False, "error": "ambiguous", "options": [label(m) for m in _sers + uncertain]}, []
        hits += [m for m in db.get("meetings", []) if m not in hits and series_days.series_of(m, _sers) is not None]
    # V2-769 — WITH a date, one day of a series is cancelled and the rest of the series stays («este jueves no
    # hay flauta»). Without one — or with `whole` — the series goes entirely, like any appointment.
    _day = _gday
    # V2-770 — «a partir de enero ya no hay piano»: the series ENDS the day before; nothing earlier is touched.
    _ser = [m for m in hits if isinstance(m.get("repeat"), dict)]   # every cancellation can be put back (restore_meeting)
    _prev = {id(m): str((m.get("repeat") or {}).get("until") or "") for m in _ser}
    # A `from` beside `whole` is the cut, never the whole series: of two readings of one call, the one that touches less
    # (measured: «delete her birthday from 2029 on» came as {whole, from} and every year of it went).
    if _ser and all(_scope.get(id(m)) == reach.FROM for m in _ser) and all(edit.cut_from(m, payload) for m in _ser):
        for m in _ser:
            gcal.patch_google(m)
            meeting_trash.put(db, "cut", [m], until_before=_prev.get(id(m), ""))
        for m in [m for m in hits if (s := series_days.series_of(m, _ser)) is not None
                  and str(m.get("date") or "") > s["repeat"]["until"]]:
            if gcal.delete_google(m):                  # a day moved out of it, past the new end, ends with it
                db["meetings"] = [x for x in db.get("meetings", []) if x is not m]
                with _rem.rows_in_hand(db):
                    _data._cancel_reminder(m)
        return {"ok": True, "removed": 0, "title": str(_ser[0].get("title") or ""),
                "until": _ser[0]["repeat"]["until"], "series_kept": True}, []
    # A SERIES named with no day and no `whole` is a QUESTION, never the whole series (V2-769): `reach.needs_scope`
    # above, for every named row, before anything was touched.
    if _day and not reach.whole(payload):
        once = [m for m in hits if _scope.get(id(m)) == reach.DAY]
        if once and all(recur.skip(m, _day) for m in once):
            meeting_trash.put(db, "skip", once, day=_day)
            for m in once:
                gcal.patch_google(m)                   # V2-770: the skipped day leaves Google too
            hits = [m for m in hits if m not in once]
            if not hits:
                return {"ok": True, "removed": 1, "title": str(once[0].get("title") or ""), "date": _day,
                        "series_kept": True}, []
    res, stuck = cancel_every(db, hits)
    if reach.whole(payload) and _ser and (_left := series_days.left_behind(db, _ser)):
        res["left"] = [f"{m.get('title')} {m.get('date')}" for m in _left][:6]   # said as a failure upstream
    return res, stuck


def _with_folds(db: dict, payload: dict, rows: list[dict], folds: list[dict], day: str) -> tuple[dict, list[dict]]:
    """Several named rows, some of them series born in Google: each fold as `reach.scope` reads it (`gseries`), the
    others through the agenda's own path, in one answer."""
    from . import gseries, reach
    plan = [(m, *reach.scope(m, payload, day)) for m in folds]
    for m, what, val in plan:                          # every fold checked before ANY row is touched (V2-980-T10)
        if (refusal := gseries.check(m, what, val)) is not None:
            return refusal, []
    res: dict = {"ok": True, "removed": 0, "cancelled": [], "title": str(rows[0].get("title") or "")}
    stuck: list[dict] = []
    rest = [m for m in rows if reach.kind(m) != reach.FOLD]
    if rest:
        r, st = cancel_meeting(db, {**payload, ID: "", IDS: [str(m.get(ID) or "") for m in rest]})
        if not r.get("ok"):
            return r, st
        res["removed"] += int(r.get("removed") or 0)
        res["cancelled"] += list(r.get("cancelled") or [label(m) for m in rest])
        res["failed"] = list(r.get("failed") or [])
        stuck += st
    for m, what, val in plan:
        r, st = gseries.cancel_one(db, m, what, val)
        if not r.get("ok"):
            if not res["removed"] and not res["cancelled"] and not stuck:
                return r, stuck                        # nothing was touched: its refusal is the answer
            res.setdefault("failed", []).append(m.get("title"))
            stuck.append(m)                            # the others went: said as a failure of this one, never «nothing»
            continue
        res["removed"] += int(r.get("removed") or 0)
        res["cancelled"].append(label(m))
        res.setdefault("failed", []).extend(r.get("failed") or [])
        stuck += st
        if len(rows) == 1:
            res = {**r, "cancelled": res["cancelled"]}
    if not res.get("failed"):
        res.pop("failed", None)
    return res, stuck
