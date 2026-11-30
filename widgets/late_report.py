"""widgets/late_report.py — a card that learns, AFTER the reply, that what the agent just started did not happen.

Measured in `build-a-video-playlist-from-links` (ES, 2026-10-10): «Ponla ya» → `youtube:play` returned ok, the turn
said «Voy con ella.», and 1.2 s later the embedded player reported `player_error` 150 twice (embedding refused) —
the list ended `blocked_notice: exhausted`, nothing could play, and the conversation never heard it. The reply was
honest when it was said; the fact that made it false arrived through the UI route (`POST /widgets/{id}/action`,
the card's own JS), which only answers the browser.

The mechanism: a widget's result for a UI-origin action may carry `tell` — one operator-facing sentence, already in
the agent's language — when that action UNDOES what an order of the agent's was promising. It is delivered as a
line of the out-of-turn mouth (`nucleo/pulse/notices.notify`, on the order's request row — V2-851 F2) only
when an AGENT order touched that card within `WINDOW_S`: a failure on something the operator started with his own
hands is already in front of him, and nobody promised it. Nothing here reads the widget's vocabulary.
"""
from __future__ import annotations

import time

#: How long after an agent order a late failure is still «what you just told him would happen».
WINDOW_S = 30.0
#: How long a late tell waits before it is spoken, so the card's CONTRARY report can withdraw it (V2-886 fila 6:
#: «the video is playing silently» was said 2.5 s after the player had reported sound, 1.3 s after the transient
#: silence; a browser reports a muted start and then its sound). A settling window, not a tuning: `retract` reads it.
SETTLE_S = 2.0

_last_agent_order: dict[str, float] = {}
#: The request row the agent's order on each card opened (`nucleo/request/model`): its late failure is a line of it.
_order_row: dict[str, str] = {}
_pending: set = set()
#: The late tell of each card still inside its settling window (`retract` withdraws it).
_settling: dict = {}
#: When the card last reported that an agent order did NOT happen (V2-791). The anti-drag guard reads it: an op
#: the card itself falsified left no effect, so its re-emit is a retry, never a drag.
_falsified: dict[str, float] = {}
#: When the card last reported the CONTRARY of a told fact (`retract`): a tell already handed to the mouth is re-read
#: against it right before it is said (`contradicted`), however long it queued — the settling window only covers 2 s.
#: Process memory, like its neighbours: a restart forgets it, and a tell queued across one is said (as before).
_contrary: dict[str, float] = {}


def _base(wid: str) -> str:
    return str(wid or "").split("::", 1)[0].strip().lower()


def note_agent_order(wid: str, *, now: float | None = None) -> None:
    """The brain (or a worker) just ran a data-op on this card."""
    _last_agent_order[_base(wid)] = time.time() if now is None else float(now)
    try:
        from nucleo.request import model as _rq
        _order_row[_base(wid)] = str((_rq.current() or {}).get("uid") or "")
    except Exception:  # noqa: BLE001 — without the row the line is a keyed notice
        _order_row[_base(wid)] = ""


def agent_ordered_recently(wid: str, *, now: float | None = None) -> bool:
    t = _last_agent_order.get(_base(wid))
    return t is not None and ((time.time() if now is None else now) - t) <= WINDOW_S


def deliver(wid: str, res) -> bool:
    """Say the result's `tell` when it falsifies a recent agent order. True when it was handed over.

    Scheduled, never awaited: `notify` may wait for a quiet moment, and the caller is the browser's HTTP request."""
    try:
        said = str((res or {}).get("tell") or "").strip() if isinstance(res, dict) else ""
        if not said or not agent_ordered_recently(wid):
            return False
        _falsified[_base(wid)] = time.time()
        import asyncio

        from nucleo.pulse import notices
        from voice.observer import emit
        emit("widget", "🩹 lo que el agente acababa de empezar no ocurrió — se dice", text=said[:160],
             extra={"id": _base(wid), "is_error": True})
        row = _order_row.get(_base(wid)) or ""
        key = "" if row else f"late:{_base(wid)}:{_last_agent_order.get(_base(wid))}"
        armed = time.time()

        async def _after_settle():
            await asyncio.sleep(SETTLE_S)
            from nucleo.circuit import spec           # the app's own tell: re-read before it is said — its end state,
            asserts = spec.asserting(row, "unmet", tell=True) or {"widget": _base(wid), "at": armed}   # or its report
            await notices.notify(_base(wid), said, task_id=row, key=key, kind="info", detail={"asserts": asserts})
        task = asyncio.get_running_loop().create_task(_after_settle())
        _pending.add(task)                       # a bare task can be collected before it runs
        _settling[_base(wid)] = task
        task.add_done_callback(_pending.discard)
        return True
    except Exception:  # noqa: BLE001
        return False


def retract(wid: str) -> bool:
    """The card reported the CONTRARY before its late tell was spoken (V2-886 fila 6): the tell is withdrawn, said by
    its own event. True when one was withdrawn. A tell past its window is already queued: it reads this (`contradicted`)."""
    _contrary[_base(wid)] = time.time()
    task = _settling.pop(_base(wid), None)
    if task is None or task.done():
        return False
    task.cancel()
    _falsified.pop(_base(wid), None)
    try:
        from voice.observer import emit
        emit("widget", "🩹 the app reported the contrary before it was said — withdrawn", text=_base(wid),
             extra={"id": _base(wid)})
    except Exception as e:  # noqa: BLE001 — the withdrawal stands; only its event is lost
        from loguru import logger
        logger.debug(f"late_report: withdrawal event not emitted ({e!r})")
    return True


def falsified_since(wid: str, ts: float) -> bool:
    """Did the card report, at or after `ts`, that what an agent order started did not happen? (V2-791)"""
    t = _falsified.get(_base(wid))
    return t is not None and t >= float(ts or 0)


def contradicted(wid: str, since: float) -> bool:
    """Did the card report the contrary of its tell at or after `since` (the moment the tell was armed)?"""
    t = _contrary.get(_base(wid))
    return t is not None and t >= float(since or 0)
