"""Durable worker inputs, transcript and closure notices live on the task row.

Only a worker decision acknowledges a numbered input. Transcript events are buffered up to FLUSH_EVERY
and drained on park or close. The newest TRANSCRIPT_KEPT entries survive.
"""
from __future__ import annotations

import time
from typing import Literal, get_args

from loguru import logger

ID_PREFIXES = {"ivn": "a worker intervention", "efx": "a worker effect"}
SAID_SLOT = "said_mid_task"
TRANSCRIPT_SLOT = "transcript"
#: How many of his mid-task lines a row keeps, and how many transcript events (the newest win).
SAID_KEPT = 50
TRANSCRIPT_KEPT = 400
#: Events buffered before they are written; a close or a park writes the rest.
FLUSH_EVERY = 20
#: How much of one event's text the transcript keeps.
EVENT_CHARS = 400
#: How long an unnumbered legacy line waits on the row for a worker: older, it is his past, not an instruction (marked expired).
SAID_MAX_AGE_S = 1800


def _store():
    from nucleo.circuit import ledger
    return ledger.store()


def _note(what: str, e: Exception) -> None:
    logger.debug(f"task_record: {what} not written ({type(e).__name__}: {e})")


Decision = Literal["status", "continue", "change", "wait", "stop", "defer"]


def trace(uid, line, stage, channel="bridge", **fields):
    """Only internal labels, opaque ids and counters. Never copy a note or an unvalidated decision."""
    try:
        from voice import observer
        observer.emit("task", "worker intervention", role="system", extra={
            "task_id": uid, "intervention_id": line.get("id", ""), "seq": line.get("seq", 0), "stage": stage,
            "channel": channel, "plan": line.get("plan", 0), "ms": max(0, round((time.time() - line.get("at", time.time())) * 1000)), **fields})
    except Exception as e:  # noqa: BLE001 — instrumentation never changes a committed decision
        logger.debug(f"task_record: observer unavailable ({type(e).__name__})")


def latest(rows):
    return next((r for r in reversed(rows) if r.get("id")), {})


def said(uid: str, text: str, source: str = "operator") -> dict | None:
    """Assign the order once, before notifying any session. Keep every unacknowledged input and the high water mark."""
    from nucleo.conversation_host import routing     # the inbox seal of the batch in course: his words' order of entry
    from nucleo.runtime_ids import new_id
    if not (uid and str(text or "").strip()):
        return None
    try:
        with _store().artifact_edit(uid, SAID_SLOT) as (row, slots):
            rows = slots.setdefault(SAID_SLOT, [])
            line = dict(at=time.time(), text=str(text).strip(), source=source, delivered=False,
                        waiting=bool(row.get("waiting_for")))
            if source == "operator":
                line.update(id=new_id("ivn", {r.get("id") for r in rows}), seq=latest(rows).get("seq", 0) + 1,
                            plan=latest(rows).get("plan", 0), **({"entered": e} if (e := routing.entered()) else {}))
            rows.append(line)
            previous = next((r for r in reversed(rows) if r.get("decision")), None)
            slots[SAID_SLOT] = [r for r in rows[:-SAID_KEPT] if r is previous or
                                (r.get("id") and not r["delivered"])] + rows[-SAID_KEPT:]
    except Exception as e:  # noqa: BLE001
        _note("his line", e)
        trace(uid, {}, "failed", "operator", reason="store")
        return None
    if line.get("id"):
        trace(uid, line, "accepted", "operator")
    return line


def instruction(line):
    return (f"{line['text']}\nUpdate {line['id']} #{line['seq']} (same ID = same update). After considering it, "
            "acknowledge in order with `python -m nucleo.cli.bridge act reviewed @review.json`. Write "
            f'{{"id":"{line["id"]}","seq":{line["seq"]},"plan":{line["plan"]},"decision":"<one>","scope":"task"}} choosing one of {", ".join(get_args(Decision))}. '
            'If a veto or pause leaves no next step, use wait with task scope and return. For one act only use "scope":"act" and "act":{"action":"<bridge action>","payload":<its original call>}. '
            'For consent follow the confirmation step. Use status for information, change for a revised plan, defer for scheduling only. Never repeat an effect.')


def pending(rec):
    uid, served = str(getattr(rec, "uid", "") or ""), []
    for inj in getattr(rec, "injects", ()):
        if inj.state != "pending" or getattr(inj, "intervention", None):
            continue
        if uid and inj.source == "operator":
            inj.intervention = said(uid, inj.text)
        else:
            served.append({"text": inj.text, "source": inj.source})
            inj.state = "delivered"
    return served + take(uid, served)


def take(uid: str, served: list[dict], *, now: float | None = None) -> list[dict]:
    """Repeat numbered inputs until reviewed. Preserve the one-shot behavior of system and legacy notes."""
    if not uid:
        return []
    seen = {(s.get("source", "operator"), s.get("text")) for s in served}
    cut = (time.time() if now is None else now) - SAID_MAX_AGE_S
    extra, attempts = [], []
    try:
        with _store().artifact_edit(uid, SAID_SLOT) as (_, slots):
            rows = slots.get(SAID_SLOT, [])
            plan = next((r["plan"] for r in reversed(rows) if r.get("decision")), 0)
            for r in rows:
                if r.get("delivered"):
                    continue
                source = r.get("source", "operator")
                if r.get("id"):
                    r["attempt"] = r.get("attempt", 0) + 1
                    attempts.append(r)
                    extra.append({**{k: r[k] for k in ("text", "source", "id", "seq")}, "plan": plan})
                else:
                    r["delivered"] = True
                    if not r.get("waiting") and r.get("at", 0) < cut:
                        r["expired"] = True
                    elif (source, r["text"]) not in seen:
                        extra.append({"source": source, "text": r["text"]})
    except Exception as e:  # noqa: BLE001
        _note("delivery attempt", e)
        trace(uid, {}, "failed", reason="store")
        return []
    for line in attempts:
        trace(uid, line, "redelivery" if line["attempt"] > 1 else "delivery", attempt=line["attempt"],
              reason="unacknowledged" if line["attempt"] > 1 else "pending")
    return extra


def review(rec, payload):
    """The authenticated session may advance only the first outstanding sequence. Replays are idempotent."""
    from nucleo.workers import exit_review
    uid, decision = getattr(rec, "uid", ""), payload.get("decision")
    failed = {"ok": False, "error": "Review updates in order with decision and scope. Read them with `bridge act state`."}
    if not uid or decision not in get_args(Decision) + get_args(exit_review.Consent) or type(payload.get("seq")) is not int:
        trace(uid, {}, "review", reason="invalid")
        return failed
    from nucleo.workers import exit_claim
    try:
        scope = exit_claim.scope_of(payload)
    except (TypeError, ValueError, AttributeError):
        scope = []
    if not scope:
        trace(uid, {}, "review", reason="invalid_scope")
        return {**failed, "error": "Check scope and act.payload. Use the complete original bridge call, including its arguments."}
    explicit = decision in get_args(exit_review.Consent)
    try:
        prepared = exit_review.prepare(payload, scope) if explicit else None
    except (TypeError, ValueError, AttributeError):
        trace(uid, {}, "review", reason="unresolved_call")
        return {**failed, "error": "Cannot resolve this exact call. Check its destination and arguments before retrying."}
    try:
        with _store().artifact_edit(uid, SAID_SLOT, exit_review.SLOT) as (row, slots):
            rows = [r for r in slots.get(SAID_SLOT, []) if r.get("id")]
            line = next((r for r in rows if r["id"] == payload.get("id") and r["seq"] == payload["seq"]), {})
            duplicate = line.get("decision") == decision and line["scope"][0] == scope[0]
            initial = explicit and payload["seq"] == 0
            if initial:
                line = exit_review.initial(row)
                duplicate = True  # the order already exists and does not advance the mid-task sequence
            if not line or (not duplicate and next((r for r in rows if not r.get("decision")), None) is not line):
                reason = "out_of_order"
            elif explicit and not exit_review.record(row, slots, rows, line, payload, prepared):
                reason = "unverified"
            else:
                reason = "duplicate" if duplicate and not initial else "accepted"
                if not duplicate:
                    prev = next((r for r in reversed(rows) if r.get("decision")), {})
                    plan = prev.get("plan", 0) + int(decision in ("change", "defer"))
                    intents = dict(prev.get("intents", {}))
                    exit_review.invalidate(slots, decision, scope)
                    if decision != "status" and not explicit:
                        for key in scope:
                            intents[key] = {"decision": decision, "plan": plan}
                    line.update(delivered=True, decision=decision, plan=plan, scope=scope, intents=intents)
                    if prev:
                        prev.pop("intents", None)  # keep one current projection and the individual decisions
    except Exception as e:  # noqa: BLE001
        _note("review", e)
        trace(uid, {}, "review", reason="store")
        return failed
    grant = slots.get(exit_review.SLOT, {}).get(prepared["ref"], {}) if prepared and reason != "unverified" else {}
    trace(uid, line, "review", reason=reason, authorization_id=grant.get("authorization_id", ""),
          decision=decision, scope="task" if scope == ["task"] else "act",
          act_ref="" if scope == ["task"] else scope[0])
    if reason == "unverified" and decision == "waive":
        return {"ok": False, "error": "Recheck bridge act state. Omit confirmed_by if permission is unclear."}
    if reason not in ("duplicate", "accepted"):
        return failed
    for inj in getattr(rec, "injects", ()):
        if (getattr(inj, "intervention", None) or {}).get("id") == line["id"]:
            inj.state = "delivered"
    return {"ok": True, "result": {"seq": line["seq"], "plan": line["plan"]}}


def waiting_in(rows, now):
    return max((float(r.get("at") or 0) for r in rows if r.get("source", "operator") == "operator"
                and not r.get("delivered") and (r.get("id") or r.get("waiting") or
                float(r.get("at") or 0) >= now - SAID_MAX_AGE_S)), default=0.0)


def waiting_his(uid: str, *, now: float | None = None) -> float:
    """When his newest line still waiting on the row was written (not acknowledged), or
    0.0: what a row nobody carries is brought back for."""
    try:
        return waiting_in(_store().artifact_get(uid, SAID_SLOT) or [], time.time() if now is None else now)
    except Exception as e:  # noqa: BLE001
        _note("his waiting lines", e)
        return 0.0


def heard(rec, ev) -> None:
    """One worker event into the record's transcript buffer; written every `FLUSH_EVERY`."""
    try:
        d = getattr(ev, "data", None) or {}
        text = str(d.get("text") or d.get("label") or " ".join(
            str(d.get(k) or "") for k in ("action", "target") if d.get(k)) or "")
        if not text.strip():
            return                      # usage, progress, spawned: nothing to read, and they would spend the bound
        rec.transcript.append({"at": time.time(), "type": str(getattr(ev, "type", "") or ""),
                               "text": text[:EVENT_CHARS]})
        del rec.transcript[:-TRANSCRIPT_KEPT]          # a store that keeps failing never grows the buffer unbounded
        if len(rec.transcript) >= FLUSH_EVERY:
            flush(rec)
    except Exception as e:  # noqa: BLE001 — the transcript never breaks the worker it records
        _note("event", e)


def flush(rec) -> None:
    """Write the buffered events onto the row (appended, bounded) and empty the buffer."""
    uid = str(getattr(rec, "uid", "") or "")
    buf = list(getattr(rec, "transcript", None) or [])
    if not (uid and buf):
        return
    try:
        ts = _store()
        rows = list(ts.artifact_get(uid, TRANSCRIPT_SLOT) or [])
        ts.artifact_put(uid, TRANSCRIPT_SLOT, (rows + buf)[-TRANSCRIPT_KEPT:])
        if (ts.artifact_get(uid, TRANSCRIPT_SLOT) or [None])[-1] != buf[-1]:
            raise OSError("the row did not take the events")   # the store swallows its own failure: read it back
        del rec.transcript[:len(buf)]                           # only what reached the row leaves the buffer
    except Exception as e:  # noqa: BLE001
        _note("transcript", e)


def owes_death_notice(rec) -> bool:
    """A close whose ONE notice is the death's question (retry / another way / leave it, `ended._remember_ended`): a
    failure that was not his cancel, not a relay, not parked for a quota's reset — and that has NOTHING to say. A
    failure with a report is told by the delivery line (`session_finish._deliver`, composed from what it found or
    why it stopped); one with none by the death's question. Either way once (`notice:<row>` and `death:<id>` both
    spoke before)."""
    from nucleo.workers.handoff import operator_safe_summary
    from nucleo.workers.quota_wait import is_parked
    return (str(getattr(rec, "status", "") or "") != "cancelled" and not bool(getattr(rec, "ok", False))
            and not str(getattr(rec, "handoff", "") or "")       # V2-238: a relayed errand has not died
            and not operator_safe_summary(str(getattr(rec, "result_summary", "") or "")).strip()
            and not is_parked(getattr(rec, "uid", "")))         # …nor one parked for the quota's reset


def tell_death(rec) -> None:
    """The death's question, the ONE notice of a failed close (V2-222: a real death is PUSHED). Called by the ending's
    snapshot (`ended._remember_ended`) for every close that does not continue, before any fence of its own."""
    if not owes_death_notice(rec):
        return
    try:
        from nucleo.events import task_event      # a task matter, on its row (V2-851 F4)
        from nucleo.workers.handoff import operator_safe_summary
        goal = (getattr(rec, "goal", "") or "the background task").strip()[:70]
        why = operator_safe_summary(str(getattr(rec, "result_summary", "") or ""))[:200]
        task_event.told(f"The background task «{goal}» died without a result" + (f" ({why})" if why else "")
                        + " and will not retry by itself. Retry it, try another way, or leave it?",
                        task_id=str(getattr(rec, "uid", "") or ""), key=f"death:{rec.task_id}", ok=False,
                        ask=True)
    except Exception as e:  # noqa: BLE001 — the row still holds the failure
        _note("the death's notice", e)


def left_second(uid: str, rec, brings: str) -> None:
    """A second session for a task already waiting its turn (V2-941 Q4): what it brought of HIS — his answer, his lines
    queued on it — is written on the row, where the waiting session reads it; nothing of his, nothing written. Said
    once (`queue/left`), never a silent cancel. Never raises."""
    try:
        from nucleo import queue
        his = [t for t in [str(brings or "")] + [i.text for i in getattr(rec, "injects", []) if i.state == "pending" and not getattr(i, "intervention", None)
                                      and getattr(i, "source", "operator") == "operator"] if str(t or "").strip()]
        for t in his:
            said(uid, t, "operator")
        queue._say("left", queue._store().task_get(uid) or {"id": uid}, "owner", carried=len(his),
                   why="another session of this task already waits its turn")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"dispatch: a second session of {uid} could not leave its words on the row ({e!r})")
