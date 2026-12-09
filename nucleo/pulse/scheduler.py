"""nucleo/pulse/scheduler.py — the brain v2's OWN cron (V2-005 · T71).

Scheduled tasks are persisted in `memory.journal` and fired by the orchestrator loop (`nucleo/pulse/loop.py`,
~1 Hz), in our own process. `schedule` formats (language-agnostic parser):
  - **one-time, relative**: `"30m"`, `"2h"`, `"1d"`, `"45s"` (also `"en 30m"`, `"in 2h"`, `"+1h"`).
  - **one-time, ABSOLUTE DATE** (V2-121): `"2026-08-19 09:00"` / `"2026-08-19T09:00"` / `"2026-08-19"` (→ 09:00).
    Without it «recuérdamelo el miércoles» could only be a recurring cron or a fragile `2d`.
  - **recurring by interval**: `"every 30m"`, `"cada 2h"`.
  - **cron 5-campos**: `"0 9 * * *"` (min hora dom mes dow; soporta `* , - /`).

A fired task delivers its `prompt` through the proactive rails (voice + UI); no agent runs per task.
This module is the public face and owns the state; parsing, spoken dates and loose-notice dedupe live in
`scheduler_cron`, `scheduler_when` and `scheduler_notices`, re-exported at the bottom.
"""
from __future__ import annotations

import re
import time

from memory import journal as _journal
from nucleo import consequence as _consequence

_KIND = "scheduled"

# Time units → seconds (language-agnostic parser).
_UNIT_S = {"s": 1, "sec": 1, "m": 60, "min": 60, "h": 3600, "hr": 3600, "d": 86400, "day": 86400}

_RE_EVERY = re.compile(r"^(?:every|cada)\s+(\d+)\s*(s|sec|m|min|h|hr|d|day)s?$", re.I)
_RE_ONCE = re.compile(r"^(?:in\s+|en\s+|\+)?(\d+)\s*(s|sec|m|min|h|hr|d|day)s?$", re.I)
# ABSOLUTE date (V2-121): ISO ONLY — the prompt already lists today's/tomorrow's dates in ISO, and an ambiguous
# local format (19/08 vs 08/19) is rejected on purpose.
_RE_ABS = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{1,2}):(\d{2}))?$")
_DEFAULT_HOUR = 9          # a day without a time rings in the morning

# Spoken-date tables for `scheduler_when.parse_when` (the backstop's resolver, V2-146).
_WEEKDAYS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6,
             "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
# «mañana» as the NOUN *morning* — see `parse_when`. Always determined; the adverb *tomorrow* never is.
_RE_MORNING_NOUN = re.compile(r"\b(?:por\s+la|de\s+la|a\s+la|en\s+la|la|una|media|esta|toda\s+la)\s+manana\b", re.I)
_RE_AT_HOUR = re.compile(r"\ba\s+las?\s+(\d{1,2})(?::(\d{2}))?\b|\bat\s+(\d{1,2})(?::(\d{2}))?\b", re.I)
_RE_DAY_OF_MONTH = re.compile(r"\bel\s+d[ií]a\s+(\d{1,2})\b|\bon\s+the\s+(\d{1,2})(?:st|nd|rd|th)?\b", re.I)
_MONTHS = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
           "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
           "january": 1, "february": 2, "march": 3, "april": 4, "june": 6, "july": 7, "august": 8,
           "september": 9, "october": 10, "november": 11, "december": 12,
           "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10,
           "nov": 11, "dec": 12}
_M = "|".join(sorted(_MONTHS, key=len, reverse=True))
_RE_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})\s+(?:de\s+)?({_M})\b\.?(?:,?\s+(?:de\s+|del\s+)?(\d{{4}}))?")
_RE_MONTH_DAY = re.compile(rf"\b({_M})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?")

_FIELD_BOUNDS = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 6)]  # 5-field cron; dow: 0=Sunday


# ── CRUD for scheduled tasks (backed by memory.journal) ───────────────────────────────────────────
@_consequence.door("cron.create", neutral=lambda prompt="", schedule="", *_a, **_k: {
    "ok": True, "id": None, "schedule": None, "error": None, "display": schedule, "dry": True})
def create(prompt: str, schedule: str, name: str = "", repeat: str = "",
           now: float | None = None, origin: str = "cron") -> dict:
    """Schedule a task. Return {'ok':bool,'id':int|None,'schedule':dict|None,'error':str|None,'display':str}.

    `origin` says WHO asked for the clock (V2-728): an appointment's own notice (`origin="agenda"`) is not
    painted back as a system task; everything else is `cron` («avísame cada lunes»).
    """
    now = time.time() if now is None else now
    # `repeat` inherited from the old cron brief: if provided, force interval recurrence.
    spec = schedule
    if repeat and not _RE_EVERY.match((schedule or "").strip()):
        spec = f"every {repeat}"
    sch = parse_schedule(spec, now=now)
    if sch is None:
        return {"ok": False, "id": None, "schedule": None,
                "error": f"schedule no reconocido: {schedule!r}", "display": ""}
    title = (name or prompt or "recordatorio").strip()[:120]
    detail = {"kind": _KIND, "schedule": sch, "prompt": (prompt or "").strip(),
              "name": (name or "").strip(), "fire_count": 0,
              "origin": (origin or "cron").strip().lower() or "cron"}
    jid = _journal.add(title, status="pending", detail=detail)
    _board(jid)
    return {"ok": True, "id": jid, "schedule": sch, "error": None, "display": sch.get("display", ""),
            "label": label_of(title)}       # V2-883: the reference the job is addressed by from now on


def once(prompt: str, schedule: str, name: str = "", *, key: str, origin: str = "cron", repeat: str = "") -> dict:
    """THE door for a notice (V2-953): `key` is the caller's name for what it schedules (`key_for`). A live job with
    that key at that instant IS this notice — it answers (`existed`) and no second one is made; else `create`."""
    disp = (parse_schedule(schedule) or {}).get("display") or ""
    if (live := _keyed(key, disp, origin)) is not None:
        return {"ok": True, "id": live["id"], "display": disp, "existed": True, "error": None,
                "label": label_of(live.get("name") or name)}
    r = create(prompt, schedule, name=name, **({"repeat": repeat} if repeat else {}),
               **({"origin": origin} if origin != "cron" else {}))
    try:
        if (r or {}).get("ok") and (e := _journal.get(int(r["id"]))):
            _journal.update(e["id"], status=e.get("status") or "pending", detail={**(e.get("detail") or {}), "key": key})
    except Exception as ex:  # noqa: BLE001 — a stand-in journal or id: the job stands, unkeyed (its name keys it)
        __import__("logging").getLogger("zaelar.scheduler").debug(f"scheduler: key not stamped: {ex!r}")
    return r


def key_for(what: str) -> str:
    """The key of a notice that says `what`: its words, folded — the same thing asked again is the same key."""
    return "notice:" + " ".join(str(what or "").casefold().split())


def _keyed(key: str, display: str, origin: str = "cron") -> dict | None:
    """The live job `key` names at `display`, among the jobs of the SAME writer (`origin`): an appointment's notice and
    a reminder he asked for apart never share one job, so cancelling one never takes the other. A job written before
    keys existed answers by its name's key."""
    return next((j for j in list_jobs(active_only=True) if display and str(j.get("schedule") or "") == display
                 and str(j.get("origin") or "cron") == origin
                 and (j.get("key") or key_for(j.get("name"))) == key), None)


def _scheduled(entries: list[dict]) -> list[dict]:
    return [e for e in entries if (e.get("detail") or {}).get("kind") == _KIND]


def pending_carrying(key: str) -> list[dict]:
    """Pending scheduled jobs whose detail carries `key`, raw — for the module that put it there, so the journal
    stays behind this file instead of being read from a third place."""
    return [e for e in _scheduled(_journal.list_entries(status="pending")) if (e.get("detail") or {}).get(key)]


def annotate(jid, **fields) -> None:
    """Merge `fields` into a scheduled job's detail (what a caller needs back when it fires)."""
    entry = _journal.get(int(jid)) or {}
    _journal.update(int(jid), detail={**(entry.get("detail") or {}), **fields})


# ── the operator's BOARD (V2-728) ─────────────────────────────────────────────────────────────────────────
# A scheduled job is a commission with a clock on it: `nucleo/circuit/ledger.py` owns the translation, this
# file owns WHEN. One function for every mutation point, so no writer can forget it.
#: Who owns a job's clock besides the scheduler (INI-090 S1): `"module:fn"` of an owner whose `ORIGIN` names its jobs.
#: Every move of one of them — cancelled by ANY door (`cancel`, `/api/cron/remove`, `unschedule`), rung, closed — is
#: told to its owner, whose row follows its clock (never a row alive with none, which boot would ring again).
CLOCK_OWNERS = ("nucleo.circuit.later:job_moved",)


def _board(jid) -> None:
    try:
        from nucleo.circuit import ledger as _tasks
        entry = _journal.get(int(jid))
        if entry and (owner := _owner_of(entry)):
            owner(entry)                 # the owner's row follows its clock: never mirrored as a reminder
        elif entry:
            _tasks.scheduled_mirrored(entry)
    except Exception:  # noqa: BLE001 — a board that failed to update must never lose the reminder
        pass
    try:
        from nucleo.pulse import wake        # V2-796 — the next due instant may have moved: report it (debounced)
        wake.note_changed()
    except Exception as e:  # noqa: BLE001 — the reminder is stored; only the wake report may lag a pulse
        __import__("logging").getLogger("zaelar.scheduler").debug(f"scheduler: wake note failed: {e!r}")


def next_due() -> float | None:
    """The earliest `next_run` among pending jobs, or None (V2-796: what a stopped machine must wake up for)."""
    best = None
    for e in _scheduled(_journal.list_entries(status="pending")):
        nr = (e["detail"].get("schedule") or {}).get("next_run")
        if isinstance(nr, (int, float)) and (best is None or nr < best):
            best = float(nr)
    return best


def reconcile_board() -> int:
    """Put every PENDING job on the board. Returns how many, so it can be counted rather than assumed.

    Called once at startup: jobs older than the board, and the self-heal for any write whose mirror failed
    (which is why the mirror may fail soft).
    """
    n = 0
    try:
        for e in _scheduled(_journal.list_entries(status="pending")):
            _board(e["id"])
            n += 1
    except Exception:  # noqa: BLE001
        return n
    return n


def list_jobs(active_only: bool = True) -> list[dict]:
    """Scheduled tasks in a user-friendly view (for the brain brief / verification)."""
    entries = _journal.list_entries(status="pending" if active_only else None)
    out = []
    for e in _scheduled(entries):
        d = e["detail"]
        sch = d.get("schedule") or {}
        out.append({
            "id": e["id"], "name": d.get("name") or e["title"], "prompt": d.get("prompt") or "",
            "schedule": sch.get("display") or "", "type": sch.get("type"),
            "next_run": sch.get("next_run"), "status": e["status"], "fire_count": d.get("fire_count", 0),
            **({"key": d["key"]} if d.get("key") else {}), "origin": d.get("origin") or "cron",
        })
    return out


def for_brain() -> str:
    """Startup brief for the brain: active scheduled tasks, or "" so an empty list adds no prompt noise."""
    jobs = list_jobs(active_only=True)
    if not jobs:
        return ""
    lines = ["[SCHEDULED TASKS — your own reminders/proactive jobs; mention only if relevant]"]
    for j in jobs[:12]:
        when = j.get("schedule") or "?"
        what = (j.get("name") or j.get("prompt") or "recordatorio").strip()
        lines.append(f"  · {what} — {when}")
    return "\n".join(lines)


def due(now: float | None = None) -> list[dict]:
    """OVERDUE scheduled tasks (pending, next_run <= now). Return the journal entries (with detail)."""
    now = time.time() if now is None else now
    out = []
    for e in _scheduled(_journal.list_entries(status="pending")):
        nr = (e["detail"].get("schedule") or {}).get("next_run")
        if isinstance(nr, (int, float)) and nr <= now:
            out.append(e)
    return out


#: What an ORIGIN does once one of its one-time jobs has rung and been delivered (V2-872 F2): `origin → "module:fn"`,
#: run by the pulse right after the delivery (`loop._after_rung`). An appointment series keeps ONE notice in the
#: scheduler — the next — so the one that just rang must hand over to the one after BEFORE the engine may sleep: the
#: agenda's own tick may never run in an engine woken only for that notice.
AFTER_RUNG = {"agenda": "widgets.agenda.data:roll_notices"}
_rung: set[str] = set()


def take_rung() -> set[str]:
    """The origins whose one-time jobs closed since the last call — taken once."""
    out = set(_rung)
    _rung.clear()
    return out


def is_pending(jid) -> bool | None:
    """Is the job still waiting to ring? None when the id is not one of the scheduler's (unknown: leave it be)."""
    try:
        entry = _journal.get(int(jid))
    except (TypeError, ValueError):
        return None
    return bool(entry) and entry.get("status") == "pending"


def mark_fired(entry: dict, now: float | None = None) -> dict | None:
    """Mark a task as triggered. One-time → status='done'. Recurring → recalculate next_run (remains pending).
    Return the new schedule (or None if it closed)."""
    now = time.time() if now is None else now
    d = dict(entry["detail"])
    sch = d.get("schedule") or {}
    d["fire_count"] = int(d.get("fire_count", 0)) + 1
    d["last_fired"] = int(now)
    nxt = _advance(sch, now)
    if nxt is None:
        d["schedule"] = sch
        _journal.update(entry["id"], status="done", detail=d)
        _board(entry["id"])
        if d.get("origin") in AFTER_RUNG:
            _rung.add(str(d["origin"]))
        return None
    d["schedule"] = nxt
    _journal.update(entry["id"], status="pending", detail=d)
    _board(entry["id"])
    return nxt


@_consequence.door("cron.cancel", neutral=True)
def cancel(ref: str) -> bool:
    """Cancel a task by its numeric id or exact name. True only when a job it targeted is no longer pending (V2-883: a
    miss is never answered as a cancel). A spoken label is resolved BEFORE this door, by `unschedule` — never here,
    where a stale id must hit nothing rather than whatever reads closest."""
    ref = (ref or "").strip()
    if not ref:
        return False
    targeted = []
    for e in _scheduled(_journal.list_entries(status="pending")):
        d = e["detail"]
        if str(e["id"]) == ref or (d.get("name") or "").strip().lower() == ref.lower() \
                or (e.get("title") or "").strip().lower() == ref.lower():
            targeted.append(e)
    for e in targeted:
        _journal.update(e["id"], status="done", detail=e["detail"])
        _board(e["id"])
    return any(is_pending(e["id"]) is False for e in targeted)


from nucleo.pulse.scheduler_cron import (  # noqa: E402,F401 — moved by concern (refactor2710-10b)
    _advance, _cron_fields, _parse_field, next_cron, parse_schedule)
from nucleo.pulse.scheduler_notices import (  # noqa: E402,F401 — moved by concern (refactor2710-10b)
    _refresh_loose_notice, create_unless_ringing, supersede_loose_notices)
from nucleo.pulse.scheduler_when import (  # noqa: E402,F401 — moved by concern (refactor2710-10b)
    _day_and_month, _strip_accents_sched, dated_mentions, parse_when)
from nucleo.pulse.scheduler_refs import (  # noqa: E402,F401 — a job as an object: its reader and door (V2-883)
    FIELD, LABEL_CHARS, TURN_ACTS, _lang_line, _owner_of, find, label_of, ref_index, unschedule)
