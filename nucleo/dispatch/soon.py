"""The SYNCHRONOUS entries into the worker registry, marshalled to the server loop that owns it (§v3·D/O).

A caller off the registry's loop calls these and never awaits them. Moved out of the dispatch facade (refactor2710-01)
when they became consequence doors: `dispatch` re-exports them under their historical names, and every name they read
from the registry is read through it at call time, so a patch on `dispatch` still governs them.
"""
from __future__ import annotations

import contextvars

from loguru import logger

from nucleo import consequence


def _resolve(which: str, *_a, **_k) -> list[str]:
    from nucleo import dispatch
    return dispatch.resolve_sessions(which)


@consequence.door("worker.inject")
def inject_soon(which: str, message: str, *, his: bool = False) -> None:
    """Fire-and-forget: inject into the session(s) — or the task row — of `which`, on the owning loop. NEVER awaited in
    the turn. `his`: his words (`relay_his_words`), which may bring a row nobody carries back; ours never do."""
    from nucleo import dispatch
    if dispatch._LOOP is None:
        return
    try:
        # in OUR context (its trace): the injection keeps whose turn sent it — run_coroutine_threadsafe would drop it
        dispatch._LOOP.call_soon_threadsafe(dispatch._LOOP.create_task, dispatch.inject(which, message, his=his),
                                            context=contextvars.copy_context())
    except Exception as e:  # noqa: BLE001 — fire-and-forget, but never in silence
        logger.warning(f"inject_soon({which!r}): could not reach the registry loop: {e!r}")


def his_words_may_reach_an_errand() -> bool:
    """A card his words already acted on (the widget or music doors this request went through, `consequence.reached`)
    owns them: the errand running behind it is neither steered nor stopped (V2-831 T-19)."""
    return not consequence.reached("widget.data", "music")


def relay_his_words(which: str, words: str) -> bool:
    """THE door for HIS sentence into a running errand, whatever the route (the steer, the promise's refinement, the
    manager's `task_say`, part by part, a refinement escalation): refused when a card owns the turn — the ONE owner
    rule (`his_words_may_reach_an_errand`, V2-831 T-19). True when it was sent. Our own notes to a worker use `inject_soon`."""
    from nucleo import dispatch
    if not his_words_may_reach_an_errand():
        __import__("voice.observer", fromlist=["emit"]).emit(
            "brain", "🃏 his words stay with the app that owns the turn — not relayed to the errand", role="system",
            text=f"{which}: {words}"[:160], extra={"cat": "flash", "kind_diag": "relay_refused", "to": which})
        return False
    dispatch.inject_soon(which, words, his=True)
    return True


@consequence.door("worker.settle", neutral=_resolve)
def settle_soon(which: str, words: str) -> list[str]:
    """His decision MET the errand's goal (`stop.settled_by`): it ends as done with his words as its outcome — the
    sheet keeps its rows and the process line names his pick — instead of a cancellation. Returns the ids it ends."""
    from nucleo import dispatch
    for t in dispatch.resolve_sessions(which):
        if (r := dispatch.get_record(t)) is not None:
            r.settled = r.result_summary = " ".join(str(words or "").split())[:400]
    return cancel_soon(which)


@consequence.door("worker.stop", neutral=_resolve)
def cancel_soon(which: str) -> list[str]:
    """Fire-and-forget: resolve `which` and STOP it on the owning loop, through the row's ONE cancel door
    (`control.cancel_row` — the screen's button and the switchboard's stop end there too): the worker is signalled and
    killed past its grace and the row ends `cancelled`. «Everything» also closes the rows that only WAIT on his answer
    (no live session: the registry does not list them). Returns what it is about to stop (for the voice). Closed, it
    still names them: the turn says what it would have stopped."""
    from nucleo import dispatch
    tids = dispatch.resolve_sessions(which)   # a dict read (cheap); the real cancellation goes to the owning loop
    waiting = _rows_only_waiting(which)
    if dispatch._LOOP is not None and (tids or waiting):
        def _do():
            from nucleo.dispatch import control
            for t in tids:
                r = dispatch.get_record(t)
                uid, why = str(getattr(r, "uid", "") or ""), str(getattr(r, "result_summary", "") or "")
                if not (uid and _ends_row(control, uid, why)):
                    dispatch.cancel_session(t)          # a session with no row yet
            for uid in waiting:
                _ends_row(control, uid, "")
        try:
            dispatch._LOOP.call_soon_threadsafe(_do)
        except Exception as e:  # noqa: BLE001 — fire-and-forget, but never in silence
            logger.warning(f"cancel_soon({which!r}): could not reach the registry loop: {e!r}")
    return tids + waiting


def _ends_row(control, uid: str, why: str) -> bool:
    try:
        return control.cancel_row(uid, outcome=why or "stopped by his word") == "cancelled"
    except Exception as e:  # noqa: BLE001 — no row to end: the caller stops the session itself
        return bool(logger.debug(f"cancel_soon: row {uid} not ended by its door — {e!r}"))


def _rows_only_waiting(which: str) -> list[str]:
    """«Everything»: the rows that wait with no live session — on his answer, or for the quota's reset — a stop of all
    closes them too."""
    from nucleo import dispatch
    q = dispatch._norm(which)
    if q and not dispatch._ALL_RE.search(q):
        return []
    try:
        from nucleo.cli import worker_api
        live = {str(getattr(dispatch.get_record(t), "uid", "") or "") for t in dispatch._live_keys()}
        from nucleo.circuit import ledger       # …and the rows that wait for the quota's reset: work he stops too
        quota = [str(r["id"]) for r in ledger.store().tasks_where(states=("waiting",), visible_only=False,
                                                                 waiting_for=ledger.QUOTA)]
        asks = [str(a.get("task_id") or "") for a in worker_api.open_asks()]
        return [u for u in dict.fromkeys(asks + quota) if u and u not in live]
    except Exception as e:  # noqa: BLE001
        return logger.debug(f"cancel_soon: waiting rows unread — {e!r}") or []
