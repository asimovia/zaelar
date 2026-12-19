"""What a confirmation question LEAVES behind: one live question per act, and one line when he answers it.

His rule (2026-11-18), for ANY act that asks — a send, a deletion, a write: there is ONE live confirmation question
per act. When the terms of what is being confirmed change (the text, the recipient, «one file» → «three files») the
question before it is void: it is SUPERSEDED (its card is retracted and no yes can reach it any more). And when he
answers, the question does not just vanish: it becomes one line of the conversation's RECORD, in the system's own
colour — «Ricard confirms that the message is sent» / «…does not confirm it».

A question's identity is its act and its terms (`terms_of`); the row keeps one question at a time (`asker.ask`), so a
new one over the same row replaces the one before, and this module says so (`superseded`) and writes the record line
(`resolved`). The line is the language pack's own (`ask_confirmed`, `ask_refused`): no model, no wait.
"""
from __future__ import annotations

import hashlib
import json

from loguru import logger

#: The observer kind both events travel by: {task_id, ask_id, outcome: yes · no · superseded, text (the record line)}.
EV = "ask_resolved"
YES, NO, SUPERSEDED = "yes", "no", "superseded"

KEYS = {YES: "ask_confirmed", NO: "ask_refused"}


def terms_of(entry: dict | None) -> str:
    """The identity of what a question asks him to confirm: its act and its terms (the retained call), as a short
    hash. Two questions with the same act and other terms are two questions. "" when it retains nothing."""
    retained = (entry or {}).get("retained") if isinstance((entry or {}).get("retained"), dict) else {}
    if not retained:
        return ""
    try:
        body = json.dumps(retained, sort_keys=True, ensure_ascii=False, default=str)
    except Exception:  # noqa: BLE001
        body = repr(retained)
    return hashlib.sha1(body.encode("utf-8")).hexdigest()[:12]


def retained_decision(entry: dict, answering: str = "") -> dict:
    """Only the act's fingerprints and disposition survive replacement of a worker's question."""
    from nucleo.request.consent_ask import act_of, act_terms
    retained = entry.get("retained") or {}
    if not retained:
        return {}
    wid, act, payload = act_of(retained)
    if not wid or not act:
        return {}
    from nucleo.circuit import waits
    # Only the answer door itself can cross while its dispatch has no receipt.
    from nucleo.circuit import answer_claim
    claim = entry.get("claim") or {}
    owner = (entry.get("state") == waits.APPROVED and claim.get("state") == answer_claim.STARTED
             and answering and answering == answer_claim.holder(claim))
    outcome = "pending"
    if entry.get("declined"):
        outcome = "declined"
    elif not owner and entry.get("state") in ("answered", waits.APPROVED):
        from nucleo.cli.worker_api_retained import receipt
        result = receipt(entry)
        outcome = "done" if result.get("ok") else "unknown" if result.get("outcome") == "unknown" else "held"
    return {"terms": act_terms(wid, act, payload), "outcome": outcome}


def decisions(uid: str, answering: str):
    """New orders retire old decisions, never evidence of a possible or completed dispatch."""
    from nucleo.circuit import asker, declined, ledger
    renewed = ledger.renewed_asks(ledger.card(uid))
    entry = asker.artefact(uid)
    current = retained_decision(entry, answering)
    if entry.get("ask_id") not in renewed or current.get("outcome") != "declined":
        yield current
    yield declined(uid)  # independent record survives a lost answer archive
    for aid, answer in asker.answered(uid).items():
        if aid not in renewed or answer.get("outcome") != "declined":
            yield answer


def _emit(label: str, text: str, **extra) -> None:
    try:
        from voice.observer import emit
        emit(EV, label, text=text, role="system", extra={"cat": "worker", **extra})
    except Exception as e:  # noqa: BLE001 — the record is lost, the decision stands
        logger.debug(f"ask_trace: not emitted — {e!r}")


def finished(uid: str, entry: dict, outcome: str) -> None:
    _emit("question resolved", "", task_id=uid, ask_id=entry["ask_id"], outcome=outcome)


def superseded(uid: str, old: dict | None, new: dict | None) -> bool:
    """A new question is about to replace `old` on row `uid`, still unanswered: say so. The screen retracts the old
    card when the new one arrives; an answer to the old id is refused by the answer door (it is no longer the row's).
    True when one was superseded."""
    old, new = old or {}, new or {}
    a, b = str(old.get("ask_id") or ""), str(new.get("ask_id") or "")
    if uid and a and a != b and old.get("state") == "answered" and old.get("retained"):
        # An older answer still has its call here, for the last time before its question is replaced.
        from nucleo.circuit import asker, ledger
        filed = asker.answered(uid)
        if a not in filed:
            from nucleo.circuit import answer_claim
            answer_claim._file_answer(uid, old)  # recover the old history without writing the live question
        elif "terms" not in filed[a] and (decision := retained_decision(old)):
            filed[a].update(decision)
            ledger.store().artifact_put(uid, asker.ANSWERED_SLOT, filed)
    if not (uid and a and a != b and old.get("state") in (None, "pending")):
        return False
    _emit("↩ question superseded — its terms changed" if terms_of(old) != terms_of(new) else "↩ question superseded",
          "", task_id=uid, ask_id=a, by=b, outcome=SUPERSEDED, terms=terms_of(old), new_terms=terms_of(new))
    return True


def _his_name() -> str:
    try:
        from memory import api as memory
        name = str((memory.state() or {}).get("operator_name") or "").strip()
        if name:
            return name.split()[0]
    except Exception as e:  # noqa: BLE001
        logger.debug(f"ask_trace: his name unread — {e!r}")
    from i18n import langs     # every shipped pack carries it (genesis voice.json): no constant of one language here
    return str(getattr(langs.current_language(), "operator_generic", "") or "")


async def resolved(uid: str, entry: dict | None, said: str) -> str:
    """He answered a confirmation question with a yes or a no: its ONE record line — the language pack's, said to him
    — goes to the conversation (the wall paints it in the system's colour, in place of the closed card) and to the
    task's story under its entry. Returns the line."""
    if said not in (YES, NO) or not uid:
        return ""
    try:
        from i18n import langs
        line = str(getattr(langs.current_language(), KEYS[said], "") or "").format(name=_his_name()).strip()
        if line:
            _emit("✅ he confirmed" if said == YES else "✖ he did not confirm", line, task_id=uid,
                  ask_id=str((entry or {}).get("ask_id") or ""), outcome=said, terms=terms_of(entry))
            from nucleo.conversation_host import wall_notes
            wall_notes.record(line)                 # its line on the chat wall
            from nucleo import process_view
            process_view.add_line(uid, line)        # …and in the task's story, under its entry
        return line
    except Exception as e:  # noqa: BLE001
        logger.debug(f"ask_trace: the record line was not written — {e!r}")
        return ""


async def answered(answer, entry: dict | None, decision, corr_id: str, text: str, **kw) -> bool:
    """The answer door's wrapper: run `answer`, and when it took his yes or his no to a CONSENT question, leave the
    record line. What he said is read BEFORE the answer clears the question (`decision`, the door's own reader)."""
    from nucleo.circuit import asker
    e0 = dict(entry or {})
    said = decision(str(e0.get("question") or ""), text, kw.get("choice"), e0.get("options"), corr_id) \
        if e0 and asker.kind_of(e0) == asker.KIND_CONSENT else None
    if e0.get("inline") and asker.kind_of(e0) == asker.KIND_CONSENT:
        kw["reading"] = (e0.get("gen"), said)
    took = await answer(corr_id, text, **kw)
    if took:
        keep_answer(e0, text, said)
    if took and not said and e0.get("ask_id"):
        finished(str(e0.get("uid") or ""), e0, "answered")
    if took and said in (YES, NO):
        resolved_soon(str(e0.get("uid") or ""), e0, said)
    if took and said == NO:              # what the request wrote where he reads it does not outlive his no
        __import__("nucleo.request.send_errand", fromlist=["x"]).withdraw(str(e0.get("uid") or ""))
    return took


#: The row slot of what he ANSWERED to the row's questions, in order: his own words about the request.
ANSWERS = "his_answers"


def keep_answer(entry: dict | None, text: str, by: str | None = None) -> None:
    """His answer stays on the row: words of his the exit door can find when a worker cites them. A question that
    declared the act it asks for (`for`: {type, ref}) keeps that act and the door's verdict on his answer (`by`):
    the GRANT any door of that act reads (`grant`) and spends (`spend`). Never raises."""
    try:
        uid, said = str((entry or {}).get("uid") or ""), " ".join(str(text or "").split())
        if uid and said:
            from nucleo.circuit import ledger
            act = (entry or {}).get(FOR) if isinstance((entry or {}).get(FOR), dict) else None
            rows = list(ledger.store().artifact_get(uid, ANSWERS) or [])
            ledger.store().artifact_put(uid, ANSWERS, (rows + [{"text": said[:400], "at": __import__("time").time(), **(
                {"start": True} if ((entry or {}).get("retained") or {}).get("kind") == "start" else {}),
                **({FOR: dict(act), "by": str(by or "")} if act else {})}])[-12:])
    except Exception as e:  # noqa: BLE001
        logger.debug(f"ask_trace: his answer not kept on the row — {e!r}")


#: The field of a question that names the act it asks him for: {type (of `nucleo/events/vocabulary`), ref}. The
#: `ref` is the act's identity as the door that owns the type computes it — never typed by the worker.
FOR = "for"
#: What a grant says: his yes to that act, not used yet · his no · used (one yes, one act) · none (ask him).
GRANTED, REFUSED, SPENT, NONE = "yes", "no", "spent", ""


def _last_for(rows: list, kind: str, ref: str) -> int:
    for i in range(len(rows) - 1, -1, -1):
        act = rows[i].get(FOR) if isinstance(rows[i], dict) else None
        if isinstance(act, dict) and act.get("type") == kind and act.get("ref") == ref:
            return i
    return -1


def grant(uid: str, kind: str, ref: str) -> str:
    """His answer to the LAST question that asked for this act ({type, ref}) on row `uid`: `GRANTED` (a plain yes, not
    used), `REFUSED`, `SPENT`, or `NONE` when no question asked for it. Read by identity, never by his words."""
    try:
        from nucleo.circuit import ledger
        rows = list(ledger.store().artifact_get(uid, ANSWERS) or []) if uid and kind and ref else []
        i = _last_for(rows, kind, ref)
        if i < 0:
            return NONE
        if rows[i].get("spent_at"):
            return SPENT
        from nucleo.circuit import reopen
        if rows[i].get("by") == YES and float(rows[i].get("at") or 0) < reopen.renewed(uid):
            return NONE
        return {YES: GRANTED, NO: REFUSED}.get(str(rows[i].get("by") or ""), NONE)
    except Exception as e:  # noqa: BLE001 — unread: no grant, he is asked
        logger.debug(f"ask_trace: the grant on {uid} unread — {e!r}")
        return NONE


def spend(uid: str, kind: str, ref: str) -> bool:
    """The act his yes allowed runs now: its grant is used (one yes, one act). True when one was spent."""
    try:
        from nucleo.circuit import ledger
        st = ledger.store()
        rows = list(st.artifact_get(uid, ANSWERS) or [])
        i = _last_for(rows, kind, ref)
        from nucleo.circuit import reopen
        if i < 0 or rows[i].get("spent_at") or float(rows[i].get("at") or 0) < reopen.renewed(uid):
            return False
        rows[i] = {**rows[i], "spent_at": __import__("time").time()}
        st.artifact_put(uid, ANSWERS, rows)
        return True
    except Exception as e:  # noqa: BLE001
        logger.debug(f"ask_trace: the grant on {uid} not spent — {e!r}")
        return False


def resolved_soon(uid: str, entry: dict | None, said: str) -> None:
    """Schedule `resolved` on the running loop: the answer door never waits for a wording."""
    try:
        import asyncio
        task = asyncio.get_running_loop().create_task(resolved(uid, dict(entry or {}), said))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
    except RuntimeError as e:
        logger.debug(f"ask_trace: no loop for the record line — {e!r}")


_tasks: set = set()
