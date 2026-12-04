"""nucleo/dispatch/row_tab.py — the browser tab a task drives is the TASK's, as its sheet and its work folder are.

A session gets a tab when it starts (`prepare._prepare_web`); the next session of the same row — his answer to its
question, a relay — goes on in that same tab and page, never in a blank one that belongs to no task.
"""
from __future__ import annotations

from loguru import logger

#: The row slot of the tab a task's sessions drive.
SLOT = "nav_task"


def keep(rec, tid: str) -> None:
    """Note on the task's row which tab its session drives."""
    try:
        from nucleo.circuit import ledger
        if (uid := str(getattr(rec, "uid", "") or "")):
            ledger.store().artifact_put(uid, SLOT, {"id": str(tid)})
    except Exception as e:  # noqa: BLE001 — unkept: the next session opens its own tab
        logger.debug(f"dispatch: the row's tab not kept ({e!r})")


def of(rec) -> str:
    """The tab the task of `rec` already drives ("" when none): what a session that continues a row starts on."""
    try:
        from nucleo.circuit import ledger
        uid = str(getattr(rec, "uid", "") or "")
        return str((ledger.store().artifact_get(uid, SLOT) or {}).get("id") or "") if uid else ""
    except Exception as e:  # noqa: BLE001
        logger.debug(f"dispatch: the row's tab unread ({e!r})")
        return ""
