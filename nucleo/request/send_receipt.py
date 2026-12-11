"""nucleo/request/send_receipt.py — his yes sent it; the connector says what happened; he hears ONE final line (V2-931).

A final line said before the connector's receipt can only be a guess.

So the engine itself follows the order it just queued (`follow`): it reads the connector's own receipt — the order's
own outbox row, by its `ref`; the card's declared end state for an act with none — and says the line from it: «Message
sent.», or «could not be sent: why». With no receipt inside `RECEIPT_S` it says ONCE that it is not confirmed yet, keeps
looking, and tells him when it lands. The errand's row ends when its last act's receipt does (`errand_end`).
"""
from __future__ import annotations

import asyncio
import time

from loguru import logger
from nucleo.request import errand_end


def _note(e: Exception) -> None:
    logger.debug(f"send_receipt: {type(e).__name__}: {e}")


#: How long the final line waits for the receipt before it says, once, it is not confirmed yet; how long a late one is
#: still followed (and told when it lands); how often the card is looked at; how often an unchanged store is re-read.
RECEIPT_S, LATE_S, POLL_S, REREAD_S = 30.0, 600.0, 1.0, 30.0
_UNMET = {"failed": "send_failed", "other": "send_other"}   # the verdict code of each receipt not done
#: The rows whose send the engine took to its receipt (now or earlier): the receipt is their verdict. Bounded.
_following, _taken, _tasks = set(), {}, set()


def is_send(retained: dict | None) -> bool:
    """Is the act a question retained one that LEAVES the machine (a card's send)?"""
    try:
        from nucleo import on_his_behalf as _ob
        from nucleo.workers import exit_gate
        if str((retained or {}).get("action") or "") != "widget_data":
            return False
        wid, act, _inner = _ob._resolve((retained or {}).get("payload") or {})
        return bool(wid and act) and exit_gate.leaves(wid, act)
    except Exception as e:  # noqa: BLE001
        _note(e)
        return False


def family(wid: str, action: str, payload: dict | None) -> str:
    """The lines of this leaving act (`nucleo/wording.LINES`): "send" for a message, "act" for anything else — read
    off its declared event type (`exit_risk.family`), so a group created is never told as «message sent»."""
    from nucleo.workers import exit_risk
    return exit_risk.family(wid, action, payload)


def family_of(retained: dict | None) -> str:
    """`family` of the act a question retained; "" when it does not leave the machine."""
    if not is_send(retained):
        return ""
    from nucleo import on_his_behalf as _ob
    return family(*_ob._resolve((retained or {}).get("payload") or {}))


#: The row slot of the leaving acts this request already took to their receipt: `[{terms, at}]`.
LANDED = "landed_acts"


def _terms(wid: str, action: str, payload: dict | None) -> str:
    """One leaving act's identity, read BEFORE it runs: the call and the text that leaves (its own, or its card's)."""
    from nucleo.circuit import ask_trace
    from nucleo.workers.exit_risk import _card_values
    call = {k: v for k, v in dict(payload or {}).items() if k != "playbook"}     # the door's own mark is not a term
    text = str(call.get("text") or _card_values(wid, action, call).get("text") or "")
    return ask_trace.terms_of({"retained": {"widget": wid, "action": action, "payload": call, "text": text}})


def landed(uid: str, wid: str, action: str, payload: dict | None) -> bool:
    """Did THIS request already take this very act to its receipt? Then it is done: the exit door never asks about it
    again nor runs it twice (a session relaunched or resumed after its send repeats the call; measured 2026-11-18: a
    message already sent kept a «shall I send it?» open for forty minutes, and his next order fell into it)."""
    try:
        from nucleo.circuit import ledger
        t = _terms(wid, action, payload)
        return bool(uid and t) and any(r.get("terms") == t for r in (ledger.store().artifact_get(uid, LANDED) or []))
    except Exception as e:  # noqa: BLE001 — unread: the door decides as before
        _note(e)
        return False


def _mark_landed(uid: str, wid: str, action: str, payload: dict | None, terms: str = "") -> None:
    try:
        from nucleo.circuit import ledger
        rows = list(ledger.store().artifact_get(uid, LANDED) or [])
        from nucleo.workers.exit_risk import act_identity
        rows.append({"terms": terms or _terms(wid, action, payload), "act": act_identity(wid, action, payload),
                     "at": time.time()})
        ledger.store().artifact_put(uid, LANDED, rows[-8:])
    except Exception as e:  # noqa: BLE001
        _note(e)


def end_state(wid: str, action: str, payload: dict | None):
    """The send's declared end state (its outbox row as sent), rendered BEFORE the act runs — its baseline is what
    the card showed before. None when the act declares none."""
    try:
        from nucleo.circuit import spec
        return spec.render(wid, action, payload) or None
    except Exception as e:  # noqa: BLE001
        _note(e)
        return None


def _ref_of(result) -> str:
    """The order's reference in the card's answer, whatever doors wrapped it (`result`, `data`; never a view row)."""
    todo = [result]
    while todo:
        d = todo.pop(0)
        if isinstance(d, dict):
            if d.get("ref"):
                return str(d["ref"])
            todo += [d.get("result"), d.get("data")]
    return ""


def _own_row(wid: str, ref: str) -> dict | None:
    """The order's own outbox row on its card, by its `ref`: None when `ref` names none (no `ref`, or the card DECLARES
    no outbox keyed by it), {} while the card's owner has not queued it yet — it is its end state from acceptance."""
    from nucleo.circuit import verify
    from widgets import rows
    if not ref or (rows.declared(str(wid or "").split("::", 1)[0]).get("outbox") or {}).get("id") != "ref":
        return None
    return next((r for r in (verify.card_view(wid) or {}).get("outbox") or []
                 if isinstance(r, dict) and str(r.get("ref") or "") == ref), {})


def receipt(wid: str, ref: str, done_when) -> tuple[str, str]:
    """`("sent", "")`, `("other", who)`, `("failed", why)` or `("", "")` (nothing yet), off the order's row or its end state."""
    from nucleo.circuit import verify
    try:
        if (row := _own_row(wid, ref)) is not None:
            st, why = str(row.get("state") or ""), str(row.get("reachedName") or row.get("reason") or row.get("state") or "")
            return ("", "") if st in ("", "queued", "unconfirmed") else ("sent", "") if st == "sent" else (st if st == "other" else "failed", why)
        if done_when and verify.check(done_when) is True:
            return "sent", ""
    except Exception as e:  # noqa: BLE001
        _note(e)
    return "", ""


def _version(wid: str):
    """What the card's receipt is a function of: its store as it stands (`store.version`). None = cannot be told, and
    the receipt is then read every time."""
    try:
        from widgets import store
        return store.version(str(wid or "").split("::", 1)[0].strip().lower())
    except Exception as e:  # noqa: BLE001
        _note(e)
        return None


async def _say(uid: str, stage: str, key: str, **fmt) -> None:
    """One line of the send, by the out-of-turn mouth, once per stage of that send — about what he asked for."""
    try:
        from nucleo import wording
        from nucleo.circuit import ledger
        from nucleo.pulse import notices
        row = ledger.store().task_get(uid) or {}
        line = await wording.said(key, about=str(row.get("title") or row.get("goal") or "")[:200], **fmt)
        if line:
            await notices.notify("zaelar", line, key=f"send:{uid}:{stage}", kind="info")
    except Exception as e:  # noqa: BLE001
        _note(e)


async def follow(uid: str, wid: str, action: str, payload: dict | None, result, done_when, *, terms: str = "",
                 receipt_s: float | None = None, late_s: float | None = None, poll_s: float | None = None, counted: bool = False) -> str:
    """The send was queued on his yes: wait for the connector's own receipt and say the ONE final line from it —
    «Message sent.» when it lands, «could not be sent: why» when it fails; past `receipt_s` with neither, say once that
    it is not confirmed yet and tell him when it is. The task's row ends with the same verdict the line says. Returns
    `sent` · `failed` · `unconfirmed`."""
    from nucleo import circuit
    receipt_s = RECEIPT_S if receipt_s is None else receipt_s
    late_s = LATE_S if late_s is None else late_s
    poll_s = POLL_S if poll_s is None else poll_s
    ref, t0, told_late = _ref_of(result), time.monotonic(), False
    from nucleo import wording
    fam = family(wid, action, payload)
    _following.add(uid)
    _taken[uid] = time.time(); errand_end.bound(_taken); errand_end.began(uid, already=counted)   # noqa: E702
    seen, read_at = None, None
    try:
        while True:
            # The receipt is the card's whole view, read on the loop: it is read when the card's store CHANGED (the
            # connector's receipt is a write) and otherwise every `REREAD_S`, never once per poll. Measured on a live
            # engine (2026-11-19): ten minutes of an unanswered send re-read the card every poll and held the loop
            # 1–5 s each time.
            ver, state, why = _version(wid), "", ""
            if ver is None or ver != seen or read_at is None or time.monotonic() - read_at >= REREAD_S:
                seen, read_at = ver, time.monotonic()
                state, why = receipt(wid, ref, done_when)
            if state == "sent":
                _mark_landed(uid, wid, action, payload, terms)
                if errand_end.landed(uid):          # the errand's LAST act: its line, its verdict
                    await errand_end.end(uid, fam)
                return "sent"
            if state in ("failed", "other"):        # not done: it did not leave, or it reached somebody else
                errand_end.failed(uid)
                await _say(uid, state, wording.line(fam, state), why=why)
                circuit.settle(row=uid, verdict="unmet", why=_UNMET[state], outcome=str(why or ""))
                return state
            waited = time.monotonic() - t0
            if waited >= late_s:
                circuit.settle(row=uid, verdict="unverifiable", why="no_receipt")
                return "unconfirmed"
            if waited >= receipt_s and not told_late:
                told_late = True
                await _say(uid, "late", wording.line(fam, "late"))
            await asyncio.sleep(poll_s)
    except Exception as e:  # noqa: BLE001 — a watcher that broke ends the row: never running for ever on the lane
        logger.warning(f"send_receipt: the receipt of {uid} was not followed — {e!r}")
        circuit.settle(row=uid, verdict="unverifiable", why="receipt_lost", outcome=repr(e))
        return "unconfirmed"
    finally:
        _following.discard(uid) if errand_end.let_go(uid) else None      # the errand's other acts still followed


def follow_again(uid: str) -> bool:
    """After a restart: a row whose act went is followed to its receipt again, from the end state on the row (its card,
    its action and its `done_when`, `record_end_state`). False when the row keeps none."""
    from nucleo.circuit import spec
    e = spec.of_task(uid) or {}
    if e.get("source") != "send" or not (e.get("widget") and e.get("action") and e.get("done_when")):
        return False
    errand_end.close(uid)          # after a restart its session is over: the receipt alone ends the row
    follow_soon(uid, str(e["widget"]), str(e["action"]), dict(e.get("call") or {}), {"ref": str(e.get("ref") or "")},
                e["done_when"])
    return True


def follow_soon(uid: str, wid: str, action: str, payload: dict | None, result, done_when, terms: str = "") -> None:
    """Schedule `follow` on the running loop (the answer door never waits for a connector)."""
    errand_end.began(uid); _taken[uid] = time.time()   # noqa: E702 — counted and owned NOW: a session closing first waits
    try:
        task = asyncio.get_running_loop().create_task(follow(uid, wid, action, payload, result, done_when, terms=terms, counted=True))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
    except RuntimeError as e:
        errand_end.let_go(uid)
        _note(e)


async def run_followed(rec, action: str, payload: dict, run, *, released: bool = True) -> dict:
    """A worker's act run with NO question — a send his order released, or ANY act whose answer names its own outbox row
    (an archive: `safe`, yet an act the errand took out, V2-965) — is followed to its receipt like a confirmed one."""
    from nucleo import on_his_behalf as _ob
    wid, act, inner = _ob._resolve(payload or {}) if action == "widget_data" else ("", "", {})
    dw = end_state(wid, act, inner) if wid and act else None          # its baseline: BEFORE the act
    terms = _terms(wid, act, inner) if wid and act else ""
    result = await run()
    ok = isinstance(result, dict) and result.get("ok")
    if wid and act and ok and (released or _own_row(wid, _ref_of(result)) is not None):
        uid = str(getattr(rec, "uid", "") or "")
        record_end_state(uid, wid, act, inner, done_when=dw, result=result)
        __import__("nucleo.circuit.waits", fromlist=["x"]).follows(uid)    # its row follows the receipt, as a yes's
        follow_soon(uid, wid, act, inner, result, dw, terms)
    return result


def followed(uid: str) -> bool:
    """Is this task's send being followed to its receipt right now? (Its final line is the engine's.)"""
    return uid in _following


def owns_the_verdict(uid: str) -> bool:
    """Did the engine take this task's send to the connector's receipt (now, or it already landed)? Then the RECEIPT
    is the task's verdict and ends its row (`errand_end`): the session's own close never reads its goal as unmet nor
    relaunches it — a session that ended before its receipt was judged «unmet» and relaunched a sent message."""
    return bool(uid) and (uid in _following or uid in _taken)


def record_end_state(uid: str, wid: str, action: str, payload: dict | None, said: str = "", *, done_when=None,
                     result=None) -> None:
    """The send ran: its declared end state (the outbox row) goes on the task's row, where `bridge act verify` and the
    task's close read it. Not owed to the circuit's own tick: `follow` reads the receipt and ends the row."""
    if not uid:
        return
    try:
        from nucleo.circuit import spec
        ref = _ref_of(result)       # an order with its own row ends as THAT row sent: never a clause painted with his
        dw = ({"widget": wid, "collection": "outbox", "where": {"ref": ref, "state": "sent"}}   # words for the person
              if _own_row(wid, ref) is not None else done_when or spec.render(wid, action, payload))
        if not dw:
            return
        e = spec.open(dw, text=said, source="send", widget=wid, action=action, task_id=uid, replaceable=False)
        if e is not None:
            from nucleo.workers.exit_risk import act_identity
            e["act"] = act_identity(wid, action, payload)    # THIS act — another one may share its clause
            e["call"] = {k: v for k, v in dict(payload or {}).items() if not str(k).startswith("_")}   # after a
            e["ref"] = ref                                                  # restart: followed again with both
            spec.withdraw(e)
            spec.persist(uid, e)
    except Exception as e:  # noqa: BLE001
        _note(e)
