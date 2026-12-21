"""Open work is keyed by durable row. A live worker adds its dispatch ID."""
from __future__ import annotations

from loguru import logger

RUNNING, WAITING = "running", "waiting"
#: A process whose worker has NOT started: the host has no room for it yet (`workers/envelope`), or it queues behind.
HELD = "held"


def _note(what: str, e: Exception) -> None:
    logger.debug(f"switchboard.board: {what} unread — {type(e).__name__}: {e}")


def open_processes(*, ask_id: str = "") -> list[dict]:
    """Oldest first. Unreadable sources are omitted. An open question takes precedence over a live session."""
    out: dict[str, dict] = {}
    try:
        from nucleo.cli import worker_api
        for a in worker_api.open_asks(**({"ask_id": ask_id} if ask_id else {})):
            key = str(a.get("task_id") or "")
            if key:
                out[key] = {"key": key, "dispatch": "", "title": str(a.get("title") or "")[:160], "state": WAITING,
                            "question": str(a.get("question") or "")[:300], "ask_id": str(a.get("ask_id") or ""),
                            "since": int(a.get("since") or 0), "gen": a.get("gen")}
    except Exception as e:  # noqa: BLE001
        _note("waiting rows", e)
    try:
        from nucleo import dispatch as _d
        for s in _d.pending_summaries() or []:
            rec = _d.get_record(s.get("id"))
            key = str(getattr(rec, "uid", "") or "") or f"session:{s.get('id')}"
            # Prefer the task title. The original turn can include unrelated remarks.
            title = str(getattr(rec, "title", "") or s.get("request") or s.get("heard") or "")[:160]
            item = out.setdefault(key, {"key": key, "title": "", "state": HELD if s.get("held") else RUNNING,
                                        "question": "", "ask_id": "", "since": 0, "phase": str(s.get("phase") or "")[:120]})
            item.update(dispatch=str(s.get("id") or ""), title=item["title"] or title)
    except Exception as e:  # noqa: BLE001
        _note("live sessions", e)
    return sorted(out.values(), key=lambda p: (p["since"] or 0, p["key"]))


def resolve(key, row, selected=None):
    """The bounded board may omit a wait or show its live session alone. Retry by durable question ID."""
    processes = selected if selected is not None else open_processes()
    current = next((p for p in processes if p["key"] == key), None)
    if row and row.get("state") == WAITING and row.get("ask_id"):
        aid = row["ask_id"]
        if not current or current.get("ask_id") != aid:
            return next((p for p in open_processes(ask_id=aid) if p["key"] == key and p.get("ask_id") == aid), None)
    return current


def line(n: int, p: dict) -> str:
    if p["state"] == WAITING:
        state = f"WAITING for his answer to: «{p['question']}»"
    elif p["state"] == HELD:
        state = f"NOT STARTED yet — held until this computer has room{(' (' + p['phase'] + ')') if p.get('phase') else ''}"
    else:
        state = f"running{(' — ' + p['phase']) if p.get('phase') else ''}"
    return f"{n}. «{p['title'] or '(untitled)'}» — {state}"

