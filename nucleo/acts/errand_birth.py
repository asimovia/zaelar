"""Create the row in its original turn. An ordered writer keeps birth ahead of withdrawal.
A worker relay must adopt its existing row while it still owns the transfer.
"""
from __future__ import annotations

from loguru import logger

from nucleo.runtime_ids import next_seq as _next_seq

def whole_request(text: str, *, part: bool = False) -> str:
    """Restore a cut request only for a turn fragment, never for a separately routed part."""
    text = str(text or "").strip()
    if part or not text:
        return text
    try:
        from nucleo import matching
        from nucleo import turn_marks
        from voice import trace as _trace
        joined, tail = turn_marks.cut_of(_trace.current())
        flat = lambda s: " ".join(matching.norm_text(s).split())   # noqa: E731
        if joined and flat(joined) != flat(text) and (
                not matching.content_words(text) or flat(text) == flat(tail) or flat(joined).endswith(flat(text))):
            return joined
    except Exception as e:  # noqa: BLE001 — no mark to read: the words as given
        logger.debug(f"escalate: no whole request for the turn ({e!r})")
    return text


_ROWS = None   # ONE writer for the rows a turn's errand writes: in order (birth before its end), off the turn's path


def row_write(fn, *args) -> None:
    """Hand a durable-row write of a turn's errand to the one ordered writer: the turn never waits on the store."""
    global _ROWS
    if _ROWS is None:
        from concurrent.futures import ThreadPoolExecutor
        _ROWS = ThreadPoolExecutor(max_workers=1, thread_name_prefix="errand-rows")
    _ROWS.submit(fn, *args)


def rows_settled(timeout: float = 5.0) -> None:
    """Wait until every row handed to the writer is written (a reader that must see them, a test)."""
    if _ROWS is not None:
        _ROWS.submit(lambda: None).result(timeout=timeout)


def born(request: str, ctx: dict | None = None) -> tuple[int, str]:
    """Return dispatch and row ids immediately. Queue the write ahead of all later changes."""
    from nucleo.circuit import ledger as _ledger
    tid = _next_seq("escalate.task")
    row_write(_ledger.born, tid, whole_request(request), dict(ctx or {}))
    return tid, _ledger.task_uid(tid)




def adopt_relay(payload, rec, halted, unrowed):
    """Only the current transfer can adopt the row or close it on refusal."""
    from nucleo import circuit, dispatch, queue
    from nucleo.circuit import ledger
    from nucleo.request import send_receipt
    from i18n.langs import words
    uid, ctx = rec.uid, payload["context"]
    with queue._lock:
        row = ledger.get(uid) or {}
        if queue.deferred.get(uid) is not payload or send_receipt.owns_the_verdict(uid):
            return "deferred"
        queue.deferred.pop(uid, None)
        live = row.get("state") in (queue.RUNNING, queue.PENDING)
        if not live and not (ctx.get("src") == "web_resume" and row.get("state") == "failed"):
            return "deferred"
        if halted:
            if live:
                circuit.settle(row=uid, state="failed", why="retry_refused", outcome=words("circuit.gave_up"))
            return "stopped"
        try:
            ledger.opened(rec, ctx)
        except Exception as exc:  # noqa: BLE001
            unrowed(rec.task_id, "", exc)
        # Reopening and recording progress are separate writes. The resulting row decides.
        if (ledger.get(uid) or {}).get("state") not in (queue.RUNNING, queue.PENDING):
            return "deferred"
        dispatch._SESSIONS[rec.task_id] = rec
        return ""
