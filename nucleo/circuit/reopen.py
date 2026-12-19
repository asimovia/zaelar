"""nucleo/circuit/reopen.py — a task that ended comes back by HIS words, on its own row (INI-078 #5).

`on_words` is the one way back: his words to a task archived a moment ago relaunch the SAME task as a continuation of
its row (`task_uid`) — its sheet, its rows, its sources and its brief are where it left them, his words its feedback.
A change of criteria on a finished task's sheet starts nothing (INI-083 A21): the sheet writes it and says its task
has ended (`ended_task`); whether a row meets the change is judged by a worker, and a worker starts by his word.
"""
from __future__ import annotations

import time

from loguru import logger


def renewed(uid: str) -> float:
    """The latest explicit order after withdrawal. Older answers remain history, including their receipts."""
    from nucleo.circuit import ledger
    return float(ledger.card(uid).get("renewed_at") or 0)


def _row_of(sheet: str, data: dict) -> dict | None:
    """The errand row this sheet belongs to: a named sheet IS its errand's durable id; the shared one names it."""
    from nucleo.circuit import ledger as _ledger
    st = _ledger.store()
    cands = [sheet] if sheet else []
    owner = str((data or {}).get("errand") or "").strip()
    if owner:
        cands += [owner, _ledger.task_uid(owner)]
    for uid in cands:
        if uid and (row := st.task_get(uid)):
            return row
    return None


def _live(uid: str, sheet: str) -> bool:
    try:
        from nucleo import dispatch as _d
        return any(str(getattr(r, "uid", "") or "") == uid or (sheet and str(getattr(r, "sheet", "") or "") == sheet)
                   for r in list(_d._SESSIONS.values())
                   if str(getattr(r, "status", "") or "") in _d.LIVE_SESSION_STATES)
    except Exception as e:  # noqa: BLE001 — unreadable registry: the row's state decides alone
        logger.debug(f"reopen: live sessions unreadable: {e!r}")
        return False


def finished(row: dict | None, sheet: str = "") -> bool:
    from nucleo.circuit import ledger      # the one importer of the task store (memory boundary ratchet)
    return bool(row) and str(row.get("state") or "") not in ledger.store().LIVE_STATES and not _live(str(row.get("id") or ""), sheet)


#: What a criteria change answers when the sheet's task has ENDED (INI-083 A21): written, nothing judged.
_ENDED_NOTE = ("written on the sheet; its task has ended, so no row was judged against it — his word to that task "
               "(`task_say`) brings it back to apply it")


def ended_task(sheet: str, data: dict | None = None) -> dict:
    """`{task_ended, note}` when `sheet` belongs to a FINISHED task, else `{}`: what a sheet says when a change lands
    after its task ended. A reader only — a sheet's door starts no worker; his word brings it back (`on_words`)."""
    try:
        row = _row_of(sheet, data or {})
        return {"task_ended": str(row["id"]), "note": _ENDED_NOTE} if finished(row, sheet) else {}
    except Exception as e:  # noqa: BLE001
        logger.debug(f"reopen: the sheet's task unreadable: {e!r}")
        return {}


def _relaunch(row: dict, note: str, src: str, lines: list[str], *,
              sheet: str = "", brief: bool = False, renewed_at: float = 0) -> int:
    """The SAME task relaunched as a continuation of its row (`task_uid`): its brief reused, `note` its new words; a
    task of the queue archived a moment ago is reopened by the ledger's continuation door. The new task id, or 0."""
    uid = str(row["id"])
    from nucleo.acts import errand as _esc
    from nucleo.cli.worker_api_resume import context_for     # the row read as a resumption reads it: one reader
    ctx = {k: v for k, v in context_for(row, {}, src).items() if k != "resume"}   # …a new session, not that one
    if renewed_at:
        ctx.update(renewed_at=renewed_at, origin="conversation", said=lines[0])
    tid = _esc.escalate_to_slowbrain(
        str(row.get("goal") or row.get("title") or "") + note,
        context={**ctx, "kind": str(row.get("kind") or "research"), "trace": str(row.get("trace_id") or ""),
                 "sheet": str(row.get("sheet") or sheet or ""), **({"resume": {"brief_task": uid}} if brief else {})})
    _event("🔁 reopen: the finished task is reopened" if tid else "🧾 reopen: the relaunch was refused", uid, lines,
           tid=tid)
    return int(tid or 0)


def on_words(row: dict, words: str) -> int:
    """His words to a task archived a moment ago (OPEN lists it by #n, INI-078 #5): the SAME task, reopened on its row
    with what it kept, his words its feedback. The relaunched task id, or 0. Never raises."""
    try:
        from nucleo.circuit import ending
        said = " ".join(str(words or "").split())
        withdrawn = ending.refused(row)
        if not withdrawn:
            said = said[:600]
        from nucleo.workers import brief as _brief
        brief = _brief.load(str(row["id"]))
        if brief is not None and said:              # its NEXT ROUND, by its row: his words are why (`brief.expand`)
            _brief.save(str(row["id"]), _brief.expand(brief, note=said))
        from nucleo.cli.worker_api_asks import _held_undecided
        from nucleo.workers import task_record
        from nucleo.workers.prompts.catalog import words as _words
        renewed_at = time.time() if withdrawn else 0
        task_record.said(str(row["id"]), said)      # his words to a task are on its row, whichever state it was in
        held = _held_undecided(str(row["id"]))      # what its question held and he never decided: that very call
        note = ("\n\n[HARNESS] He came back to this task, which had ended, and says: «" + said + "». Do what he asks "
                "on what it already has — its sheet, its rows, its sources: what is done stays done."
                + (" The act it was about to do, held for his confirmation and never decided — that call, as it was: "
                   + __import__("json").dumps(held.get("payload") or {}, ensure_ascii=False)[:1200] + ". "
                   + _words("confirm_step") if held else ""))     # the one wording of the confirmation step
        if renewed_at:
            from nucleo.circuit import asker
            from nucleo.cli.worker_api_resume import declined_act
            last = asker.artefact(str(row["id"]))
            if last.get("declined") and last.get("retained"):
                note += " The previously declined act, for reference only: " + declined_act(last)
            note += (" Previous instructions and answers are history only. Use his new order, check existing receipts "
                     "and apply current consent before acting. " + _words("confirm_step"))
        return _relaunch(row, note, "words_reopen", [said], renewed_at=renewed_at, brief=brief is not None)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"reopen: his words not handed to the finished task: {type(e).__name__}: {e}")
        return 0


def _event(label: str, uid: str, lines: list[str], tid: int = 0) -> None:
    try:
        from voice.observer import emit
        emit("task", label, role="system", text=" · ".join(lines)[:240],
             extra={"uid": uid, "cat": "circuit", **({"id": str(tid)} if tid else {})})
    except Exception as e:  # noqa: BLE001
        logger.debug(f"reopen: event not emitted: {e!r}")
