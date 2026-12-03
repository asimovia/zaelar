"""nucleo/acts/errand_refusals.py — what the errand door does when it refuses (V2-655, V2-852 T21, V2-854 F4).

Split from `nucleo/acts/errand.py` by concern: the portal decides (the core is not modified; a stopped agent opens
nothing) before any id or row exists, and these are the refusals it then owes — a timeline row and one line said
out of turn (`pulse/notices`), never «nothing happened» as the only trace; a stopped refusal also closes its flow.
"""
from __future__ import annotations

from loguru import logger

#: a refusal's notice is never said by voice nor pushed as it is raised: the turn that asked says it by voice (its reply
#: reads the refusal). Its row stays `owed` in the ledger — painted when a screen connects (`drain_to_screen`) and
#: retried by `retry_owed`, which does not read `push_` (V2-941 Q4b review)
WALL = {"speak": False, "push_": False}


def refuse_engine(req: str, reason: str) -> None:
    """The refusal TRAVELS: to him out of turn (`pulse/say_soon`) and to
    the timeline — «nothing happened» is never the only trace."""
    try:
        from voice.observer import emit
        emit("task", "blocked", role="system", text=req[:120],
             extra={"reason": "el núcleo y el motor no se modifican desde la voz ni el chat"})
    except Exception as e:  # noqa: BLE001
        logger.debug(f"escalate: the engine refusal left no timeline row — {e!r}")
    try:
        from nucleo.pulse import say_soon
        say_soon.notify_soon(reason, key="errand:refused:engine", **WALL)
    except Exception as e:  # noqa: BLE001 — the timeline row above already records it
        logger.debug(f"escalate: the engine refusal was not said — {e!r}")
    logger.info(f"escalate: RECHAZADA — pide modificar el motor: {req[:80]}")


def refuse_stopped(req: str, ctx: dict | None = None) -> None:
    """The errand did not start because the agent is stopped (⏻): one `task/blocked` row and one line, the door's
    `cannot`, said out of turn — and its flow closed explicitly,
    as the listener's refusal did (V2-113: the turn marked the trace just-escalated, and no session will close it)."""
    try:
        trace = str((ctx or {}).get("trace") or "")
        if not trace:
            from voice import trace as _trace
            trace = _trace.current() or ""
        from nucleo import dispatch as _d
        _d._close_escalated_flow({"trace": trace}, ok=False, status="rejected_halted")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"escalate: the refused flow was not closed — {e!r}")
    try:
        from voice.observer import emit
        emit("task", "blocked", role="system", text=req[:120], extra={"reason": "agent stopped (⏻): no new work opens"})
    except Exception as e:  # noqa: BLE001
        logger.debug(f"escalate: the stopped refusal left no timeline row — {e!r}")
    try:
        from i18n import langs
        from nucleo.pulse import say_soon
        line = str(getattr(langs.current_language(), "errand_not_started_stopped", "") or "")
        say_soon.notify_soon(line.format(request=req[:120]), key=f"errand:refused:stopped:{abs(hash(req)) % 10**8}",
                             **WALL)
    except Exception as e:  # noqa: BLE001 — the timeline row above already records it
        logger.debug(f"escalate: the stopped line was not said — {e!r}")
    logger.info(f"escalate: REFUSED — the agent is stopped: {req[:80]}")
