"""The host's hands for a stop the MODEL ordered (V2-941, plan v3.2 §3): the `Stops` port of a switched session.

The package has already cut our voice (`voice`, `run`, `all`) when it hands the stop here. What is the host's:
  · `voice`, `run`, `all` — the attention window closes, as his spoken stop always closed it;
  · `media`, `all`        — what is playing stops, through each card's declared suspension (`widgets/producers`);
  · `all`                 — what runs without sounding stops by its declared stop (`state_render.stops_now`: a
                            countdown is paused); a stop of that card alone is the model's act on it;
  · `all`                 — his errands in course are cancelled through the screen's own door (`control.cancel_row`),
                            each row ending `cancelled` with the reason. Nothing is deleted.
Local and immediate: the card and errand doors run on the engine's own loop. It answers HOW MANY things it ended: none
is the manager's `nothing_to_stop` — the model is told and acts, never a «Stopped.» over something still running.
"""
from __future__ import annotations

from loguru import logger

from conversation.manager.commands import SILENCES, Scope

#: how a row this stop cancelled says why
CANCELLED_BY = "stopped by his order"


class HostStops:
    async def stop(self, scope: str, endpoint: str | None) -> int:
        from nucleo.conversation_host.acts_widget import _on_engine_loop
        s, n = Scope(scope), 0
        if s in SILENCES:
            from voice import attention
            attention.close_window(src="voice-order")
        if s in (Scope.MEDIA, Scope.ALL):
            n += await _on_engine_loop(_media())
        if s is Scope.ALL:                  # what runs without sounding is not «what is playing»: only «stop everything»
            n += await _on_engine_loop(_declared())
            n += await _on_engine_loop(_on_loop(_errands))
        return n


async def _on_loop(fn) -> int:
    """`fn` where it is awaited: on the engine's loop, where the errand doors live."""
    return fn()


async def _media() -> int:
    """What sounds, suspended through each card's declared suspension: how many were."""
    from widgets import producers
    return len(await producers.suspend_all(reason=CANCELLED_BY))


async def _declared() -> int:
    """What runs without sounding, stopped by its card's declared stop (`stops_now`), at the door every tap takes: how
    many were. A producer is the suspension's, never stopped twice."""
    from nucleo.acts import data_ops
    from widgets import producers, runtime, state_render
    n, sounding = 0, set(producers.all_specs())
    for w in runtime.catalog():
        app = str(w.get("id") or "")
        if not app or app in sounding:
            continue
        for inst, act, _now in state_render.stops_now(app):
            try:
                res = await data_ops.dispatch_and_report(inst, act, {})
                n += isinstance(res, dict) and res.get("ok") is not False and not res.get("error")
            except Exception as e:  # noqa: BLE001 — one card that will not stop never keeps the others running
                logger.warning(f"conversation stops: {inst} did not take its stop {act} ({e!r})")
    return n


def _errands() -> int:
    """Every errand of his in course, cancelled at its own door: the row ends `cancelled`, nothing is deleted."""
    from nucleo.circuit import ledger
    from nucleo.dispatch import control
    ts = ledger.store()
    n = 0
    for r in ts.tasks_where(states=ts.LIVE_STATES, modes=("now",), visible_only=True, limit=50):
        try:
            n += control.cancel_row(str(r.get("id") or ""), outcome=CANCELLED_BY) == "cancelled"
        except Exception as e:  # noqa: BLE001 — one errand that will not stop never keeps the others running
            logger.warning(f"conversation stops: an errand was not cancelled ({e!r})")
    return n
