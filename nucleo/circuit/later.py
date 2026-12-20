"""nucleo/circuit/later.py — a task with a TIME: the acts it holds run then, approved now (V2-953 #6); and every timed
row of the engine, of one type (INI-090 S1: `does` say | act | goal, `mode` scheduled | recurring — `later_rows.py`).

A scheduled task is the same task row as any other: `mode=scheduled`, `due_at`, the act it holds on its artefact (as a
question holds the act it asks about), and its clock — ONE keyed scheduler job derived from the row. Whatever the act is
(a message, a mail, a file, an agenda change), no widget and no connector knows about time: «later» is only the row's.

  · the SEAM (`parks`): where an act is cleared to run — it crossed the exit door with no question, or with his yes —
    a call that carries `run_at` (an envelope key of `widget_data`, never inside the card's payload) is parked instead
    of run. Every precondition is resolved by then: the words written, the recipient named, his yes given;
  · the PARK (`park`): one door writes the row, its held act and its clock in one step; a clock that cannot be written
    fails the row, never leaves it waiting for nothing;
  · the FIRE (`claim` / `fire`): the job's `cron.due` is claimed here through the router's claimants; the row is taken
    waiting → running ONCE (a second `cron.due` or the boot pass finds it taken) and its act crosses the same door his
    yes uses (`_run_retained`), under a record built from the row — the exit door is never skipped;
  · NEEDS YOU: an act that would not run as he approved it (refused, recounted, a lane held, too late) is NOT run and
    asks nothing that can expire: the row waits for his answer with the reason, outside every ask-window sweep (its
    mode is not `now`), and one notice says what was not done and why; his later yes runs it through the normal door;
  · the RECONCILE (`reconcile`, at boot): the row is the registry — a waiting row without its clock gets it again, a
    clock without a live row is dropped, a row a crash left running is never run again: it needs him.
"""
from __future__ import annotations

import time

from loguru import logger

from nucleo import runtime_ids as _ids
ID_PREFIXES = {"sch": "a timed row", "later-": "legacy: a timed row, before the standard"}

#: The envelope key a `widget_data` call carries when he wants it LATER: an ISO local date-time («2026-11-29 10:12»)
#: or the scheduler's relative form («30m», «2h»). Read here and nowhere else; the card never sees it.
RUN_AT = "run_at"
#: Beside `run_at`: what a ONE-SHOT does when the agent was off at its time — `ask` | `run` | `drop`. Its values, default
#: and meaning are declared once, beside `run_at` in the `widget_action` act (`conversation_host/declared.json`).
IF_LATE = "if_late"
#: What his yes to a missed `goal` row runs: its fire, through the on-time door (`later_goal.goal_on_his_yes`). Only a
#: question retains it — no worker can call it (`worker_policy._KNOWN_ACTS` does not name it).
GOAL_RUN = "later_goal"
#: The artefact slot that holds a scheduled row's act and what approved it.
SLOT = "later"
#: The scheduler origin of a scheduled task's clock: never mirrored as a reminder, never a notice of its own.
ORIGIN = "task"
#: What a parked row waits for (`waits.py`): its time.
TIME = "time"
#: The row ids this door wrote before the identity standard (§20.7); a new row is `sch_…` (`new_uid`), both are its.
PREFIX = "later-"


def new_uid() -> str:
    """A timed row's id: its ONE mint (§20.7)."""
    return _ids.new_id("sch")


def is_timed(uid) -> bool:
    """Is this row id one of this door's, in either form (what the ending's follower and the board recognise)?"""
    return str(uid or "").startswith(PREFIX) or _ids.kind_of(uid) == "sch"
#: The furthest ahead a task may be parked: an order parked for months is a forgotten order.
MAX_AHEAD_S = 30 * 86400
#: Past its time by more than this, a held act no longer runs by itself: an engine that slept through it (a Machine
#: that never woke) would deliver «see you at 10» at noon. It needs him instead, saying how late it is.
LATE_S = 3600.0
#: Who approved the EXACT call a row holds: his yes to its question (`asked`), or his own tap on the card that made it
#: (`hand`, written only by the widget action door, `widgets/server_api.widget_action`). Anything else (`pass`) was
#: cleared with no word of his, so a question the door asks at its time is one he never answered.
APPROVED = frozenset({"asked", "hand"})
#: A `run_at` this close to the present is «now»; one further in the past is refused, never run at once: the model
#: writing today's date for «tomorrow at 10» would otherwise send an irreversible act the moment it is asked.
NOW_S = 60.0


def _ts():
    return __import__("nucleo.circuit.ledger", fromlist=["x"]).store()


def _say():
    from i18n import langs
    return langs.current_language()


def when(payload: dict | None, now: float | None = None) -> tuple[float, str, str]:
    """`(epoch, display, "")` for a call asked for later, `(0.0, "", "")` for now (no `run_at`, or within `NOW_S`),
    `(0.0, "", error)` when its time cannot be read, has passed or is too far. Read as data: the model turns his words
    into `run_at`; nothing here reads words. `display` is the ONE absolute instant the row, clock and question carry."""
    raw = str((payload or {}).get(RUN_AT) or "").strip()
    if not raw:
        return 0.0, "", ""
    now = time.time() if now is None else now
    try:
        at = _instant(raw)                 # a time with its offset (a browser elsewhere): that instant, exactly
    except ValueError:
        return 0.0, "", "bad_time"
    if at is None:
        from nucleo.pulse import scheduler
        sch = scheduler.parse_schedule(raw.replace("T", " ") if raw[:4].isdigit() else raw, now=now)
        if not sch or sch.get("type") != "once" or not isinstance(sch.get("next_run"), (int, float)):
            return 0.0, "", "bad_time"
        at = float(sch["next_run"])
    if at < now - NOW_S:
        return 0.0, "", "past"
    if at <= now + NOW_S:
        return 0.0, "", ""                  # a time already here is «now»
    if at - now > MAX_AHEAD_S:
        return 0.0, "", "too_far"
    return at, time.strftime("%Y-%m-%d %H:%M", time.localtime(at)), ""


def _instant(raw: str) -> float | None:
    """The epoch of an ISO date-time that names its own offset («2026-11-29T09:00+01:00»); None for any other form
    (a local time, «30m»), which the scheduler reads in this engine's zone. A malformed one raises ValueError."""
    from datetime import datetime
    if not (raw[:4].isdigit() and (raw.endswith("Z") or (len(raw) > 6 and raw[-6] in "+-" and raw[-3] == ":"))):
        return None
    return datetime.fromisoformat(raw).timestamp()


def _refused(raw, bad: str) -> dict:
    """The model reads `error`; he reads `message`, in his language (a tap on «Programar» shows it under his text)."""
    return {"ok": False, "outcome": "not_run",
            "error": f"`{RUN_AT}` «{raw}» is not a time I can keep ({bad}): an ISO local date-time ahead («2026-11-29 10:12») "
                                  "or «30m» / «2h», within 30 days — call again with one. Nothing was done.", "message": str(getattr(_say(), f"later_refused_{bad}", "") or "")}


def if_late(value) -> str:
    """The one reader of `if_late`: a declared value, else the declared default."""
    from nucleo.conversation_host.declared import declared
    spec = declared()["acts"]["widget_action"]["schema"]["properties"][IF_LATE]
    return str(value) if str(value or "") in spec["enum"] else str(spec["default"])


def missed(uid: str, row: dict, art: dict, late: float) -> dict | None:
    """A one-shot the agent reached `late` seconds after its time, by its `if_late` (T-later-if-late): `run` → None,
    it runs as on time; `drop` → not run, `cancelled` with why `missed`, told once; `ask` → an act or a goal is not run
    and the row needs him, saying how late; a `say` row's sentence is told saying how late (None: nothing to ask)."""
    from nucleo.circuit import later_fire
    how = if_late(art.get(IF_LATE))
    if how == "run" or (how == "ask" and art.get("does") == "say"):
        return None
    if how == "ask":
        return later_fire.needs_you(uid, row, art, _say().later_why_late.format(minutes=round(late / 60)))
    from nucleo import circuit
    from nucleo.pulse import scheduler
    circuit.settle(row=uid, state="cancelled", why="missed", outcome=str(row.get("title") or ""))
    if (job := later_fire._job_of(row)) and scheduler.is_pending(job):
        scheduler.cancel(job, key=f"{ORIGIN}:{uid}")
    later_fire._push(uid, _say().later_missed.format(what=str(row.get("title") or ""), when=str(art.get("display") or "")))
    _event("⌛ a scheduled task was missed", str(row.get("title") or ""), uid, late=int(late), if_late=how)
    return {"ok": False, "error": "missed", "task": uid}


def lift(action: str, payload: dict | None) -> tuple[dict | None, dict | None]:
    """`(call, refusal)` — the call's time read ONCE, before any door: a `run_at` written inside the card's payload (the
    widget CLI's `@msg.json`) moves to the envelope, so no card sees a time it does not declare; a relative one («30m»)
    becomes its one absolute instant, which the question, the park and the clock all carry; a time that cannot be kept
    (unreadable, past, too far) refuses the call here — it never runs now."""
    p = payload if isinstance(payload, dict) else None
    inner = (p or {}).get("payload")
    if action == "widget_data" and isinstance(inner, dict) and RUN_AT in inner:
        p = {**p, "payload": {k: v for k, v in inner.items() if k not in (RUN_AT, IF_LATE)}, RUN_AT: p.get(RUN_AT) or inner[RUN_AT],
             **({IF_LATE: p.get(IF_LATE) or inner[IF_LATE]} if IF_LATE in inner else {})}
    if not p or RUN_AT not in p:
        return payload, None
    at, display, bad = when(p)
    if bad:
        return p, _refused(p[RUN_AT], bad)
    return ({**p, RUN_AT: display} if at else {k: v for k, v in p.items() if k != RUN_AT}), None


def timed(inner: dict, call: dict) -> dict:
    """The card's payload with the call's `run_at` beside it — what an act's QUESTION reads, never what the card runs."""
    return {**inner, RUN_AT: call[RUN_AT]} if RUN_AT in (call or {}) else inner


def said(payload: dict | None, now: float | None = None) -> str:
    """When a call asked for later runs, in his language — « mañana a las 10:12», « el jueves 4 a las 10:12» (the pack's
    `send_when` / `send_when_date` and its day words); "" for a call that runs now."""
    at, _d, _bad = when(payload, now)
    if not at:
        return ""
    from datetime import datetime
    L, now = _say(), time.time() if now is None else now
    d = datetime.fromtimestamp(at)
    n = (d.date() - datetime.fromtimestamp(now).date()).days
    if n < 3:
        return str(L.send_when or "").format(day=(L.day_today, L.day_tomorrow, L.day_after_tomorrow)[n], hm=d.strftime("%H:%M"))
    wd = tuple(L.weekdays or ())
    return str(L.send_when_date or "").format(date=f"{wd[d.weekday()]} {d.day}" if len(wd) == 7 else d.strftime("%d/%m"), hm=d.strftime("%H:%M"))


def changed(entry: dict, ex, payload: dict) -> str:
    """At a task's time: "" when the door would run what he approved at park, else why not (it needs him). Approved
    with no question and the door asks now → he never said yes to this; approved by his yes and the call the door
    yields now differs from the one he said yes to → not what he approved. A call that is no task for later: ""."""
    held = (entry or {}).get(SLOT)
    if not isinstance(held, dict):
        return ""
    if getattr(ex, "question", "") and held.get("approved") not in APPROVED:
        return _say().later_why_unasked
    return "" if _without_lane(payload) == _without_lane(held.get("payload")) else _say().later_why_changed


def parks(rec, action: str, payload: dict | None, *, verdict: str = "pass", origin=None) -> tuple[dict | None, dict]:
    """THE seam (V2-953 #6): `(result, payload)` — `result` is the park (or its refusal) when the call carries a
    `run_at` ahead, else None and the call runs now; `payload` is the call without `run_at`, as it runs."""
    p = dict(payload or {})
    if RUN_AT not in p:
        return None, p
    raw, late = p.pop(RUN_AT), p.pop(IF_LATE, "")
    at, display, bad = when({RUN_AT: raw})
    if bad:
        return _refused(raw, bad), p                   # read again at his yes: a time that passed meanwhile refuses
    if not at:
        return None, p
    return park(rec, action, p, at, display, verdict=verdict, late=late, origin=origin), p


def park(rec, action: str, payload: dict, at: float, display: str, *, verdict: str = "pass", late: str = "", origin=None) -> dict:
    """The one door that parks: the row, its held act and its clock, in one step."""
    from nucleo import circuit
    from nucleo.circuit import waits
    from nucleo.pulse import scheduler
    ts, now = _ts(), time.time()
    parent = str(getattr(rec, "uid", "") or "")
    if (same := _parked_already(parent, action, payload, at, late)) is not None:     # his yes said twice: ONE task
        return {"ok": True, "scheduled": True, "existed": True, "result": {"task": same, "when": display, "at": int(at)},
                "say": _say().later_parked.format(what=str((_ts().task_get(same) or {}).get("title") or action), when=said({RUN_AT: display}).strip() or display)}
    prow = (ts.task_get(parent) or {}) if parent else {}
    title = str(getattr(rec, "title", "") or prow.get("title") or getattr(rec, "goal", "") or _named(action, payload))[:120]
    uid = new_uid()
    waits.parked(uid, {"type": "once", "display": display, "next_run": int(at)}, now, title=title, goal=str(getattr(rec, "goal", "") or prow.get("goal") or title), due_at=int(at),
                 kind=str(getattr(rec, "kind", "") or "generic"), origin=ORIGIN, surface=str(getattr(rec, "surface", "") or ""), parent_id=parent, trace_id=str(getattr(rec, "trace_id", "") or ""))
    ts.artifact_put(uid, SLOT, {"does": "act", "retained": {"action": action, "payload": payload}, "at": at,
                                "display": display, "from": parent, "approved": verdict, "parked_at": now,
                                IF_LATE: if_late(late), **({"origin_review": origin} if origin else {})})
    ts.numbered_at_birth(uid)                      # its #n: OPEN lists it, `stop_task #n` stops it
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
    job = scheduler.once("", stamp, name=title, key=f"{ORIGIN}:{uid}", origin=ORIGIN)
    if not (job or {}).get("ok"):
        circuit.settle(row=uid, state="failed", why="clock_not_written", outcome=str((job or {}).get("error") or ""))
        if (job or {}).get("ok") is not False:
            return {"ok": False, "outcome": "unknown", "error": "I could not verify whether the clock was written."}
        return {"ok": False, "outcome": "not_run",
                "error": "I could not keep it for later (its clock was not written): nothing is scheduled."}
    waits.parked(uid, {"type": "once", "display": display, "next_run": int(at), "job": int(job["id"])})
    _event("⏰ a task is kept for later", f"{title} — {display}", uid, job=job["id"], at=int(at), parent=parent)
    tell_card(action, payload)
    return {"ok": True, "scheduled": True, "result": {"task": uid, "when": display, "at": int(at), IF_LATE: if_late(late)}, "say": _say().later_parked.format(what=title, when=said({RUN_AT: display}).strip() or display)}


def _without_lane(payload) -> dict:
    """The call as he approved it, without the lane the exit door stamps (`connectors.exit.by`): who asked for the exit
    is no part of WHAT leaves."""
    p = dict(payload or {})
    inner = p.get("payload")
    if isinstance(inner, dict):
        p["payload"] = {k: v for k, v in inner.items() if not str(k).startswith("_")}
    return p


def _parked_already(parent: str, action: str, payload: dict, at: float, late="") -> str | None:
    """Only this parent can reuse its own held act at this instant, under the same late policy."""
    held = ({"action": action, "payload": _without_lane(payload)}, int(at) // 60)
    for r in __import__("nucleo.circuit.later_fire", fromlist=["x"])._rows():
        art = _ts().artifact_get(str(r["id"]), SLOT) or {}
        if art.get("from") != parent or if_late(art.get(IF_LATE)) != if_late(late):
            continue
        ret = art.get("retained") or {}
        if ({"action": ret.get("action"), "payload": _without_lane(ret.get("payload"))}, int(art.get("at") or 0) // 60) == held:
            return str(r["id"])
    return None


def parked_by(uid: str, since: float = 0.0, does: tuple = ("act",)) -> bool:
    """Did THIS run of task `uid` (started at `since`) leave a timed row of these `does`? A held ACT is its delivery
    and its verdict. A reminder (`say`/`goal`) is one more delivery (`does` all three: never «nothing delivered»), never
    its verdict: the errand is still judged by its end state. A row of an earlier run is not this run's work."""
    try:
        return bool(uid) and any(str(r.get("parent_id") or "") == uid and float(r.get("created_at") or 0) >= since - 1
                                 and (_ts().artifact_get(str(r["id"]), SLOT) or {}).get("does", "act") in does
                                 for r in __import__("nucleo.circuit.later_fire", fromlist=["x"])._rows(("waiting", "running")))
    except Exception as e:  # noqa: BLE001 — unreadable: the task is judged by its own end state, as before
        logger.debug(f"later: parked_by({uid}) unreadable ({e!r})")
        return False


def reminded(rec) -> bool:
    """Did this run of the errand set a reminder (`say`/`goal`)? One more delivery: never «nothing delivered»."""
    return parked_by(str(getattr(rec, "uid", "") or ""), float(getattr(rec, "started", 0) or 0), ("say", "goal"))


def _event(label: str, text: str, uid: str, **extra) -> None:
    try:
        from voice.observer import emit
        emit("task", label, text=text[:200], role="system", extra={"id": uid, "cat": "later", **extra})
    except Exception as e:  # noqa: BLE001 — the row is the truth; its event only reports it
        logger.debug(f"later: event not emitted ({e!r})")


from nucleo.circuit.later_card import _named, card_of, of_card, tell_card  # noqa: E402,F401 — a card's own tasks
from nucleo.circuit.later_fire import (  # noqa: E402,F401 — moved by concern: the time, the needs-you, the registry
    _job_of, _rows, claim, fire, job_moved, needs_you, on_claimed, on_ended, reconcile, record, rest, subscribe)
from nucleo.circuit.later_rows import (  # noqa: E402,F401 — one row type: what it does, when, how long; stop, change
    DOES, change, facts, lifetime, line, live, mine, receipt, schedule, stop)
