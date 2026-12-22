"""Scheduled questions use the durable asker. Their row and deadline govern every delivery."""
from __future__ import annotations

import json
import logging
import time
import unicodedata

logger = logging.getLogger("zaelar.notices")


def asks(text: str, kind: str) -> bool:
    """A scheduled notice (`reminder`) whose last sentence is a QUESTION — in any script: the character's Unicode name
    says so (?, ？, ؟, the Greek question mark…), never a word list."""
    if kind != "reminder":
        return False
    for ch in reversed(str(text or "")):          # past spaces and closing quotes or brackets
        if ch.isspace() or unicodedata.category(ch) in ("Pe", "Pf") or ch in "\"'":
            continue
        return "QUESTION MARK" in unicodedata.name(ch, "")
    return False


def open_question(title: str, text: str, detail: dict | None, identity: str = "") -> str:
    """Keep a scheduled question on its own row. The caller defers a stored firing on an empty id."""
    try:
        from nucleo.circuit import asker
        from nucleo.runtime_ids import next_seq
        uid = asker.open_row(text, kind="notice", origin=str((detail or {}).get("origin") or "cron"), visible=False, identity=identity)
        if not uid:
            return ""
        ask_id = f"{uid}-n1" if identity else f"{uid}-n{next_seq('notice.ask')}"
        if identity:
            from nucleo.circuit import ledger
            row = ledger.store().task_get(uid, strict=True)
            if row and row.get("state") != "running":
                return ask_id
        return asker.ask(uid, {"ask_id": ask_id, "corr_id": ask_id, "uid": uid, "task_id": "", "inline": True,
                               "question": text[:600], "title": title[:80], "answer": "", "result": None,
                               "said": True,     # the notice itself says it: the pulse never relays it again
                               "retained": {"kind": "notice"}})
    except Exception as e:  # noqa: BLE001
        logger.warning(f"notice_ask: the notice's question is not on a row ({e!r})")
        return ""


def open_resume_question(question: str, key: str) -> tuple[str, str]:
    """The resume offer is a consent question with the language pack’s declared answers."""
    try:
        from nucleo.circuit import asker
        from nucleo.request.consent_ask import yes_no
        from nucleo.runtime_ids import next_seq
        uid = asker.open_row(question, kind="notice", origin="notice", visible=False)
        if not uid:
            return "", ""
        ask_id = f"{uid}-n{next_seq('notice.ask')}"
        got = asker.ask(uid, {"ask_id": ask_id, "corr_id": ask_id, "uid": uid, "task_id": "", "inline": True,
                              "kind": asker.KIND_CONSENT, "options": yes_no(), "question": question[:600],
                              "title": question[:80], "answer": "", "result": None, "said": True,
                              "retained": {"kind": "notice", "resumes": str(key)}})
        return (got, uid) if got else ("", "")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"notice_ask: the look-now question is not on a row ({e!r})")
        return "", ""


def owner_process(row: dict) -> str:
    """The boot of the process that opened a standalone row: stamped on it (`asker.PROCESS`), else read off its id
    (`<boot>-a<seq>`); "" when neither says (a row opened under an identity before the stamp)."""
    import re
    from nucleo.circuit import asker
    m = re.match(r"^([0-9a-f]{6})-a\d+$", str(row.get("id") or ""))
    return str((row.get("progress") or {}).get(asker.PROCESS) or (m.group(1) if m else ""))


def outlived(uid: str, art: dict, row: dict | None = None) -> bool:
    """A notice's question whose answer runs nothing (no act, no worker, no resume) has one owner: the process that
    opened its row (`owner_process`). Once that process is gone nothing receives the answer: closed here, never
    shown again nor taking his words. A question that holds an act, a worker or a resume is never this."""
    from nucleo.circuit import ledger
    from nucleo.runtime_ids import boot_id, boot_wall
    retained = art.get("retained") or {}
    if not art.get("inline") or retained.get("kind") != "notice" or retained.get("resumes"):
        return False
    owner = owner_process(row if row is not None else (ledger.store().task_get(uid) or {}))
    if owner == boot_id() or (not owner and float(art.get("created") or 0) >= boot_wall()):   # unstamped: by its clock
        return False
    try:
        from nucleo import circuit
        from nucleo.request.inline_ask import take
        if not take(uid, str(art.get("ask_id") or "")):
            return False                         # an answer holds it now: it is being received
        circuit.settle(row=uid, state="cancelled", by="pulse", why="no_receiver")
        return True
    except Exception as e:  # noqa: BLE001 — unclosed, it stays as it was
        logger.debug(f"notice_ask: an outlived question did not close ({e!r})")
        return False


def close_quietly(ask_id: str, uid: str, *, why: str, said: str = "", by: str = "") -> None:
    """Retire a resume offer silently. Keep only the decision and its reason on the row."""
    try:
        from nucleo import circuit
        from nucleo.request.inline_ask import take
        if uid and take(uid, str(ask_id or ""), by=by):
            circuit.settle(row=uid, state="done", why=why, outcome=str(said or ""))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"notice_ask: the look-now question did not close ({e!r})")


def opened(title: str, text: str, kind: str, detail: dict | None, asks_: bool | None, identity: str = "") -> str:
    """The `ask_id` of the notice's question when it asks (`asks_`, or by default `asks`), else ""."""
    if not (asks(text, kind) if asks_ is None else asks_):
        return ""
    question = open_question(title, text, detail, identity)
    if identity and not question:
        raise RuntimeError("Scheduled question unavailable; retry the firing before delivery")
    return question


def answered(uid: str, entry: dict, text: str, choice: int | None = None, *, by: str = "") -> dict:
    """Only a declared yes or no closes a resume offer. Other replies leave it open."""
    resumes = str((entry.get("retained") or {}).get("resumes") or "")
    if resumes:
        from nucleo.cli.worker_api_answer import decision
        said = decision(str(entry.get("question") or ""), text, choice, entry.get("options"))
        if said is None:
            return {"ok": False, "row": uid, "unclear": True}
        from nucleo.conversation_host import look_now
        close_quietly(str(entry.get("ask_id") or ""), uid, why="answered", said=said, by=by)
        look_now.look_answered(resumes, said == "yes")
        return {"ok": True, "row": uid, "answered": True}
    from nucleo.request.inline_ask import take
    if take(uid, str(entry.get("ask_id") or ""), by=by):
        from nucleo import circuit
        circuit.settle(row=uid, state="done", by="him", why="answered", outcome=str(text or ""))
    return {"ok": True, "row": uid, "answered": True}


def bind_ask(key: str, ask_id: str) -> bool:
    """Bind an already voiced notice to its newly durable question."""
    from nucleo.pulse import notices
    row = notices.by_key(str(key or "")) if key and ask_id else None
    if not row:
        return False
    try:
        detail = {**(row.get("detail") or {}), "ask_id": str(ask_id)}
        notices._set(row["id"], detail=json.dumps(detail, ensure_ascii=False))
        return True
    except Exception as e:  # noqa: BLE001 — the notice stays as it was: delivered or owed, never lost
        logger.warning(f"notices: could not bind notice {key} to its question ({e!r})")
        return False


def still_asked(ask_id: str) -> bool:
    """Legacy notices carry only the question id. Bound notices use current()."""
    try:
        from nucleo.cli import worker_api_asks as _asks
        return any(a.get("ask_id") == ask_id for a in _asks.pending_asks())
    except Exception as e:  # noqa: BLE001
        return not logger.debug(f"notices: open asks unreadable: {e!r}")


def current(detail, now):
    """Only reminder rounds obey the mute flag. Every relay must still own its question."""
    from nucleo.circuit import asker, ledger
    uid, aid = detail["task_id"], detail["ask_id"]
    row, art = ledger.get(uid) or {}, asker.artefact(uid)
    if (row.get("state") == "waiting" and row.get("waiting_for") == ledger.USER_ANSWER
            and row.get("ask_id") == aid == art.get("ask_id") and art.get("state") == "pending"
            and art.get("gen") == detail.get("relay_gen", detail.get("reminder_gen")) and not (art.get("claim") or {}).get("state")
            and (not row.get("deadline") or row["deadline"] > now)
            and ("reminder_round" not in detail or (art.get("reminder") or {}).get("enabled", True))):
        return art


def rearm(row, detail):
    """An answer reservation may be released without consuming the question. Reuse its undelivered row once."""
    from nucleo.pulse import notices
    return bool(detail.get("relay_gen") and row["state"] == "answered" and not row.get("delivered_at")
                and row.get("detail") == detail and current(detail, time.time())
                and notices._store.move(row["id"], "answered", "owed"))


def delivered(detail):
    if "relay_gen" in detail and current(detail, time.time()):
        from nucleo.cli import worker_api_asks
        worker_api_asks.ask_said(detail)


def valid(detail, ask):
    if "relay_gen" in detail or "reminder_round" in detail:
        return bool(current(detail, time.time()))
    return still_asked(ask)


def closed_answered(row: dict) -> bool:
    """Retire stale questions and reminders before a deferred delivery."""
    detail = row.get("detail") or {}
    ask = detail.get("ask_id")
    if not ask or valid(detail, ask):
        return False
    from nucleo.pulse import notices
    if not notices._store.move(row["id"], row["state"], "answered", next_try_at=None):
        return True
    row.update(state="answered")
    notices._observe(row, "answered", "")
    return True


def entry_settled(row: dict) -> bool:
    """Settle a failure notice when its original turn has answered."""
    import sys
    turns = sys.modules.get("nucleo.conversation_host.turns")
    key = str(row.get("dedupe_key") or "")
    if turns is None or not key.startswith(turns.FAILED_LINE) or not turns.answered(turns.iv_of(key)):
        return False
    from nucleo.pulse import notices
    notices._set(row["id"], state="answered", next_try_at=None)
    row.update(state="answered")
    notices._observe(row, "answered", "entry")
    return True


def moot(row: dict) -> bool:
    """Every delivery door rechecks the question, entry and asserted facts."""
    return closed_answered(row) or entry_settled(row) or no_longer_so(row)


def no_longer_so(row: dict) -> bool:
    """Drop a notice only if the asserted end state has been disproved."""
    asserts = (row.get("detail") or {}).get("asserts")
    if not asserts:
        return False
    try:
        from nucleo import circuit
        if circuit.still_owed_by(asserts):
            return False
    except Exception as e:  # noqa: BLE001 — unreadable: said, as before
        logger.debug(f"notices: asserted fact unread ({e!r})")
        return False
    from nucleo.pulse import notices
    notices._set(row["id"], state="dropped", channel="", next_try_at=None, delivered_at=notices._now())
    row.update(state="dropped", channel="")
    notices._observe(row, "dropped", "reread")
    return True
