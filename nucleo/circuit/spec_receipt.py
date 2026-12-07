"""The RECEIPT an end state declares (`spec.RECEIPT`: the artefact slot a door writes when its act is done) — owed
until written after the row's end state was born, and what it measured rules the row's end. Split from `spec` by
concern (INI-083 N11); `spec` re-exports every name."""
from __future__ import annotations

from loguru import logger


def _spec():
    from nucleo.circuit import spec          # read at call time: `spec` re-exports this module
    return spec


def receipt_owed(uid: str, done_when: dict | None) -> str:
    """Why the receipt this end state declares is missing, or "": its slot on row `uid`, written after it was born."""
    slot = str((done_when or {}).get(_spec().RECEIPT) or "") if isinstance(done_when, dict) else ""
    if not slot:
        return ""
    try:
        from nucleo.circuit import ledger
        got = ledger.store().artifact_get(uid, slot) if uid else None
    except Exception as e:  # noqa: BLE001 — unread: owed, the row is not done on a receipt nobody read
        logger.debug(f"spec: the receipt {slot} of {uid} unread — {e!r}")
        got = None
    born = float((_spec().of_task(uid) or {}).get("born") or 0)
    if isinstance(got, dict) and float(got.get("at") or 0) >= born:
        return ""
    return f"the receipt «{slot}» its end state needs was not written after this task began"


def by_receipt(uid: str, done_when: dict | None) -> tuple[str, str] | None:
    """The end read off the receipt THIS row's door wrote, when it carries what that door measured (`criteria`: id →
    status of the cut it installed) — never the widget as it stands now, which may be the copy it started from or
    another row's cut (INI-083 N11). None when the receipt measured nothing: the end state is read as before."""
    slot = str((done_when or {}).get(_spec().RECEIPT) or "") if isinstance(done_when, dict) else ""
    try:
        from nucleo.circuit import ledger
        got = ledger.store().artifact_get(uid, slot) if uid and slot else None
    except Exception as e:  # noqa: BLE001 — unread: judged as before
        logger.debug(f"spec: the receipt {slot} of {uid} unread — {e!r}")
        return None
    measured = got.get("criteria") if isinstance(got, dict) else None
    if not isinstance(measured, dict) or not measured:
        return None
    left = [i for i, status in measured.items() if status != "met"]
    return ("unmet", f"not met in the cut this task installed: {', '.join(left)}") if left else ("met", "")


def withdrawn(uid: str, done_when: dict | None) -> bool:
    """His «no» withdrew this end: he declined the act that writes ITS receipt (the act's declared `writes`, by
    identity), after the end was last born. A no to another act of the row, or one older than a reopen, withdraws
    nothing (INI-083 N11 R1)."""
    slot = str((done_when or {}).get(_spec().RECEIPT) or "") if isinstance(done_when, dict) else ""
    if not slot or not uid:
        return False
    from nucleo.circuit import declined
    no = declined(uid)
    born = float((_spec().of_task(uid) or {}).get("born") or 0)
    return str(no.get("writes") or "") == slot and float(no.get("at") or 0) >= born


def owed(uid: str, done_when=None) -> str:
    """What row `uid`'s end state still owes — its receipt — or "": the one clause read at ANY close (`circuit.settle`:
    a row closed done while it owes one ends unfinished, INI-083 N2), unless his no withdrew it. `done_when` defaults
    to the row's own spec."""
    dw = done_when if isinstance(done_when, dict) and done_when else (_spec().of_task(uid) or {}).get("done_when")
    return receipt_owed(uid, dw) if isinstance(dw, dict) and not withdrawn(uid, dw) else ""


def holds_draft(row: dict) -> bool:
    """Does ended row `row` still HOLD a checked draft — the one his next words about its widget go back to (INI-083
    N12)? The draft's life is set by the row's end, never by a clock of its own:
    - installed (its receipt written after the check) → none: the install door retired it;
    - his no to the act that writes its receipt (`withdrawn`) → discarded: the answer door retired it;
    - unfinished (failed with its end unmet) → held while that end stays reopenable (`ended.UNFINISHED_KEPT_S`), then
      it lapses with the end; its folder goes with the drafts' own TTL (`workdir`);
    - any other end (stopped, cancelled, failed otherwise) → none.
    A check older than `CHECKED_KEPT_S` is re-checked by the door when used, never rebuilt."""
    import os
    import time
    from widgets import acceptance
    uid = str(row.get("id") or "")
    try:
        from nucleo.circuit import ledger
        from nucleo.workers import ended
        got = ledger.store().artifact_get(uid, acceptance.CHECKED) if uid else None
        if not isinstance(got, dict) or not os.path.isdir(str(got.get("folder") or "")):
            return False
        dw = (_spec().of_task(uid) or {}).get("done_when")
        done = ledger.store().artifact_get(uid, acceptance.RECEIPT)
        if isinstance(done, dict) and float(done.get("at") or 0) >= float(got.get("at") or 0):
            return False
        if withdrawn(uid, dw) or ended.archived_end(row) != ended.UNFINISHED:
            return False
        return time.time() - float(row.get("finished_at") or 0) < ended.UNFINISHED_KEPT_S
    except Exception as e:  # noqa: BLE001 — unread: no draft held, a new row is born
        logger.debug(f"spec: the draft of {uid} unread — {e!r}")
        return False
