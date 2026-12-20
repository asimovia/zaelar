"""Only transient provider limits warrant a short jittered retry. Credit, credentials and
quota reset windows have their own outcomes. The task owns its delay until it moves on.
"""
from __future__ import annotations

import os
import random

from loguru import logger

#: How many EXTRA attempts a rate-limited run gets (the first run is not counted).
RATE_RETRIES = int(os.getenv("RATE_RETRIES", "2"))
#: The first delay, in seconds; each next one doubles it (before jitter).
RATE_RETRY_BASE_S = float(os.getenv("RATE_RETRY_BASE_S", "4"))
#: Ceiling on the TOTAL time spent waiting across all retries of one run.
RATE_RETRY_MAX_TOTAL_S = float(os.getenv("RATE_RETRY_MAX_TOTAL_S", "20"))
#: ±fraction of jitter on every delay, so two workers limited together do not retry in lockstep.
_JITTER = 0.25


def is_transient(error_text: str) -> bool:
    """True only for a transient rate limit — the one failure that waiting a few seconds fixes."""
    t = str(error_text or "")
    if not t.strip():
        return False
    try:
        from nucleo.failure_class import classify
        from nucleo.workers.providers import classify_failure
    except Exception:  # noqa: BLE001
        return False
    return classify(t) == "rate" and classify_failure(t) in ("rate", "")


def delays(n: int | None = None, *, base: float | None = None, cap_total: float | None = None,
           rng=random.random) -> list[float]:
    """The jittered exponential delays for `n` retries, trimmed so their SUM never exceeds `cap_total`."""
    n = RATE_RETRIES if n is None else max(0, int(n))
    base = RATE_RETRY_BASE_S if base is None else float(base)
    cap_total = RATE_RETRY_MAX_TOTAL_S if cap_total is None else float(cap_total)
    out, total = [], 0.0
    for i in range(n):
        d = base * (2 ** i) * (1.0 + _JITTER * (2.0 * rng() - 1.0))
        d = max(0.0, min(d, cap_total - total))
        if d <= 0.0:
            break
        out.append(round(d, 2))
        total += d
    return out


def relaunch_after_rate(rec, relay_cap: int, *, schedule=None) -> bool:
    """Schedule one bounded retry with the same row, playbook and attempt budget."""
    try:
        if (rec.ok or rec.status == "cancelled" or rec.handoff or rec.provider_down or rec.context_full
                or not is_transient(rec.result_summary)):
            return False
        from .relay import baton, count, tries_left    # the one relaunch context and the one count: the row's
        import threading
        from nucleo import circuit, queue
        from nucleo.circuit import ledger
        uid, token = str(rec.uid or ""), threading.Event()
        with queue._lock:
            row = ledger.get(uid) if uid else None
            if not tries_left(rec) or (uid and (row or {}).get("state") not in (queue.PENDING, queue.RUNNING)):
                return False
            attempt = count(rec)
            if uid:
                queue.deferred[uid] = token
        wait = (delays(1) or [RATE_RETRY_BASE_S])[0]
        ctx = baton(rec, "provider_failover")
        goal, tid = rec.goal, rec.task_id

        def current():
            live = ledger.get(uid) or {}
            return (queue.deferred.get(uid) is token and live.get("state") in (queue.PENDING, queue.RUNNING)
                    and live.get("attempts") == attempt and live.get("session_id") == row.get("session_id"))

        def _go():
            try:
                from nucleo.acts import errand
                from i18n.langs import words
                from nucleo.pulse import say_soon
                # Linearize the synchronous dispatch with pause and cancellation. The bus delivers later.
                with queue._lock:
                    if uid and not current():
                        return
                    try:
                        if errand.escalate_to_slowbrain(goal, context=ctx):
                            return
                        reason = "retry_refused"  # The refusal door already issued its notice.
                    except Exception as exc:  # noqa: BLE001
                        logger.warning(f"worker[{tid}]: dispatch failed: {type(exc).__name__}")
                        reason = "retry_failed"
                    if not uid or not current():
                        return
                    circuit.settle(row=uid, state="failed", why=reason, outcome=words("circuit.gave_up"))
                if reason == "retry_failed" and (ledger.get(uid) or {}).get("state") == "failed":
                    say_soon.notify_soon(words("circuit.gave_up"), key=f"notice:{uid}:done", task_id=uid, kind="done")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"worker[{tid}]: rate-limit relaunch failed: {type(e).__name__}")
            finally:
                with queue._lock:
                    if queue.deferred.get(uid) is token:
                        queue.deferred.pop(uid, None)
        if schedule is None:
            import asyncio
            try:
                asyncio.get_running_loop().call_later(wait, _go)
            except RuntimeError:
                threading.Timer(wait, _go).start()
        else:
            schedule(wait, _go)
        rec.result_summary = ""          # no delivery: the relaunched worker carries the errand
        rec.ok = False
        rec.handoff = f"proveedor saturado (rate limit) → reintento en {wait:.0f}s"
        logger.warning(f"worker[{tid}]: provider rate-limited → relaunching in {wait:.1f}s")
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning(f"worker: rate-limit relaunch skipped: {e}")
        return False
