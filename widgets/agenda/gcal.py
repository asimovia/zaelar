# gcal.py — the Google Calendar GLUE between `widgets/agenda/data.py` and `connectors/calendar/service.py`
# (V2-679), extracted out of data.py (then at its 900-line ceiling) like `widgets/youtube/account.py`.
# `data.py` imports it at the top: nothing here imports `data` at module scope, only lazily inside functions.
#
from __future__ import annotations

import time as _time

from loguru import logger


# CALENDAR CONNECTORS shown in the agenda's header (V2-540). Deliberately a READ of the real inventory, never
# a hardcoded «off»: the day a calendar connector is registered under this family it lights up here with
# nothing else to change. V2-679 built exactly one of the three (Google) — the honest answer for the other
# two stays «not built yet», and showing what we do NOT have is the point, not an embarrassment.
#
# WHY THESE THREE and not the famous ones: Google Calendar is the one everybody has; iCloud's CALENDAR is
# reachable over CalDAV with an app-specific password (unlike iCloud Drive, which CloudKit makes impossible);
# and a generic CalDAV covers Outlook/Fastmail/Nextcloud with one connector instead of three brands.
_CALENDARS = (("google", "Google Calendar"), ("icloud", "iCloud (Apple)"), ("caldav", "CalDAV (Outlook, Fastmail…)"))


def calendars() -> list[dict]:
    """Connection state of each calendar provider, for the header strip.

    `status`: "connected" | "off" (built, not linked) | "unconfigured" (built, no OAuth client registered yet)
    | "unavailable" (no connector exists at all). The widget must be able to tell these apart — «you have not
    linked it» and «we have not built it» are different sentences, and showing the first when the second is
    true is the same class of lie as promising a view."""
    live: dict[str, dict] = {}
    try:
        from connectors import registry
        for d in registry.descriptors():
            if str(d.get("family") or "") in ("agenda", "calendar"):
                live[str(d.get("id") or "")] = d
    except Exception:
        pass                                          # a registry that cannot be read is not a linked calendar
    known = dict(_CALENDARS)
    out = [{"id": cid, "label": (live.get(cid, {}).get("label") or label),
            "status": ("connected" if live[cid].get("connected") else str(live[cid].get("status") or "off"))
                      if cid in live else "unavailable"}
           for cid, label in _CALENDARS]
    out += [{"id": cid, "label": str(d.get("label") or cid),
             "status": "connected" if d.get("connected") else str(d.get("status") or "off")}
            for cid, d in live.items() if cid not in known]
    return out


def svc():
    """Lazy import of the Google Calendar connector facade — `data.py` must stay stdlib-only at module scope
    (the manifest declares `engine:<module>` for what data.py imports). Returns None when the connector cannot
    even be imported — every caller here degrades to local-only behavior when that happens."""
    try:
        from connectors.calendar import service as _s
        return _s
    except Exception:
        return None


#: The read's own hold (`tick`). Process memory on purpose: a restart asks once more, and nothing is written for it.
_READ: dict = {}


def _push(s, m: dict, cal: str) -> tuple[dict | None, str]:
    """Create `m` on Google: (the row to store, "") when it took it, (None, why) when it refused."""
    if isinstance(m.get("repeat"), dict):
        # V2-769 — a SERIES goes up as ONE recurring event (RRULE), and stays OUR row: Google hands back its
        # instances one by one (`singleEvents`), and the sync drops the ones whose master is `googleSeriesId` here —
        # otherwise his Tuesdays would come back as forty loose rows.
        from .mirror import series_event
        res = s.create_event(series_event(m), cal)
        if not res.get("ok"):
            return None, reason_of(res)
        m.pop("mirrorPending", None)
        settle(m)
        m["googleSeriesId"] = res["meeting"].get("googleId") or ""
        m["googleCalendarId"] = res["meeting"].get("googleCalendarId") or cal
        m["googleReminders"] = res["meeting"].get("googleReminders") or ""
        m["googlePopups"] = res["meeting"].get("googlePopups") or []
        return m, ""
    res = s.create_event(m, cal)
    if not res.get("ok"):
        return None, reason_of(res)
    enriched = res["meeting"]
    # V2-722 — `created` TRAVELS WITH THE ROW, like the reminder does: it is the only thing that tells a row this
    # engine just wrote from one that has been in his calendar for weeks, and Google's answer does not carry it.
    # Measured 2026-09-18: 0 of his 71 meetings had one, so `errands/verify.meeting_exists` could only answer False.
    for k in ("reminder_id", "remindAt", "remindAsked", "created", "meetingId", "fromSeries", "fromSeriesId"):
        if k in m:
            enriched[k] = m[k]
    from .mirror import _our_popup
    _our_popup(enriched)                         # the popup it went up with is ours: taken back off when unasked
    return enriched, ""


def repush(s, db: dict, limit: int = 5) -> bool:
    """V2-880 — a row Google refused while connected stays LOCAL, marked `mirrorPending`, and the connect-time
    migration never runs again: it diverged for good. Each sync pass offers the FUTURE ones to Google again, a few
    at a time; a past one is history and stays local. An EDIT Google did not take (`patchPending`, `patch_google`)
    is offered again the same way. A row Google refuses again waits its next try (`hold`), so a row it will never
    take costs one ask an hour, not one a pass. True when a row's mirror state changed — it went up, settled, or
    its next try moved — so the caller stores it."""
    today, rows, moved = _time.strftime("%Y-%m-%d"), db.get("meetings", []), False
    cal = (db.get("google") or {}).get("defaultCalendarId") or ""
    for i, m in enumerate(rows):
        if limit <= 0:
            break
        if not (m.get("mirrorPending") or m.get("patchPending")) or str(m.get("date") or "") < today or not due(m):
            continue
        limit -= 1
        moved = True                                     # it went up, settled, or waits longer: all are stored
        if m.get("patchPending"):
            st: dict = {}
            patch_google(m, st)                          # patched in place; still pending on a refusal
            if m.get("patchPending"):                    # a wait that doubles only when Google answered no
                hold(m, answered=str(st.get("reason") or "").startswith("refused"))
            else:
                settle(m)
            continue
        try:
            pushed, why = _push(s, dict(m), m.get("googleCalendarId") or cal)
        except Exception as e:  # noqa: BLE001 — it stays pending for the next try
            logger.debug(f"agenda: re-push of {m.get('title')!r} failed: {e!r}")
            pushed, why = None, "error"
        if pushed is None:
            hold(m, answered=why.startswith("refused"))    # a wait that doubles only when Google answered no
            continue
        pushed.pop("mirrorPending", None)
        settle(pushed)
        rows[i] = pushed
    return moved


def commit_meeting(db: dict, m: dict, status: dict | None = None, calendar_id: str = "") -> dict:
    """Append a NEW meeting to `db['meetings']`, creating it on Google Calendar FIRST when connected — the
    operator's own acceptance test is "I dictate it, and within seconds it's in the real Google Calendar", so
    the write cannot wait for the next background tick. Returns the dict actually stored (the Google-enriched
    one on success, carrying `googleId`/`source` so the next sync recognizes it as the SAME row instead of
    inventing a duplicate). Best-effort: a Google failure still keeps the LOCAL write — the same rule
    `data._schedule_reminder` already follows, a write must never be lost because a side-effect failed.

    ⚠️ It also STAMPS the day the row was written (V2-692), and that stamp is not decoration: it is the only
    thing that tells a row this engine just created from one the operator has had in his calendar for weeks.
    `nucleo/errands/verify.meeting_exists` is written against it — «a row the errand itself could have
    produced has to SAY SO» — and the field it reads had never been written by anybody, so that verifier
    could only ever return False and NO errand in this house could close by being ACHIEVED; every one of them
    could only ever end by running out of time. Its own note says the unit test missed the shape by writing
    `created` itself, which measured data the product has never produced. A DATE, not a timestamp: that is
    what the verifier compares against.

    `calendar_id` is the calendar he named for THIS write (`calendar_named`); empty → his default calendar.
    `status`, when given, is FILLED with whether the Google mirror happened: `{"mirrored": bool, "reason": str}`,
    reason one of `not_connected` · `refused: <what Google said>` · `error: <no answer, or an exception>`. Keeping the local write is
    right; keeping it SILENTLY is not — the caller turns a refusal into an offer to reconnect (principle: a provider
    is a preference, and what needs his choice is an offer in the reply, never a dead stop or a quiet divergence).
    """
    st = status if isinstance(status, dict) else {}
    st.update(mirrored=False, reason="not_connected")
    m.setdefault("created", _time.strftime("%Y-%m-%d"))
    s = svc()
    if s is not None:
        try:
            if s.connected():
                st["reason"] = "error: no answer"
                pushed, why = _push(s, m, calendar_id or (db.get("google") or {}).get("defaultCalendarId") or "")
                if pushed is not None:
                    m = pushed
                    st.update(mirrored=True, reason="")
                else:
                    st["reason"] = why
        except Exception as e:  # noqa: BLE001
            st["reason"] = f"error: {str(e)[:160]}"
    if not st.get("mirrored") and st.get("reason") != "not_connected":
        m["mirrorPending"] = True   # connected, and Google did not take it: the sync pass pushes it again (V2-880)
    db.setdefault("meetings", []).append(m)
    return m


def rsvp_google(m: dict, answer: str) -> tuple[bool, str]:
    """Answer an invitation on Google and fold the echo back into `m`. (True, "") when it really landed
    THERE; (False, why) otherwise — same lesson as `delete_google`: a silent failure here would leave the
    card claiming the operator answered when the organizer never heard it (V2-697).

    Only Google rows can be answered. A meeting the operator dictated has no other party watching a
    response status, so this door is simply not for it."""
    if m.get("source") != "google":
        return False, "esta cita no es una invitación de Google Calendar"
    s = svc()
    if s is None:
        return False, "el conector de Google Calendar no está disponible en este build"
    try:
        res = s.rsvp(m, answer) or {}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"agenda: no pude responder a «{m.get('title')}» en Google ({e!r})")
        return False, "no pude contactar con Google Calendar"
    if not res.get("ok"):
        why = str(res.get("error") or "Google no guardó tu respuesta")
        logger.warning(f"agenda: Google rechazó la respuesta a «{m.get('title')}»: {why}")
        return False, why
    for k, v in (res.get("meeting") or {}).items():
        m[k] = v
    return True, ""


def delete_google(m: dict, *, session=None) -> bool:
    """Delete this meeting's Google event. True when it is really gone THERE, False when it is not — a refusal, a 404,
    an expired token and a network drop are NOT success (V2-693: 42 rows «deleted», four still in Google, the next
    sync pulled them back). A row that is not from Google owes nothing there and answers True. Never raises.
    `session` (node 2.918): a prepared connector session shared by a bulk delete."""
    if m.get("source") != "google" and not m.get("googleSeriesId"):
        return True
    s = svc()
    if s is None:
        return False
    # V2-769 — OUR series: deleting its MASTER takes every instance. Only ours: one day of a series born in Google is
    # its own instance id, and the fold of one (`googleDays`) already answers to the master's (V2-980-T1).
    if m.get("googleSeriesId") and isinstance(m.get("repeat"), dict):
        m = {**m, "googleId": m["googleSeriesId"]}
    try:
        res = (s.delete_event(m, session=session) if session is not None else s.delete_event(m)) or {}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"agenda: no pude borrar «{m.get('title')}» de Google ({e!r})")
        return False
    if not res.get("ok"):
        logger.warning(f"agenda: Google no borró «{m.get('title')}»: {res.get('error') or res}")
        return False
    return True


def delete_many(rows: list) -> tuple[list, list]:
    """`(gone, stuck)` for a BULK delete: the same per-row verdict as `delete_google`, over ONE connector session (one
    token, one client — node 2.918). A row Google refuses STAYS; a row that lives nowhere in Google is gone."""
    s = svc()
    session = None
    if s is not None and hasattr(s, "Session") and any(m.get("source") == "google" or m.get("googleSeriesId") for m in rows):
        try:
            session = s.Session()
            if session.err:                               # not usable: every row goes through the single door
                session.close()
                session = None
        except Exception as e:  # noqa: BLE001
            logger.warning(f"agenda: no Google session for the bulk delete ({e!r})")
            session = None
    gone, stuck = [], []
    try:
        for m in rows:
            ok = delete_google(m, session=session) if session is not None else delete_google(m)
            (gone if ok else stuck).append(m)
    finally:
        if session is not None:
            session.close()
    return gone, stuck


def connected() -> bool:
    """True when a Google Calendar account is linked RIGHT NOW. ⚠️ `service.status()` answers a DICT with `providers`,
    not `oauth.status()`'s list — the first version walked the dict's keys and its own `except` made it False ALWAYS
    (`test_connected_reads_the_REAL_facade_shape` keeps it honest). Fail-safe: an unreadable connector answers False,
    the side that still offers the connect button."""
    s = svc()
    if s is None:
        return False
    try:
        raw = s.status()
        rows = raw.get("providers") if isinstance(raw, dict) else raw
        if not isinstance(rows, list):
            rows = [rows] if isinstance(rows, dict) else []
        return any(bool(r.get("connected")) for r in rows if isinstance(r, dict))
    except Exception:                                  # noqa: BLE001
        return False


def ui_action(action: str, payload: dict, db: dict) -> dict | None:
    """The UI-only calendar preference (the default calendar). Connect/disconnect moved to the ⚙ Conectores
    section on 2026-10-04 (`/api/calendar/*`); returning None means "not one of mine"."""
    if action == "set_default_calendar":
        cid = str(payload.get("calendarId") or "").strip()
        if not cid:
            return {"ok": False, "error": "falta calendarId"}
        db.setdefault("google", {"calendars": [], "defaultCalendarId": "", "syncTokens": {}, "lastSync": 0})
        db["google"]["defaultCalendarId"] = cid
        return {"ok": True}
    return None


def tick(ctx) -> None:
    """Background sync with Google Calendar (`widgets/background.py`'s mechanism, called from
    `data.py:tick(ctx)` — the scheduler's contract needs it there, this is just where the body lives).

    A DELIBERATE departure from the video connector's on-demand-only precedent (V2-597: "the operator's
    standing rule is absolute control — the suggestions band fills when ASKED, never on a timer"). That rule
    fits a read-only suggestions feed; it does not fit THIS connector, whose whole point — the operator's own
    words — is "si añado algo en Google Calendar... me gustaría que a los 10 segundos ya estuviera en mi
    agenda". Cheap in the steady state: `service.sync` uses Google's own syncToken, so a calendar with no new
    activity between polls costs one empty round-trip per selected calendar, never a re-list."""
    s = svc()
    if s is None or not s.connected():
        return
    from . import data as ag
    from .. import store
    # The round trip reads a COPY and holds no lock: it takes seconds, and a voice write must not wait for it.
    # A read Google refused waits its next try; the writes do not wait with it — each row has its own (`repush`).
    pulled = s.fetch(ag.load_db()) if due(_READ) else None
    if pulled is not None and not pulled.get("ok"):
        hold(_READ, pulled.get("retry_after") or 0, answered=bool(pulled.get("status")))
        pulled = None
    elif pulled is not None:
        settle(_READ)
    # The merge is one step with the rows as they are NOW (`store.mutating`, the contacts' lesson): merging into
    # the copy the pull started from erased the appointment dictated in between — and then noticed its Google
    # twin a second time as «fresh», leaving the first notice orphaned to ring over a moved or cancelled
    # appointment (agenda-appointment-lifecycle EN, 2026-11-06: jobs 207/208 for one row). CRIT-C4c.
    with store.mutating(ag.WIDGET_ID):
        db = ag.load_db()
        res = s.merge(db, pulled) if pulled is not None else {"ok": False}
        if repush(s, db):                                  # what Google refused before, offered again (V2-880)
            res["changed"] = True
        by_key = {(m.get("googleCalendarId"), m.get("googleId")): m
                  for m in db.get("meetings", []) if m.get("source") == "google"}
        for old in res.get("removed") or []:
            ag._cancel_reminder(old, db)
        for old in res.get("moved") or []:                 # moved in Google: its notice moves with it (X8)
            if (m := by_key.get((old["googleCalendarId"], old["googleId"]))) is not None:
                ag.reminders.move_with(m, old, db)
            else:                                         # moved and deleted in the same delta
                ag._cancel_reminder(old, db)
        if res.get("new_keys"):
            # A freshly-synced Google event gets Zaelar's own SPOKEN reminder, same ~2h-before policy as a
            # locally-dictated appointment — Google's own notification is a different, silent channel.
            for key in res["new_keys"]:
                m = by_key.get(key)
                if m and not m.get("allDay") and not m.get("reminder_id"):
                    day = ag.reminders.upcoming(m) or m.get("date", "")   # a series born in Google: its next day
                    jid, at = ag._schedule_reminder(m.get("title", "Cita"), day, m.get("startTime", ""))
                    if jid:
                        m["reminder_id"], m["remindAt"] = jid, at
                        if ag.recur.is_series(m):
                            m["remindFor"] = day
        if res.get("changed"):
            db["currentPlan"] = ag.compute_plan(db)
            ctx.save(db)


def on_calendar_connected() -> None:
    """First contact right after OAuth consent completes (`connectors/calendar/server_api.py`'s callback) —
    an immediate sync so the operator sees their existing Google appointments without waiting for the next
    background tick, PLUS a one-time best-effort migration of pre-existing LOCAL-only future meetings up to
    Google. Operator's explicit requirement: "no quiero que luego haya divergencias... si tienes que
    duplicar los datos por un tema de facilidad, busca la mejor forma de hacerlo" — a meeting already in
    Zaelar must not silently vanish from view the moment Google becomes the source of truth.

    Dedup is the SAME `_titles_overlap` rule the local write path already uses (V2-473): a local meeting that
    already looks like one Google just handed back is left alone, never pushed twice."""
    s = svc()
    if s is None:
        return
    from . import data as ag
    from .. import store
    settle(_READ)                             # a new link is a new account state: the read asks at once
    with store.mutating(ag.WIDGET_ID):        # load → Google pass → save as ONE step, like the tick above
        _migrate_on_connect(s, ag, store)


def _migrate_on_connect(s, ag, store) -> None:
    db = ag.load_db()
    db.pop("connect", None)      # a pushed connect screen from before 2026-10-04, if one is still stored
    res = s.sync(db)
    if not res.get("ok"):
        store.save(ag.WIDGET_ID, db)
        return
    today = ag._today()
    google_ones = [m for m in db.get("meetings", []) if m.get("source") == "google"]
    default_cal = (db.get("google") or {}).get("defaultCalendarId") or ""
    kept: list[dict] = []
    for m in db.get("meetings", []):
        if m.get("source") == "google" or m.get("googleSeriesId") or str(m.get("date") or "") < today:
            kept.append(m)
            continue
        dup = any(m.get("date") == g.get("date") and ag._titles_overlap(m.get("title"), g.get("title"))
                 for g in google_ones)
        if dup:
            kept.append(m)
            continue
        # First connection and later writes need the same parent IDs, recurrence rule and local reminder.
        pushed, _ = _push(s, m, default_cal)
        kept.append(pushed or m)
    db["meetings"] = kept
    db["currentPlan"] = ag.compute_plan(db)
    store.save(ag.WIDGET_ID, db)


# An edit's mirror and the wait owed after a refusal live beside the other mirror readings; reached here by every
# caller (`gcal.patch_google`, `gcal.hold`).
from .mirror import (  # noqa: E402,F401
    RETRY_CEIL_S, RETRY_FLOOR_S, RETRY_NO_ANSWER_S, _patch_series, _settled, due, hold, patch_google, reason_of, settle)
