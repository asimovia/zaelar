"""The pulse's slower revisits (the harness, abandoned flows) and the phrases it speaks with."""
from __future__ import annotations

from loguru import logger



class FlowsPulse:
    @staticmethod
    def _revive_turns() -> None:
        """INI-103-T2 — the pulse is the one piece that revives a conversation's turn: each beat, every live
        conversation gives back a run whose model went silent too long, or a turn left pending (`Conversation.revive`,
        in the conversation's own thread). It never closes a request and never touches what waits for him."""
        try:
            from nucleo.conversation_host import sessions
            for rt in sessions.runtimes():
                if rt.alive() and rt.conv is not None:
                    rt.submit(lambda conv: conv.revive())
        except Exception as e:  # noqa: BLE001 — a beat that cannot revive leaves it for the next beat
            logger.debug(f"pulse: turns not revived ({e!r})")

    async def _supervise_harness(self, now: float) -> None:
        """V2-660 — re-verify the open errand goals against the product's own state: a goal a worker (or a
        later turn) met is CLOSED here with an event, an expired one is retired. No voice: the delivery
        that met it already announced itself (V2-644); this is the ledger catching up, not a second mouth."""
        try:
            from nucleo.circuit import harness
            if harness.open_goals(now):
                await harness.sweep(now)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"harness sweep skipped: {e}")
        # V2-776 L3 — the circuit's ledger (inline actions and errands alike), re-verified here; met ones close
        # with their event. No voice: the ending that meets a spec speaks for itself.
        try:
            from nucleo import circuit as _circuit
            _circuit.tick(now)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"circuit tick skipped: {e}")

    async def _supervise_stale_flows(self, now: float) -> None:
        """Closes a CONVERSATIONAL flow the operator started and then walked away from (2026-08-16, operator
        request after a diagnosed real incident — the observability viewer kept showing several "en curso" flows from a
        session the operator had abandoned minutes earlier). `_maybe_close_flow` (the per-turn path of the old
        voice turn, `voice/engine/llm/providers/nucleo.py`) only ever got ONE chance to close a flow, right when its own
        turn finished; if that turn correctly deferred (an accumulator chain, a pending confirmation, a live
        worker), nothing EVER revisited the decision once those conditions cleared on their own. This is that
        revisit — on a slow, deliberately-throttled timer, never the 1Hz tick itself (a real SQL query, not
        RAM bookkeeping).

        Invariant demanded by the operator, verbatim: "if it is an active search that keeps a Brain Worker
        running, it must NEVER be closed until it finishes — the ball is in the people's court." `dispatch.has_live_trace` is checked FIRST and is the one condition that can NEVER be
        overridden by staleness, no matter how long it runs."""
        if now - self._last_stale_flow_check < self._stale_flow_check_every_s:
            return
        self._last_stale_flow_check = now
        try:
            from observability import identity, flows as _obs_flows
            from nucleo import dispatch as _disp_stale
            from nucleo.cli import worker_api as _wapi_stale
            from voice import trace as _trace_stale
            from voice.observer import emit as _emit_stale

            sid = identity.session_info().get("session_id")
            if not sid:
                return
            confirm_trace_ids = {a["trace"] for a in _wapi_stale.open_asks()}
            for f in _obs_flows.flows(limit=200, session_id=sid):
                corr_id = str(f.get("corr_id") or "")
                if not corr_id or f.get("ended_events"):
                    continue                                       # no trace, or already explicitly closed
                last_ms = float(f.get("last_ms") or 0)
                age = now - last_ms / 1000.0
                if age < self._stale_flow_secs:
                    continue                                       # still within the grace window
                if _disp_stale.has_live_trace(corr_id):
                    continue                                       # a live worker is NEVER closed due to time
                if corr_id in confirm_trace_ids:
                    continue                                       # a row waits for his answer
                with _trace_stale.scope(corr_id):
                    _emit_stale("flow", "end", role="system",
                                extra={"ok": True, "reason": "stale_no_input", "idle_s": int(age)})
        except Exception as e:  # noqa: BLE001 — a failure here never brings down the loop
            logger.warning(f"loop: supervise_stale_flows failed (ignored): {e}")

    @staticmethod
    def _lang():
        """The active language catalog (`voice.engine.core.langs`): what the pulse says is in his language, always."""
        from voice.engine.core import langs
        return langs.current_language()

    async def _deliver_keyed(self, title: str, text: str, key: str = "", task_id: str = "", ask_id: str = "",
                             detail: dict | None = None):
        """Adapt short injected signatures before delivery. A failure after a side effect must never replay it."""
        import inspect
        kw = {k: v for k, v in dict(key=key, task_id=task_id, ask_id=ask_id, detail=detail).items() if v}
        try:
            inspect.signature(self._deliver).bind(title, text, **kw)
        except TypeError:
            kw = {}
        return await self._deliver(title, text, **kw)

    def _say(self, template: str, **kw) -> str:
        """SPOKEN phrase initiated proactively (worker questions, a silent worker…) in the ACTIVE language — never a
        fixed f-string (V2 fix 2026-07-23: `voice.proactive.notify`/`_deliver` speak exactly what they receive,
        without passing through an LLM turn that could re-localize it)."""
        return getattr(self._lang(), template).format(**kw)
