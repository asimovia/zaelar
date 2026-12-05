"""nucleo/workers/relay.py — a session that ran out of FUEL passes the baton (moved out of `_finish`).

Three rules, each written against a measured incident and moved here byte for byte under the architecture
ratchet, beside `goal.py` because they are the same family: **what happens when a worker session ends for a
reason that is not the task's answer.** None of them is a task failure and none may be delivered as one.

  · CONTEXT BLOWN (2026-08-18) — nothing to relay to (the next tier blows up identically) and nothing to
    report (the operator asked for a guitar, not for an API error), so it relaunches ONCE carrying what was
    learned, and puts nobody on cooldown.
  · PROVIDER WITHOUT QUOTA — the task did not fail, it ran out of fuel: relaunch ONCE onto the next tier
    rather than hand the operator the provider's raw error as though it were the result.
  · THE CHAIN CAPPED (V2-185/V2-238) — then the TRUTH is told. A reassuring sentence that lies is worse than
    the raw error, because the operator waits for something nobody is doing.

`relay_gen` travels in the escalation context on purpose: it lives on the RECORD, every relay builds a fresh
one, and without carrying it the cap could not count — measured on the operator's own engine (2026-08-17):
SIX workers for one car search, four of them born seconds apart and dying in ~17 s with the same error.
"""
from __future__ import annotations

from loguru import logger

from .handoff import BRIEF_KEY, context_handoff

def _say():
    """The language table (V2-682). These endings are SPOKEN, and they were Spanish literals inline — a
    worker that dies in a language the operator does not speak is a fault he cannot even read. It lives
    here because five of its six uses are the relay endings below; `session.py` imports it from here."""
    from i18n import langs as _lg
    return _lg.current_language()


def baton(rec, src: str, **more) -> dict:
    """What EVERY relaunch of a session's row carries, built in ONE place: the same row (`task_uid`), where he is
    looking (sheet, surface), the chain's generation, what the row's start passed and started with (`started_with`:
    a relaunch is never asked again nor read anew), the grant and the verdicts its acts read (mandate, reading), its
    end state, and a send's playbook (measured 2026-11-18: a relaunch with no playbook ran a send on the chain's next
    provider). `more` is the one thing each cause adds (its brief)."""
    uid = str(getattr(rec, "uid", "") or "")
    from nucleo.dispatch.confirm import started_with
    from nucleo.cli.worker_api_resume import standing_answer
    if (still := standing_answer(uid)):      # his answer no act has used yet: the new session is told, never asks again
        more[BRIEF_KEY] = f"{still}\n\n{more.get(BRIEF_KEY) or ''}".strip()
    kept = {k: dict(v) for k in ("mandate", "reading", "done_when") if (v := getattr(rec, k, None))}
    return {"src": src, **started_with(uid), **kept, **playbook_kept(rec), "kind": rec.kind, "trace": rec.trace_id,
            "sheet": str(getattr(rec, "sheet", "") or ""), "surface": str(getattr(rec, "surface", "") or ""),
            "task_uid": uid, "depth": int(rec.depth or 0), "relay_gen": int(rec.relay_gen or 0) + 1, **more}


def playbook_kept(rec) -> dict:
    """The playbook the row chose, carried as it is by every relaunch — whichever it is (its model rides with it:
    measured 2026-11-18, a send relaunched with none ran on the chain's next provider)."""
    name = str(getattr(rec, "playbook_chosen", "") or "")
    return {"playbook": name} if name else {}


def restarts_left(uid: str) -> bool:
    """May row `uid` be relaunched once more? ONE count on the row (`attempts`), ONE cap (`circuit.retries`), whatever
    the cause: silence, a death, a blown context, a rate limit, an end state unmet, an unfinished web session."""
    from nucleo import circuit
    from nucleo.circuit import ledger as _tasks
    row = _tasks.get(uid) if uid else None
    return row is not None and int(row.get("attempts") or 0) < circuit.retries()


def tries_left(rec, floor: int = 0) -> bool:
    """`restarts_left` for a session's row; with no row to count on, the chain's own generation (and `floor`, a count
    the caller already holds) stands in."""
    from nucleo import circuit
    from nucleo.circuit import ledger as _tasks
    uid = str(getattr(rec, "uid", "") or "")
    row = _tasks.get(uid) if uid else None
    n = int(row.get("attempts") or 0) if row else int(getattr(rec, "relay_gen", 0) or 0)
    return max(n, int(floor)) < circuit.retries()


def count(rec) -> int:
    """One more relaunch of this session's row is spent: written on the row (a death writes the same
    column in `waits.worker_died`). Its value."""
    from nucleo import queue
    from nucleo.circuit import ledger as _tasks
    uid = str(getattr(rec, "uid", "") or "")
    row = _tasks.get(uid) if uid else None
    if row is None:
        return int(getattr(rec, "relay_gen", 0) or 0) + 1
    n = int(row.get("attempts") or 0) + 1
    if not queue.wrote(uid, "progress", attempts=n):
        _tasks.store().task_patch(uid, attempts=n)
    return n


def relaunch(rec, src: str, *, request: str = "", counts: bool = True, **more) -> int:
    """THE relauncher: a session that ended without its task's answer goes on as a new session of the SAME row. Every
    cause calls this — the context blown, the provider out, a rate limit, silence, an end state unmet — and none
    builds a context of its own. `request` is his goal unless the cause words it. It spends one of the row's
    relaunches (`count`) unless `counts` is False: moving to the next provider is not an attempt of the work. The new
    dispatch id."""
    if counts:
        count(rec)
    from nucleo.acts import errand as _esc
    return int(_esc.escalate_to_slowbrain(request or rec.goal, context=baton(rec, src, **more)) or 0)


def relay_out_of_fuel(rec, relay_cap: int) -> None:
    """Hand the baton on, or tell the truth about why nobody can. Mutates `rec`; never raises."""
    # A TRANSIENT rate limit is neither out of fuel nor a death: one delayed relaunch, same ladder.
    from .rate_retry import relaunch_after_rate
    relaunch_after_rate(rec, relay_cap)
    # COMPACT AND CONTINUE (incident 2026-08-18): a blown context is neither a task nor a provider failure, so
    # it is relaunched carrying what was learned, while its row has relaunches left.
    if (rec.context_full and not rec.context_retried and not rec.provider_down
            and rec.status != "cancelled" and tries_left(rec)):
        rec.context_retried = True
        try:
            relaunch(rec, "context_handoff", **{BRIEF_KEY: context_handoff(rec)})   # V2-877: his goal, its brief beside
            rec.result_summary = ""       # sin entrega: la retoma el worker nuevo, sin ruido
            rec.ok = False
            rec.handoff = "contexto agotado → sesión nueva con lo aprendido"
            logger.warning(f"worker[{rec.task_id}]: contexto agotado "
                           f"({rec.context_full.get('tokens')} tok) → retomada con lo aprendido")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"worker[{rec.task_id}]: no pude retomar tras agotar el contexto: {e}")
            rec.ok = False                    # V2-238: ver la nota de abajo — esto NO se entrega como logro
            rec.result_summary = _say().worker_context_lost
    # PROVIDER HANDOFF: the task did not fail; it ran out of fuel. Relaunch ONCE —the exhausted tier is already
    # on cooldown, so the new spawn takes the next one— instead of delivering the operator the provider's raw
    # error as though it were the result of what they requested.
    if (rec.provider_down and not rec.provider_retried and rec.status != "cancelled"
            and rec.relay_gen < relay_cap):
        rec.provider_retried = True
        nxt = rec.provider_down.get("next") or ""
        if nxt:
            try:
                relaunch(rec, "provider_failover", counts=False)   # the next provider is not an attempt of the work
                rec.result_summary = ""          # sin entrega: la retoma el worker de relevo, sin ruido
                rec.ok = False
                rec.handoff = f"proveedor sin cuota → relevo a «{nxt}»"
                logger.warning(f"worker[{rec.task_id}]: proveedor sin cuota → relanzada con «{nxt}»")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"worker[{rec.task_id}]: relevo de proveedor falló: {e}")
                rec.ok = False
                rec.result_summary = _say().worker_relay_failed
        else:
            # V2-238 — the three non-handoff paths CLOSE `ok`: their failure summary was delivered as «Task
            # completed: I ran out of quota…» (the V2-092/V2-236 defect).
            rec.ok = False
            from .quota_wait import is_parked, parked_summary   # the reset hour is known → its row waits for it
            rec.result_summary = parked_summary(rec.goal, {"task_uid": getattr(rec, "uid", "")}, _say().worker_no_relay)
            if is_parked(getattr(rec, "uid", "")):     # the session ended, the task did not: the pulse resumes its row
                rec.waiting_on, rec.parked = "quota", True
    # THE CHAIN STOPPED, and the TRUTH is told: the raw error became «I'LL RESUME it with what I had», a promise
    # nobody keeps (the V2-185 defect at another gate).
    if (not rec.handoff and rec.status != "cancelled" and (
            (rec.context_full and not tries_left(rec)) or (rec.provider_down and rec.relay_gen >= relay_cap))):
        rec.ok = False
        _veces = int(rec.relay_gen or 0) + 1
        if rec.context_full:
            rec.result_summary = _say().worker_gave_up_context.format(times=_veces)
        else:
            rec.result_summary = _say().worker_gave_up_provider.format(times=_veces)


def stuck_notice(s: dict) -> dict:
    """The «no sign of life» line for a projected session: what the watchdog WILL do, never a promise it won't keep."""
    from nucleo.workers import stall as _stall
    left = max(1, -(-(int(_stall._STALL_S) - int(s.get("silent_s") or 0)) // 60))   # minutes to the watchdog
    if _stall._STALL_S <= 0:
        return {"template": "worker_stuck_watch", "left": left}
    return {"template": "worker_stuck" if restarts_left(str(s.get("uid") or "")) else "worker_stuck_stop", "left": left}


def restart_stalled(rec) -> None:
    """A worker the watchdog stopped for SILENCE gets a fresh start, carrying what it learned (V2-776 D2), while its
    row has relaunches left (`restarts_left`).

    The operator (2026-09-27): the pulse «se va a encargar de … vigilarlos y de ver cuando uno se cuelga para
    reiniciarlo». Until this a stall was the end: `mark_stalled` wrote an honest death and the errand was over,
    so a provider stream that hung once cost the operator the whole commission. The count lives in the durable
    row (`tasks.attempts`), not on the record: every restart builds a fresh record, and a per-record flag is the
    unbounded-relay bug `relay_gen` exists for (six workers for one car search, 2026-08-17). Mutates `rec`;
    never raises. Out of relaunches, the stall ends the errand with `error_class=stalled`, and the ending says so."""
    if (str(getattr(rec, "error_class", "") or "") != "stalled" or rec.status == "cancelled" or rec.handoff):
        return
    uid = str(getattr(rec, "uid", "") or "")
    try:
        from nucleo.circuit import ledger as _tasks
        if not restarts_left(uid):
            return
        row = _tasks.get(uid)
        relaunch(rec, "stall_restart", **{BRIEF_KEY: context_handoff(rec)})
        rec.result_summary = ""            # no delivery: the fresh worker picks it up
        rec.ok = False
        rec.handoff = "sin señales → reiniciada una vez con lo aprendido"
        logger.warning(f"worker[{rec.task_id}]: stalled → restarted once (task {uid})")
        try:    # V2-776 D5 — on the observer timeline too (the «Brain Workers» column)
            from voice.observer import emit
            emit("task", "🔁 worker reiniciado tras colgarse", role="system", text=(rec.goal or "")[:200],
                 extra={"id": str(rec.task_id), "uid": uid, "attempt": int(row.get("attempts") or 0) + 1})
        except Exception:  # noqa: BLE001
            pass
    except Exception as e:  # noqa: BLE001
        logger.warning(f"worker[{rec.task_id}]: stall restart failed: {e}")
