"""nucleo/pulse/notice_ask.py — a scheduled notice that ASKS him something waits on a row (V2-878 §4).

A reminder he set as a question («¿has tomado la pastilla?») used to be delivered and forgotten: its answer reached the
turn as conversation, it was no open question the model could hand his words to, no thread for the flow judge, and a
restart lost it. Now its question goes through the one asker (`nucleo/circuit/asker`): a `waiting_for=user_answer` row
with its `ask_id`, answered like every durable question, ended by its own `deadline` (CRIT-T4), never by a wall clock.
"""
from __future__ import annotations

import json
import logging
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


def open_question(title: str, text: str, detail: dict | None) -> str:
    """The notice's question on its own row through the one asker. Returns its `ask_id` ("" when no row could be
    written: the notice is still delivered)."""
    try:
        from nucleo.circuit import asker
        from nucleo.runtime_ids import next_seq
        uid = asker.open_row(text, kind="notice", origin=str((detail or {}).get("origin") or "cron"), visible=False)
        if not uid:
            return ""
        ask_id = f"{uid}-n{next_seq('notice.ask')}"
        return asker.ask(uid, {"ask_id": ask_id, "corr_id": ask_id, "uid": uid, "task_id": "", "inline": True,
                               "question": text[:600], "title": title[:80], "answer": "", "result": None,
                               "said": True,     # the notice itself says it: the pulse never relays it again
                               "retained": {"kind": "notice"}})
    except Exception as e:  # noqa: BLE001
        logger.warning(f"notice_ask: the notice's question is not on a row ({e!r})")
        return ""


def open_resume_question(question: str, key: str) -> tuple[str, str]:
    """The yes/no a line asks after stopping what sounds (INI-042 H5): «look at it now?» on its own row through the one
    asker, a CONSENT question with the pack's own yes/no as its declared answers, so the one reader of a yes/no takes
    his answer (`routing.answered`). (ask_id, row) — ("", "") when no row could be written: the line is still said."""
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


def close_quietly(ask_id: str, uid: str, *, why: str, said: str = "", by: str = "") -> None:
    """A look-now question nobody answers any more: taken (a late answer does nothing) and its row ended, unsaid.
    `why` is a code of `verdict.REASONS`; `said` is the only fact the row's outcome keeps (his decision), never a
    sentence of the core (INI-083)."""
    try:
        from nucleo import circuit
        from nucleo.request.inline_ask import take
        if uid and take(uid, str(ask_id or ""), by=by):
            circuit.settle(row=uid, state="done", why=why, outcome=str(said or ""))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"notice_ask: the look-now question did not close ({e!r})")


def opened(title: str, text: str, kind: str, detail: dict | None, asks_: bool | None) -> str:
    """The `ask_id` of the notice's question when it asks (`asks_`, or by default `asks`), else ""."""
    return open_question(title, text, detail) if (asks(text, kind) if asks_ is None else asks_) else ""


def answered(uid: str, entry: dict, text: str, choice: int | None = None, *, by: str = "") -> dict:
    """His answer, bound to the notice's question (`inline_ask.rerun`): the row ends with it, once. A look-now question
    (`retained.resumes`, INI-042 H5) takes only one of its two declared answers — yes: what it stopped stays stopped;
    no: it comes back once the turn is over — anything else leaves it open, his words the model's."""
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
    """The notice `key` said the question `ask_id`, which existed only after it was delivered (an errand's start
    question is spoken first and made durable after): it is bound now, so an ANSWERED question settles it
    (`closed_answered`) instead of leaving it owed and painted on the next screen (V2-877 #2 N2)."""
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
    """Is question `ask_id` still open — not answered, cancelled, expired, nor replaced by a new question (which has its
    own `ask_id`: the one asker keeps an id only for the same question)? Unreadable asks: yes, as before."""
    try:
        from nucleo.cli import worker_api_asks as _asks
        return any(a.get("ask_id") == ask_id for a in _asks.pending_asks())
    except Exception as e:  # noqa: BLE001
        return not logger.debug(f"notices: open asks unreadable: {e!r}")


def closed_answered(row: dict) -> bool:
    """A question notice whose ask is no longer open is closed `answered`: never pushed nor painted later. Unreadable
    asks: delivered, as before. (Moved from `notices.py` beside the rest of a notice's question.)"""
    ask = str((row.get("detail") or {}).get("ask_id") or "")
    if not ask or still_asked(ask):
        return False
    from nucleo.pulse import notices
    notices._set(row["id"], state="answered", next_try_at=None)
    row.update(state="answered")
    notices._observe(row, "answered", "")
    return True


def entry_settled(row: dict) -> bool:
    """A line that tells him an entry of his failed (`conv:failed:r_<iv>`, its key names the entry) whose entry was
    answered since (`turns.answered`) is closed `answered`: «I lost that» never sounds after the answer. Only with the
    conversation's host loaded: switched off, no such line exists."""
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
    """Is this notice no longer his to hear, read right before it would reach him (its first delivery, claimed for the
    voice, said by the mouth, pushed, painted)? A question he already answered (`closed_answered`), a line about an
    entry since answered (`entry_settled`) or a line whose asserted fact no longer stands (`no_longer_so`). The ONE
    check of every door of the out-of-turn mouth."""
    return closed_answered(row) or entry_settled(row) or no_longer_so(row)


def no_longer_so(row: dict) -> bool:
    """A line that asserts an act's end state (`detail.asserts`, `spec.asserting`) whose fact no longer stands, read
    NOW (`circuit.still_owed_by`: he changed it since, it came good, it reads otherwise) is closed `dropped`, never
    said. No assertion, or unreadable: said, as before."""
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
