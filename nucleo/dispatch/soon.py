"""Marshal registry operations to the owning loop. A row survives its live session."""
from __future__ import annotations

from loguru import logger

from nucleo import consequence


def _resolve(which: str, *_a, expected="", **_k) -> list[str]:
    from nucleo import dispatch
    if expected:
        return [which] if getattr(dispatch.get_record(which), "uid", "") == expected else []
    return dispatch.resolve_sessions(which)


@consequence.door("worker.inject")
def inject_soon(which: str, message: str, *, his: bool = False, expected: str = "") -> bool:
    """Record addressed operator input before scheduling. A sleeping loop cannot lose the pending review."""
    from nucleo import dispatch
    from nucleo.dispatch import control
    from nucleo.workers import task_record
    row = control._open_row(which) if his and not expected else None
    rec = dispatch.get_record(which) if expected else None
    uid = getattr(rec, "uid", "") if expected else (row or {}).get("id")
    # The listener assigns a row before publication. A provisional session cannot acknowledge input.
    if expected and (not uid or expected != uid):
        return False
    source = "operator" if his else "system"
    line = task_record.said(uid, message, source) if uid else None
    if (uid and not line) or (his and not (row or rec)):
        return False
    if (loop := dispatch._LOOP) is None:
        return bool(line)
    def notify():
        if rec and dispatch.get_record(which) is not rec:
            return  # the next session reads the outstanding line from its row
        if row:
            if current := control._open_row(uid):
                loop.create_task(control.to_row(current, message, his=True, line=line))
        else:
            loop.create_task(control._push(which, rec, message, source, line) if rec else dispatch.inject(which, message))
    try:
        loop.call_soon_threadsafe(notify)
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning(f"inject_soon({which!r}): could not reach the registry loop: {e!r}")
        return bool(line)


def his_words_may_reach_an_errand() -> bool:
    return not consequence.reached("widget.data", "music")


def relay_his_words(which: str, words: str, *, expected: str = "") -> bool:
    """Relay operator words through the owner check. System notes use inject_soon directly."""
    from nucleo import dispatch
    if not his_words_may_reach_an_errand():
        __import__("voice.observer", fromlist=["emit"]).emit(
            "brain", "🃏 his words stay with the app that owns the turn — not relayed to the errand", role="system",
            text=f"{which}: {words}"[:160], extra={"cat": "flash", "kind_diag": "relay_refused", "to": which})
        return False
    return bool(dispatch.inject_soon(which, words, his=True, expected=expected))


@consequence.door("worker.settle", neutral=_resolve)
def settle_soon(which: str, words: str) -> list[str]:
    """Keep the outcome and end the selected sessions as settled."""
    from nucleo import dispatch
    for t in dispatch.resolve_sessions(which):
        if (r := dispatch.get_record(t)) is not None:
            r.settled = r.result_summary = " ".join(str(words or "").split())[:400]
    return cancel_soon(which)


@consequence.door("worker.stop", neutral=_resolve)
def cancel_soon(which: str, *, expected: str = "") -> list[str]:
    from nucleo import dispatch
    tids = _resolve(which, expected=expected)
    waiting = [] if expected else _rows_only_waiting(which)
    # A session key can be reused before the callback runs. Cancel the selected rows, never their replacements.
    targets = [(t, r, getattr(r, "uid", "")) for t in tids if (r := dispatch.get_record(t))
               and (not expected or r.uid == expected)]
    if dispatch._LOOP is not None and (targets or waiting):
        def _do():
            from nucleo.dispatch import control
            for t, r, uid in targets + [("", None, uid) for uid in waiting]:
                try:
                    if uid:
                        control.cancel_row(uid, outcome=str(getattr(r, "result_summary", "") or ""))
                    elif r and dispatch.get_record(t) is r and not getattr(r, "uid", ""):
                        dispatch.cancel_session(t)
                except Exception as exc:  # noqa: BLE001 — independent rows still receive the stop
                    logger.warning(f"cancel_soon: row stop failed ({type(exc).__name__})")
        try:
            dispatch._LOOP.call_soon_threadsafe(_do)
        except Exception as e:  # noqa: BLE001 — fire-and-forget, but never in silence
            logger.warning(f"cancel_soon({which!r}): could not reach the registry loop: {e!r}")
            return []
    return [t for t, _, _ in targets] + waiting


def _rows_only_waiting(which: str) -> list[str]:
    """A global stop includes uncarried rows waiting for an answer or quota."""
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
