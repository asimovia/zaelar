"""widgets/agenda/mirror.py — the Google mirror of a write, as the operator hears it: which calendar he named, and
what the answer offers when a connected calendar did not take the write (split from `gcal.py`, which does the
round trip and fills the status this module reads); the mirror of an EDIT, owed until Google takes it; and the wait
owed after Google refused (`due` / `hold` / `settle`), one for a row and for the background read."""
from __future__ import annotations

import time as _time

from loguru import logger


#: A call Google refused is asked again only after a wait that DOUBLES from this floor: the sync runs every 10 s
#: with a screen open, and asking a refusing API at that pace is how a quota becomes a ban.
RETRY_FLOOR_S = 60
#: …up to this ceiling: an hour holds a refusal of the day (the daily quota, a calendar he cannot write) at 24 asks a
#: day, while a passing refusal (a per-minute quota, a 5xx) is retried within minutes.
RETRY_CEIL_S = 3600
#: A failure with no answer from Google (no network, a dropped connection) is not a refusal: it is tried again after
#: this fixed wait and does not lengthen the doubling — an hour without wifi must not hold the sync for an hour.
RETRY_NO_ANSWER_S = 30


def _now() -> float:
    return _time.time()


def due(state: dict) -> bool:
    """May this be asked of Google now? `state` is a row, or the read's `_READ`: its `retryAt` is the next try."""
    try:
        return _now() >= float(state.get("retryAt") or 0)
    except (TypeError, ValueError):
        return True                               # an unreadable hold holds nothing


def hold(state: dict, wait_s: float = 0.0, answered: bool = True) -> None:
    """Google refused: the next try waits twice the last wait, between the floor and the ceiling — or the wait Google
    named (`Retry-After`) when that is longer, never past the ceiling. A failure Google never `answered` waits only
    RETRY_NO_ANSWER_S and leaves the doubling where it was."""
    if not answered:
        state["retryAt"] = _now() + RETRY_NO_ANSWER_S
        return
    try:
        gap = min(RETRY_CEIL_S, max(RETRY_FLOOR_S, 2 * float(state.get("retryGap") or 0)))
    except (TypeError, ValueError):
        gap = RETRY_FLOOR_S
    state["retryGap"] = gap
    state["retryAt"] = _now() + max(gap, min(RETRY_CEIL_S, float(wait_s or 0)))


def settle(state: dict) -> None:
    """Google took it (or has nothing to take): no wait is owed."""
    state.pop("retryAt", None)
    state.pop("retryGap", None)


def calendar_named(db: dict, name) -> str:
    """The id of the Google calendar he NAMED («put it in Work»), or "" when it names none we know. Matched by id,
    then by its name folded; a name that matches nothing is not a refusal — the write goes to the default calendar
    and the answer says the name was not found (a destination is a preference, never a gate)."""
    want = str(name or "").strip()
    if not want:
        return ""
    from .details import _strip_accents
    cals = [c for c in ((db.get("google") or {}).get("calendars") or []) if isinstance(c, dict) and c.get("id")]
    hit = next((c for c in cals if str(c["id"]) == want), None)
    if hit is None:
        f = _strip_accents(want.lower())
        hit = next((c for c in cals if _strip_accents(str(c.get("summary") or "").lower()) == f), None) or \
            next((c for c in cals if f in _strip_accents(str(c.get("summary") or "").lower())), None)
    return str(hit["id"]) if hit else ""


def mirror_offer(status: dict | None) -> dict:
    """What the reply says when a CONNECTED calendar did not take the write: the extra keys of the action's answer
    (`mirror` + a spoken `message` that offers to reconnect), or {} when there is nothing to offer — mirrored, or no
    calendar connected at all (an operator who never linked Google is not asked to, at every appointment).
    The line is the `voice` pack's `agenda.mirror_failed`, in the active language."""
    st = status if isinstance(status, dict) else {}
    if st.get("mirrored") or not str(st.get("reason") or "") or st.get("reason") == "not_connected":
        return {}
    try:
        from i18n import langs as _langs
        line = _langs.words("agenda.mirror_failed", default="") or ""
    except Exception:  # noqa: BLE001
        line = ""
    return {"mirror": {"mirrored": False, "reason": str(st.get("reason") or ""), "offer": "reconnect_calendar"},
            "message": str(line)}


def patch_google(m: dict, status: dict | None = None) -> bool:
    """Mirror a LOCAL edit onto the Google event this meeting already came from or was already pushed to
    (`m['source'] == 'google'`, or our series' master). Mutates `m` in place with whatever Google echoes back. True
    when Google took it (or the row owes Google nothing). A refusal or a dropped connection leaves the local edit
    standing AND marks the row `patchPending`, so the next sync pass offers it again (`repush`) instead of letting the
    two calendars diverge in silence. An edit made in Google meanwhile arrives with that pass and wins: the outside
    change is the newer one. `status`, when given, is filled the way `commit_meeting` fills it (`{mirrored, reason}`,
    reason `refused: …` when Google answered, `error: …` when it did not), so the answer says it through
    `mirror_offer`; a first failure is kept when one answer carries two edits."""
    st = status if isinstance(status, dict) else {}
    st.setdefault("mirrored", True)
    if m.get("googleSeriesId") and m.get("source") != "google":
        return _settled(m, _patch_series(m) or _failed(st, "refused: the series was not updated"))
    if m.get("source") != "google":
        return True
    from .gcal import svc
    s = svc()
    if s is None:
        return _settled(m, _failed(st, "not_connected"))
    try:
        r = s.patch_event(m, m)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"agenda: patch of {m.get('title')!r} on Google failed: {e!r}")
        return _settled(m, _failed(st, f"error: {str(e)[:160]}"))
    if not r.get("ok"):
        if r.get("status") in _GONE:
            m.pop("patchPending", None)              # nothing left there to patch: the pull brings the deletion
            return False
        return _settled(m, _failed(st, reason_of(r)))
    folded = isinstance(m.get("googleDays"), list)  # the echo is the MASTER: its first day is not the fold's
    for k, v in r["meeting"].items():              # the echo carries `googlePopups`: what Google now rings
        if not (folded and k in ("date", "startTime", "endTime", "endDate", "allDay", "googleSeriesId", "googleOriginal")):
            m[k] = v
    _our_popup(m)
    return _settled(m, True)


def _our_popup(m: dict) -> None:
    """Remember the popup WE put on Google (`remindInGoogle`), so a notice he no longer asks for takes it back off."""
    from connectors.calendar.google_calendar import asked_minutes
    mins = asked_minutes(m)
    if mins is None:
        m.pop("remindInGoogle", None)
    else:
        m["remindInGoogle"] = mins


def reason_of(res: dict) -> str:
    """Why Google does not have a write, from the connector's answer: `refused: …` when Google ANSWERED (an HTTP
    status), `error: …` when it never did (no network). Only a refusal lengthens the wait (`hold(answered=)`)."""
    return f"{'refused' if (res or {}).get('status') else 'error'}: {str((res or {}).get('error') or '')[:160]}"


def _failed(st: dict, reason: str) -> bool:
    """Record why Google does not have the edit (the first reason wins) and answer False."""
    if st.get("mirrored") is not False:
        st.update(mirrored=False, reason=reason)
    return False


#: Google's answer for an event that is no longer there: an edit of it is owed to nobody, and offering it again
#: every pass would ask for ever. The next pull removes the row (`service.merge`), the outside change winning.
_GONE = (404, 410)


def _settled(m: dict, ok: bool) -> bool:
    """The row's mirror state after an edit: pending until Google took it."""
    if ok:
        m.pop("patchPending", None)
    else:
        m["patchPending"] = True
    return ok


def series_event(m: dict) -> dict:
    """Creation and edits send the same recurrence rule, including days moved out of the series."""
    from . import recur
    return {**m, "rrule": recur.to_rrule(m["repeat"]), "exdates": list(m["repeat"].get("skip") or [])}


def _patch_series(m: dict) -> bool:
    """V2-770 — mirror an edit of OUR series onto its one Google master: the rule, the days it skips (EXDATE),
    title, hours, details. The echo is NOT folded back — Google answers with the master's first instance,
    and our row is the series. The local edit stands either way; True when Google took it."""
    from .gcal import svc
    s = svc()
    if s is None or not isinstance(m.get("repeat"), dict):
        return s is not None
    try:
        r = s.patch_event({**m, "googleId": m["googleSeriesId"]}, series_event(m))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"agenda: patch of the series {m.get('title')!r} on Google failed: {e!r}")
        return False
    if (r or {}).get("ok"):                        # only the popups of the echo: the master's alarms ring every day
        m["googlePopups"] = list(((r.get("meeting") or {}).get("googlePopups")) or [])
        _our_popup(m)
    return bool((r or {}).get("ok"))
