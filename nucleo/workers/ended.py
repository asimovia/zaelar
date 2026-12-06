"""nucleo/workers/ended.py — an ENDING is a FACT: session states and the just-ended snapshot store.

Extracted from `dispatch.py` on 2026-09-03 when paying the architecture ratchet (V2-566 added the sheet to the
snapshot plus the follow-up inheritance and the file exceeded its ceiling: the table calls for extracting a
concern, not increasing the number — same payment as `workers/resume.py`, 2026-08-26). It is a COHESIVE concern:
the two state enums, the `_ENDED_SESSIONS` snapshot store and the four operations on it — remember an ending
(`_remember_ended`), list the recent ones (`recently_ended_sessions`), count the turns that already carried one
forward (`mark_death_reported`) and the live-goal filter that keeps a running errand out of the ended block
(`_live_goals`).

`dispatch.py` retains ALIASES with the historical names (`dispatch._ENDED_SESSIONS` is THE SAME dict): external
readers (`flash/prompt.py`, `flash/task_block.py`, `turn_marks.py`, the tests) keep working unchanged. What does
NOT move here is `pending_summaries()`: it projects LIVE sessions for the prompt, and that belongs to the
dispatcher's registry.
"""
from __future__ import annotations

import time

# V2-198 — worker SESSION states, enumerated ONCE (four hand-written filters before). Finished/cancelled/failed
# sessions vanished with no fact left — V2-150's hole one level up, hitting every escalation, not just `kind=web`.
LIVE_SESSION_STATES = frozenset({"queued", "running"})
# V2-238 — «relevada» is an ending of its own: the session is gone, but the ERRAND is not. It used to live as
# `error`, and with that the engine announced to the operator a death that had not happened while the relay
# worked.
ENDED_SESSION_STATES = frozenset({"done", "error", "cancelled", "relevada"})
# V2-877 #2 — WHY a running worker was stopped, declared once and read by its ending (`session_finish`) and by the
# generator's keep-or-discard. HIS cancel (the default reason) ends the row `cancelled`. The HOST stopping
# (`SHUTDOWN`: the idle stop, a SIGTERM, a platform stop) is NOT his cancel: measured 2026-11-11, a clean stop
# mid-build settled the row `cancelled` and wiped the build's journal and folder, so nothing resumed and the chat
# box said «Nothing was kept to open». Such a worker is left the way a crash leaves it — its row waits on the
# worker with a deadline, resumable by id — and only his cancel (or the deadline) ends it.
OPERATOR, SHUTDOWN = "operator", "shutdown"
#: HIS pause of one task (V2-941 Q5): not a cancel — its row waits for him (`USER_ANSWER`, no question), resumable by
#: id when he says go on; the host's stop leaves it waiting on the worker instead (`session_finish._kept_for_restart`)
PAUSED = "paused"
NOT_HIS_CANCEL = frozenset({SHUTDOWN, PAUSED})


def paused(row: dict | None) -> bool:
    """Is this row HIS pause — the wait for him with no question? The one reading: OPEN says it, its expiry says it, a
    resume tells the worker it, and no door takes his next words as its answer (it asks nothing)."""
    from nucleo.circuit.waits import USER_ANSWER
    return bool(row) and row.get("state") == "waiting" and row.get("waiting_for") == USER_ANSWER \
        and not row.get("ask_id") and not row.get("ask")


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
# three-tasks-at-once (ES, 2026-10-11 11:34): 333 s after delivery the turn said it had no data on the report
# yet. A DELIVERED errand stays a fact; a death/stop keeps the short window (V2-221/224). The block cap stands.
DELIVERED_KEPT_S = 900.0


#: V2-879 O2 — how long an ending stays a flow his next words can still be ABOUT (and reopen), by HOW it ended: a
#: declared property of the row's state. An end not declared here is final the moment it happens.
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
    """How an ended row ended, in `REOPEN_GRACE_S`'s terms: a `done` that delivered is `delivered`; a session that
    ended still saying it was queued or running ended without its own state, which is a death (`error`)."""
    status = str(row.get("status") or "")
    if status not in ENDED_SESSION_STATES:
        return "error"
    return DELIVERED if status == "done" and bool(row.get("ok")) else status


def _window(row: dict) -> float:
    return REOPEN_GRACE_S.get(end_of(row), 0.0)


_ENDED_SESSIONS: dict[str, dict] = {}

# V2-879 O2 — the pool belongs to ONE conversation. It was keyed by the engine's lifetime: after a session clean (the
# Reset, the demo's reset, the lab's `clean`) a new search of the same kind was routed `reopen` into the previous
# session's ENDED errand — and a hard reset even fed it, since the errands it cancels end after it. So the pool is bound
# to the observability session: a new session empties it, and an errand that STARTED before it never enters it.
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
    """Snapshot of a session that just ENDED, kept for `JUST_ENDED_S`.

    `resuming` means the caller is about to relaunch this very errand (V2-049 auto-resume), so it did NOT end —
    and recording it as ended is what put two contradictory statements about the SAME errand in one prompt. See
    V2-222 and the measurement in `recently_ended_sessions`.

    V2-199 — V2-198 read `_SESSIONS` for the ended ones and **`_run_session` pops the record in its `finally`**,
    so in a real dispatch there was never anything left to find. Its unit tests placed records by hand and
    never popped, which is why they passed while the production path did nothing: **a test that never walks the
    real path proves the code compiles, not that it works.** Caught by running one real escalation end to end —
    the worker answered, the brain-note went out, and `recently_ended_sessions()` returned zero.

    A light dict on purpose, not the record: `SessionRecord` holds the worker handles, and keeping it alive
    five minutes past the end would keep those alive too.
    """
    if resuming:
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
            # V2-566 — the BOX the errand was delivering into, so a follow-up of this just-ended errand can
            # inherit it instead of opening a second one beside it. Only when the sheet really was its surface:
            # inheriting a box the errand never wrote to would re-open an empty card for no reason.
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
    """Worker sessions that ended RECENTLY, and HOW they ended.

    Mirror of `widgets/navegador/tasks.recently_finished()` (V2-150), whose lesson was: an ending is a FACT,
    and a task that vanishes from the state when it finishes leaves the turn with its own memory of having
    started it. Here the whole thing was missing.

    V2-222 — and an errand that is RUNNING is not an errand that ended, whatever the registry says. Measured
    by the harness on `hotel-under-15-days` (sandbox `20260820-194231`), reading the system prompt of all
    eight turns: seven carried the SAME goal string twice, in the same prompt —

        TAREAS DE FONDO EN CURSO (… NO reinicies ni digas que ya está): «Busca hoteles de 4 estrellas…»
            — abriendo una página… [paso 2/5, 40%] (llevas 64s)
        TAREAS DE FONDO — YA ACABADAS: «Busca hoteles de 4 estrellas…» FALLÓ … DÍSELO EN ESTE TURNO

    — because the first attempt failed, `_remember_ended` archived it, and V2-049 relaunched the SAME errand
    under another id. Both blocks told the truth about different sessions; the operator only had ONE errand.
    The turn answered «sigo esperando resultados», which is the TRUE half: it was not disobeying the
    imperative, it was resolving a contradiction, and no wording of either half could fix that.

    `_remember_ended(resuming=True)` closes it at the source. This filter is the belt: auto-resume is not the
    only way two sessions carry one goal (a repeated escalation does it too), and the failure mode is a prompt
    that argues with itself — invisible unless someone reads it whole, as this one was read.
    """
    _bound()
    now = time.time() if now is None else now
    _live = _live_goals()
    rows = [{**v, "ago_s": int(now - float(v.get("at") or now))}
            for v in _ENDED_SESSIONS.values()
            if (now - float(v.get("at") or 0)) <= _window(v)
            and (v.get("goal") or "").strip().lower() not in _live]
    rows.sort(key=lambda r: r["ago_s"])
    return rows[:max(1, limit)]


# ── V2-570 — A FAST-PASS DELIVERY IS A FACT TOO ────────────────────────────────────────────────────────────
# Session 9dcff6f5 (2026-09-03): a fast pass (V2-556) delivered 20 rows, and 7 s later the SAME hunt escalated
# (`dedup_miss` `live: 0`) — two processes for one errand. Own store, SIBLING of `_ENDED_SESSIONS` on purpose:
# a synthetic row there would announce «FALLÓ/TERMINÓ» for something that never was a session.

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
    """A turn has already carried the ending of these tasks forward (V2-224).

    The harness measured V2-221's anti-repetition clause over two rounds of the SAME commit and it failed in
    both opposite directions: in one it said it in turn 2 and repeated it in 5, 6, 7, 8 and 9 —V2-189's broken
    record—, and in the other it said it in turn 2 and then DENIED it for seven turns («sigo con ello», «dame
    un momento»). Same clause, same commit, opposite results: that is not a badly placed threshold, it is that
    «did I already tell them?» was never a FACT the prompt had — it was something the model deduced from the
    window.

    WE do know it: we count the turns that carried it forward. And the lesson the harness left while
    diagnosing it governs the wording of the new face — **silencing the repetition is not silencing the
    state**: the announcement stops, the ban on «sigo con ello» stays.
    """
    for tid in (task_ids or []):
        row = _ENDED_SESSIONS.get(str(tid))
        if row is not None:
            row["told"] = int(row.get("told") or 0) + 1
