"""Worker endings, pauses and recent session snapshots."""
from __future__ import annotations

import time

LIVE_SESSION_STATES = frozenset({"queued", "running"})
# A relay ends the session while the task continues.
ENDED_SESSION_STATES = frozenset({"done", "error", "cancelled", "relevada"})
# Only an operator cancellation ends the task. Host stops preserve the worker checkpoint.
OPERATOR, SHUTDOWN = "operator", "shutdown"
PAUSED = "paused"      # his explicit pause waits for him (V2-941 Q5)
PRIORITY = "priority"  # the owner saved a step and returns to the queue
NOT_HIS_CANCEL = frozenset({SHUTDOWN, PAUSED, PRIORITY})


def paused(row: dict | None) -> bool:
    """A manual pause waits for explicit resume without opening a question."""
    from nucleo.circuit.waits import USER_ANSWER
    return bool(row) and row.get("state") == "waiting" and row.get("waiting_for") == USER_ANSWER \
        and not row.get("ask_id") and not row.get("ask")


def _intents(rows):
    return next((r["intents"] for r in reversed(rows) if "intents" in r and r.get("source") == "operator"), {})


def reviewed_stop(rec):
    """Only a current operator stop of the whole assignment can withdraw it. An effect in flight owns its result."""
    from nucleo.circuit import ledger
    from nucleo.request import send_receipt
    from nucleo.workers import exit_claim, task_record
    uid = getattr(rec, "uid", "")
    if not uid or send_receipt.owns_the_verdict(uid):
        return False
    store = ledger.store()
    for attempt in range(2):
        try:
            if _intents(store.artifact_read(uid, task_record.SAID_SLOT) or []).get("task", {}).get("decision") != "stop":
                return False
            with store.artifact_edit(uid, task_record.SAID_SLOT, exit_claim.SLOT) as (row, slots):
                rows = slots.get(task_record.SAID_SLOT, [])
                return (row.get("state") == "running" and row.get("owner") == "worker"
                        and (not row.get("session_id") or row["session_id"] == getattr(rec, "native_sid", ""))
                        and _intents(rows).get("task", {}).get("decision") == "stop"
                        and not any(e.get("state") != "reserved" for e in slots.get(exit_claim.SLOT, {}).values()))
        except Exception:
            if attempt:
                rec.parked = True
                raise


def pause_evidence(row, *, resume=False):
    """Match the current projection atomically with the queue move. Keep the decision history and act holds."""
    from copy import deepcopy
    from nucleo.circuit import ledger
    from nucleo.workers import task_record
    rows = ledger.store().artifact_read(row["id"], task_record.SAID_SLOT) or []
    updated = deepcopy(rows) if resume else rows
    intents = _intents(updated)
    if intents.get("task", {}).get("decision") != "wait":
        return {}
    if resume:
        del intents["task"]
    return {"_artifact": (task_record.SAID_SLOT, rows, updated, row)}


def park_reviewed(rec):
    """At provider exit a task-wide pause takes precedence over recovery and goal verification."""
    from nucleo import queue
    from nucleo.circuit import ledger, waits
    uid = getattr(rec, "uid", "")
    for attempt in range(2):
        try:
            row = ledger.store().task_get(uid, strict=True) if uid else None
            if not row or not row.get("owner") or row["state"] != queue.RUNNING:
                return False
            if row.get("session_id") and row["session_id"] != getattr(rec, "native_sid", ""):
                return False
            if not (guard := pause_evidence(row)):
                return False
            if queue.signal(uid, "wait", by="him", waiting_for=waits.USER_ANSWER,
                            deadline=int(time.time() + waits.answer_wait_s()), **guard):
                break
            raise RuntimeError("Could not checkpoint the reviewed task pause")
        except Exception as exc:
            from loguru import logger
            logger.warning(f"Worker pause check failed ({type(exc).__name__}), attempt {attempt + 1}")
            if attempt:
                rec.parked = True  # Leave recovery to the queue. An unreadable row cannot authorize a relay.
                raise
    rec.waiting_on, rec.parked = waits.USER_ANSWER, True
    ledger.kept_result(rec)
    return True


def his_cancel(reason: str) -> bool:
    """Is a stop for `reason` HIS cancellation (terminal)? Every reason is, except the declared host stops."""
    return str(reason or OPERATOR) not in NOT_HIS_CANCEL


def resumes_by_id(uid: str) -> bool:
    """Does row `uid` wait on its WORKER (a death or a host stop): the pulse resumes it by id. Unreadable → False."""
    if not uid:
        return False
    try:
        from nucleo.circuit import ledger
        row = ledger.store().task_get(str(uid)) or {}
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger("zaelar.workers").debug(f"resumes_by_id: row {uid} unreadable ({e!r})")
        return False
    return row.get("state") == "waiting" and row.get("waiting_for") == ledger.WORKER


JUST_ENDED_S = 300.0     # five minutes: how long the conversation lasts in which the operator still asks
# Delivered results remain available longer than a death or a stop.
DELIVERED_KEPT_S = 900.0


# Only listed outcomes can be reopened within the corresponding window.
DELIVERED = "delivered"
#: INI-083 N2 — UNFINISHED (verdict `unmet`) stays in OPEN a day, inside the 48 h its draft is kept (`workdir._TTL_S`).
UNFINISHED, UNFINISHED_KEPT_S = "unfinished", 86400.0
REOPEN_GRACE_S = {**dict.fromkeys(ENDED_SESSION_STATES, JUST_ENDED_S), DELIVERED: DELIVERED_KEPT_S,
                  UNFINISHED: UNFINISHED_KEPT_S}


def archived_end(row: dict) -> str:
    """How an archived queue row ended, in `REOPEN_GRACE_S`'s terms: failed with its end state unmet is `unfinished`."""
    from nucleo.circuit import ending
    state = str(row.get("state") or "")
    return UNFINISHED if state == "failed" and ending.of(str(row.get("id") or "")).get("verdict") == "unmet" else state


def end_of(row: dict) -> str:
    """A session that exited without a terminal state counts as an error."""
    status = str(row.get("status") or "")
    if status not in ENDED_SESSION_STATES:
        return "error"
    return DELIVERED if status == "done" and bool(row.get("ok")) else status


def _window(row: dict) -> float:
    return REOPEN_GRACE_S.get(end_of(row), 0.0)


_ENDED_SESSIONS: dict[str, dict] = {}

# The pool excludes sessions started before the current conversation, including late exits.
_POOL: dict = {"sid": "", "since": 0.0}


def _conversation() -> tuple[str, float]:
    """The current session's id and when it began (seconds), ("", 0.0) when there is none yet."""
    try:
        from observability import identity
        info = identity.session_info()
        return str(info.get("session_id") or ""), float(info.get("started_ms") or 0) / 1000.0
    except Exception:  # noqa: BLE001 — no identity: the pool keeps the engine's lifetime, as before
        return "", 0.0


def _bound() -> None:
    """Drop the pool when the conversation it belongs to has ended (a new session id)."""
    sid, began = _conversation()
    if sid and sid != _POOL["sid"]:
        if _POOL["sid"]:
            forget(since=began)
        _POOL["sid"] = sid


def forget(*, since: float | None = None) -> int:
    """A new conversation (begun at `since`, default now): every just-ended errand and fast-pass delivery leaves the
    pool, and one that started before it never enters it (its end lands after the clean). Returns how many left."""
    n = len(_ENDED_SESSIONS) + len(_LISTING_DELIVERIES)
    _ENDED_SESSIONS.clear()
    _LISTING_DELIVERIES.clear()
    _POOL["since"] = time.time() if since is None else float(since)
    return n


def _live_goals() -> set[str]:
    """Goals of the sessions that are RUNNING right now, normalised for comparison (V2-222)."""
    from nucleo import dispatch as _d   # the live registry stays with the dispatcher
    out = set()
    for r in list(_d._SESSIONS.values()):
        try:
            if str(getattr(r, "status", "") or "") in LIVE_SESSION_STATES:
                g = (getattr(r, "goal", "") or "").strip().lower()
                if g:
                    out.add(g)
        except Exception:  # noqa: BLE001
            continue
    return out


def _remember_ended(rec, resuming: bool = False) -> None:
    """Keep withdrawn goals out of automatic follow-ups and death notices."""
    if resuming or getattr(rec, "ending_why", "") in ("said_no", "stopped"):
        return
    from nucleo.workers import task_record   # the death's ONE notice: before the pool's fence, which only bounds
    task_record.tell_death(rec)              # the snapshot (an errand older than the conversation still died)
    _bound()
    if float(getattr(rec, "started", None) or _POOL["since"]) < _POOL["since"]:
        return          # V2-879 O2: born in a conversation that was cleaned — its end is not this one's to reopen
    try:
        from nucleo import surfaces
        from nucleo.sheets import sheet_of
        _ENDED_SESSIONS[str(rec.task_id)] = {
            "id": str(rec.task_id), "goal": (rec.goal or "").strip(), "status": str(rec.status or "done"),
            "title": str(getattr(rec, "title", "") or "").strip(),       # the name he hears it by (`errand_pool`)
            "ok": bool(rec.ok), "summary": (rec.result_summary or "").strip(), "at": time.time(),
            # A follow-up inherits only the sheet the worker actually used.
            "sheet": (sheet_of(rec) if surfaces.opens_sheet(getattr(rec, "surface", "")) else ""),
            # V2-224 — how many turns have already CARRIED this ending forward. See `mark_death_reported`.
            "told": 0,
            # What died and WHY, so the reply backstop can say it in plain words (`flash/death_line.py`).
            "kind": str(getattr(rec, "kind", "") or ""), "error_class": str(getattr(rec, "error_class", "") or "")}
        for k in [k for k, v in _ENDED_SESSIONS.items()
                  if time.time() - float(v.get("at") or 0) > _window(v)]:
            _ENDED_SESSIONS.pop(k, None)
    except Exception:  # noqa: BLE001
        pass


def recently_ended_sessions(now: float | None = None, limit: int = 3) -> list[dict]:
    """Omit endings whose goal is running again. A new session can carry the same errand."""
    _bound()
    now = time.time() if now is None else now
    _live = _live_goals()
    rows = [{**v, "ago_s": int(now - float(v.get("at") or now))}
            for v in _ENDED_SESSIONS.values()
            if (now - float(v.get("at") or 0)) <= _window(v)
            and (v.get("goal") or "").strip().lower() not in _live]
    rows.sort(key=lambda r: r["ago_s"])
    return rows[:max(1, limit)]


# Fast-pass results stay separate from ended sessions to avoid false completion notices.
_LISTING_DELIVERIES: dict[str, dict] = {}


def note_listing_delivery(goal: str, sheet: str, *, n: int = 0) -> None:
    """A listing fast pass just DELIVERED into `sheet`. Recorded so a later escalation of the same hunt can
    (a) inherit the box instead of opening a second one, and (b) be redirected to a refined fast re-run by
    the linear gate (`dispatch._linear_rerun`). Same TTL as the ended-sessions window: the five minutes in
    which the operator's next sentence is still about this."""
    g = " ".join(str(goal or "").split())
    s = str(sheet or "").strip()
    if not g or not s:
        return
    _bound()
    _LISTING_DELIVERIES[f"listing:{s}"] = {"id": f"listing:{s}", "goal": g, "sheet": s,
                                           "n": int(n or 0), "at": time.time(), "refined": False}
    for k in [k for k, v in _LISTING_DELIVERIES.items()
              if time.time() - float(v.get("at") or 0) > JUST_ENDED_S]:
        _LISTING_DELIVERIES.pop(k, None)


def recent_listing_deliveries(now: float | None = None) -> list[dict]:
    """Fresh delivery snapshots, `{id, goal, sheet, n, at, refined}` — the same shape `continues_ended`
    consumes, so the V2-566 inheritance machinery covers them with zero new matching code. COPIES: the
    matcher pool must not be able to mutate the store (mutation goes through `consume_listing_refinement`)."""
    _bound()
    now = time.time() if now is None else now
    return [dict(v) for v in _LISTING_DELIVERIES.values()
            if (now - float(v.get("at") or 0)) <= JUST_ENDED_S]


def consume_listing_refinement(rec_id: str) -> bool:
    """True exactly ONCE per delivery: the linear gate redirects the FIRST same-hunt escalation to a refined
    fast re-run; a SECOND one within the TTL goes to the worker (still inheriting the sheet). One redirect,
    bounded — the same shape as a provider's single relay retry. A delivered re-run re-records the delivery,
    which resets the mark: each redirect needs a fresh operator push, so this cannot self-loop."""
    row = _LISTING_DELIVERIES.get(str(rec_id or ""))
    if not row or row.get("refined"):
        return False
    row["refined"] = True
    return True


def mark_death_reported(task_ids) -> None:
    """Count turns that reported an ending so the prompt can suppress repeats without losing state."""
    for tid in (task_ids or []):
        row = _ENDED_SESSIONS.get(str(tid))
        if row is not None:
            row["told"] = int(row.get("told") or 0) + 1
