"""At boot, the queue takes back what a restart left (INI-078 spec §1 and §3).

  · his live worker commissions written before the queue existed become tasks of it (`owner='worker'`, a number, and
    their creation order) — once: a row already in the queue is left as it is;
  · a task that was RUNNING when the process ended goes back to the head of its lane (`back`, by the pulse) — nothing
    says «interrupted by a restart»: it is the same task, resumed; one whose act went and whose receipt was being
    followed is followed again from its row's end state (`send_receipt.follow_again`), and its receipt ends it;
  · the message draft that was open comes back from its row, waiting for his yes (`send/row.restore`);
  · every worker task still pending is resumed BY ID on its own row (its brief reused, its sheet kept), and waits
    for its turn like any other; a task waiting for his answer stays waiting — his answer resumes it.

This is the ONE relauncher of a boot: only rows of the queue are resumed, by id. A session that was no task of the
queue is not brought back; its row, if it left one live, is the sweep's (`queue/sweep`).
"""
from __future__ import annotations

from loguru import logger

from nucleo import queue as _q

#: what a worker commission's row is: his (visible), now, alive — the rows the queue adopts at boot
_LIVE = ("pending", "running", "waiting")
_INLINE = "inline"     #: a one-step request's row (`request.model.KIND`): its own door ends it, never a worker


def adopted() -> list[str]:
    """His live worker rows that are not tasks of the queue yet, adopted in their creation order. Their ids."""
    from nucleo.circuit import ledger
    out = []
    for r in ledger.store().tasks_where(states=_LIVE, modes=("now",), visible_only=True, limit=500):
        if r.get("owner") or str(r.get("kind") or "") == _INLINE or not ledger.is_visible(
                kind=str(r.get("kind") or ""), origin=str(r.get("origin") or "voz")):
            continue                              # a one-step request waiting for his yes is no worker commission
        tid = _q.add("worker", str(r.get("title") or ""), goal=str(r.get("goal") or ""), kind=str(r.get("kind") or ""),
                     origin=str(r.get("origin") or "voz"), trace=str(r.get("trace_id") or ""), task_id=str(r["id"]))
        if tid and r.get("state") == "waiting":       # it was waiting for him: it still is
            _q.signal(tid, "start", by="pulse")
            _q.signal(tid, "wait", by="pulse", ask=str(r.get("ask") or ""), ask_id=str(r.get("ask_id") or ""),
                      waiting_for=str(r.get("waiting_for") or ""), deadline=r.get("deadline"))
        if tid:
            out.append(tid)
    return out


def at_boot(*, schedule: bool = True, delay: float | None = None) -> dict:
    """Adopt, put back, relaunch. Never raises: a boot that could not take the queue back still starts."""
    plan = {"adopted": [], "back": [], "relaunched": [], "ended": []}
    try:
        plan["adopted"] = adopted()
        _per_row(plan, _q._store().queue_rows("send"), _old_send)   # the old message lane: a worker's task now (T2b)
        _per_row(plan, [r for r in _q._store().queue_rows("worker") if r.get("state") == _q.RUNNING], _put_back)
        pending = [r for r in _q._store().queue_rows("worker") if r.get("state") == _q.PENDING]
        plan["relaunched"] = [str(r["id"]) for r in pending]
        if schedule and pending:
            _resume_later(plan["relaunched"], RESUME_DELAY_S if delay is None else float(delay))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"queue: the boot could not take the queue back ({e!r})")
    if any(plan.values()):
        logger.info(f"queue at boot: {len(plan['adopted'])} adopted, {len(plan['back'])} back, "
                    f"{len(plan['relaunched'])} relaunched")
    return plan


#: Room for the escalation listener to be subscribed and for the boot to breathe before the rows are resumed.
RESUME_DELAY_S = 6.0


def _resume_later(uids: list[str], delay: float) -> None:
    """The pending rows are resumed BY ID, each on its own row, through the one resume door (`resume_soon`): what the
    row keeps — its kind, its sheet, what its start passed, its brief, his sentence — comes back from the row."""
    import asyncio

    async def _later() -> None:
        await asyncio.sleep(max(0.0, delay))
        from nucleo.cli.worker_api_resume import resume_soon
        for uid in uids:
            tid = resume_soon(uid, {}, src="boot", fresh=True)
            logger.info(f"queue at boot: row {uid} resumed by id → {tid}")
    try:
        asyncio.create_task(_later(), name="nucleo:queue-boot-resume")
    except RuntimeError:        # no running loop (a script, a test): the plan is returned, nothing is resumed
        logger.warning("queue at boot: no loop; nothing is resumed (plan returned)")


def _per_row(plan: dict, rows: list[dict], step) -> None:
    """One row's recovery at a time (W8): a row that fails is said with its id and left as it was — a running one is
    then the sweep's (`queue/sweep`) — and never stops the others'."""
    for r in rows:
        try:
            step(plan, r)
        except Exception as e:  # noqa: BLE001
            plan.setdefault("failed", []).append(str(r.get("id") or ""))
            logger.warning(f"queue: the boot could not take back {r.get('id')} ({e!r}) — the sweep reads it")


def _old_send(plan: dict, r: dict) -> None:
    if r.get("state") not in _q.ARCHIVED and _q.signal(str(r["id"]), "cancelled", by="pulse", outcome=SEND_LANE_GONE):
        plan["ended"].append(str(r["id"]))


def _put_back(plan: dict, r: dict) -> None:
    from nucleo.request import send_receipt
    if r.get("phase") == _q.FOLLOWING and send_receipt.follow_again(str(r["id"])):
        plan.setdefault("followed", []).append(str(r["id"]))   # its act went: its receipt is followed again
    elif _q.signal(str(r["id"]), "back", by="pulse"):
        plan["back"].append(str(r["id"]))


def _store():
    from nucleo.circuit import ledger
    return ledger.store()


#: what an open row of the old message lane ends saying at boot (CRIT-T2b): it was never sent
SEND_LANE_GONE = "not sent: a message is a task now — ask for it again"
#: what the archive of a list says: several things asked at once are several tasks now (INI-078, Q-7)
LISTS_GONE = "las listas ya no existen"


def lists_retired() -> int:
    """Archive every LIVE task list a restart finds, with its steps: one short pill per list, then the rows go.

    There are no lists any more (INI-078, Q-7): several things asked at once are several independent tasks, so a list
    nothing runs would sit in his column for good. Run at boot; idempotent, since an archived row is gone. Returns how
    many lists went; the rows go with their artifacts (a list's steps, never a result he paid for). Never raises."""
    n = 0
    for row in _store().tasks_of_kind("lista", _store().LIVE_STATES):
        uid = str(row.get("id") or "")
        try:
            from memory import api as _memory
            _memory.write(f"{str(row.get('title') or row.get('goal') or uid)[:160]}: {LISTS_GONE}", kind="task",
                          level="short", importance=0.3, ttl_days=7,
                          meta={"task_id": uid, "owner": "", "state": "cancelled", "trace": row.get("trace_id") or ""})
        except Exception as e:  # noqa: BLE001 — a pill that could not be written does not keep a dead list alive
            logger.debug(f"queue: the pill of the retired list {uid} was not written ({e!r})")
        for step in _store().tasks_children(uid):
            _store().task_forget(step["id"])
        _store().task_forget(uid)
        n += 1
    return n
