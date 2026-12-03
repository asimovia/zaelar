"""The host's tasks for the conversation: the `Tasks` port of a switched session (V2-941 Q2).

  · `order` keeps the ROW of an order that outlived its run — an act of it was held by his voice, so its batch went
    back to the conversation's inbox. ONE row per order, in the queue's `manager` lane, keyed by its trigger: born
    `pending` when held (his words, its entries, a life of the conversation's own bounds as the pulse's backstop),
    `start` when its batch runs again, and its end through `circuit.settle` when the conversation closes its last
    request. The row is his view of the order — the board, `#n`, his cancel; its life is the inbox's.
  · `cancel` is the screen's cancel of a task by id: the one cancel door (`dispatch.control.cancel_row`).
  · his cancel of a `manager` row reaches the conversation by the `task.ended` seam: the order's entries still waiting
    are dropped and its requests close — whoever ended the row (his button, his stop, the pulse's expiry).
The `manager` lane has no gate of its own: its carrier is the inbox's batch, and the inbox already holds a batch while
his voice is open."""
from __future__ import annotations

import time

from loguru import logger

#: the lane of an order that outlived its run
LANE = "manager"
#: a row's id from its order's key (the trigger's envelope id): one row per order
PREFIX = "m-"


class HostTasks:
    def cancel(self, account: str, task_id: str) -> bool:
        from nucleo.dispatch import control
        return control.cancel_row(control.row_of(task_id) or task_id) == "cancelled"

    def order(self, account: str, key: str, state: str, *, words: str = "", env_ids: tuple = (),
              lives_ms: int = 0, why: str = "") -> None:
        from nucleo import circuit, queue
        tid = PREFIX + str(key)
        row = queue._store().task_get(tid)
        lives = int(time.time() + lives_ms / 1000.0) if lives_ms else None
        if state == "held":
            words = str(words or "").strip()
            if row is None or row.get("state") in queue.ARCHIVED:
                queue.add(LANE, words[:120], goal=words, kind="order", task_id=tid, lives_until=lives, surface="voz",
                          visible=True, progress={"env_ids": list(env_ids)})
            else:
                if row.get("state") == queue.RUNNING:
                    queue.signal(tid, "back", by="owner")
                queue.signal(tid, "progress", by="owner", title=words[:120], lives_until=lives,
                             progress={**(row.get("progress") or {}), "env_ids": list(env_ids)})
        elif state == "start":
            if row is not None and row.get("state") == queue.PENDING:
                queue.signal(tid, "start", by="owner", lives_until=lives)
        elif row is not None and row.get("state") not in queue.ARCHIVED:
            circuit.settle(row=tid, state=state, outcome=str(why or state)[:400])


def _on_bus(ev: dict) -> None:
    """`task.ended` of a `manager` row ended `cancelled`: the conversation drops what of it still waits."""
    if not isinstance(ev, dict) or ev.get("topic") != "task.ended":
        return
    p = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    tid, state = str(p.get("task_id") or ""), str(p.get("state") or "")
    if state != "cancelled" or not tid.startswith(PREFIX):
        return
    try:
        from nucleo import queue
        from nucleo.conversation_host import boot, sessions
        row = queue._store().task_get(tid) or {}
        rt = sessions.get(boot.account())
        if row.get("owner") != LANE or rt is None:
            return
        from conversation.manager import hold
        env_ids = tuple((row.get("progress") or {}).get("env_ids") or ())
        rt.submit(lambda conv: hold.cancel_order(conv, tid[len(PREFIX):], env_ids))
    except Exception as e:  # noqa: BLE001 — a row already ended; what waits is closed by the conversation's own bounds
        logger.warning(f"conversation: the cancelled order {tid} not handed to the conversation ({e!r})")


def subscribe() -> None:
    """Arm the `task.ended` sink. Idempotent; a sink does not survive `bus.reset()`, so the boot re-arms it."""
    try:
        import bus
        bus.add_sink(_on_bus)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"conversation: task.ended sink not armed — {type(e).__name__}: {e}")
