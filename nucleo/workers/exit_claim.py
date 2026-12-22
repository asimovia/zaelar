"""One worker exit on its task. Reserve against the observed plan, then check again at the actual call.
A reservation alone cannot execute. A started call with no receipt must never be retried on a lost response.
"""
from __future__ import annotations

import time

from nucleo import runtime_ids
from nucleo.circuit import ledger
from nucleo.workers import ended, exit_review, task_record

SLOT = "worker_effects"
RESERVATION_S = 60  # only local preparation separates reserve from start
READ = "Nothing ran. Read the operator's update with `python -m nucleo.cli.bridge act state` and reassess before acting."


def version(uid):
    line = task_record.latest(ledger.store().artifact_get(uid, task_record.SAID_SLOT) or []) if uid else {}
    return line.get("seq", 0), line.get("plan", 0)


def requested(action, payload):
    """The time as requested, before lift converts a relative duration into the clock's absolute minute."""
    from nucleo.circuit import later
    inner = payload.get("payload") if action == "widget_data" else None
    return str(payload.get(later.RUN_AT) or (inner.get(later.RUN_AT) if isinstance(inner, dict) else "") or "").strip()


def _terms(action, payload):
    from nucleo.circuit import ask_trace
    from nucleo.request import consent_ask
    if action == "widget_data":
        from widgets import contract
        wid, act, inner = consent_ask.act_of({"action": action, "payload": payload})
        return consent_ask.act_terms(wid, act, contract.fold_aliases(wid, act, inner))
    if action == "schedule":
        payload = {**payload, "when": payload.get("when") or payload.get("schedule"),
                   "say": payload.get("say") or payload.get("prompt") or payload.get("text") or payload.get("what")}
        payload = {k: v for k, v in payload.items() if k not in ("schedule", "prompt", "text", "what", "if_late")}
    return [ask_trace.terms_of({"retained": {"action": action, "payload": payload}})]


def _keys(action, payload, original):
    """An untimed veto applies across clocks. A timed one names only that instruction and its resolved instant."""
    from nucleo.circuit import ask_trace, later
    terms = _terms(action, payload)
    when = payload.get(later.RUN_AT)
    if not when and not original and action != "schedule":
        return terms, terms
    late = later.if_late(payload.get(later.IF_LATE))
    clocks = list(dict.fromkeys([original or when, when or original]))
    return terms, [ask_trace.terms_of({"retained": {"act": term, "at": at, "late": late}})
                   for at in clocks for term in terms]


def scope_of(update):
    """Match the original call by the same declared slots that protect declined acts. Never store its payload."""
    from nucleo.workers import exit_gate
    if update.get("scope", "task" if update.get("decision") == "status" else "") == "task" and "act" not in update:
        return ["task"]
    act = update.get("act")
    if update.get("scope") != "act" or not isinstance(act, dict):
        return []
    action, payload = act.get("action"), act.get("payload")
    if not isinstance(payload, dict) or not payload or action not in ("schedule", *(s.action for s in exit_gate.EXITS)):
        return []
    from nucleo.circuit import later
    original = requested(action, payload)
    payload, bad = later.lift(action, payload)
    if bad or (action == "schedule" and not (payload.get("when") or payload.get("schedule"))):
        return []
    if action == "widget_data":
        from nucleo.request import consent_ask, send_receipt
        from widgets import contract
        wid, name, inner = consent_ask.act_of({"action": action, "payload": payload})
        if not send_receipt.is_send(act) or contract.would_refuse(wid, name, contract.fold_aliases(wid, name, inner)):
            return []
    return _keys(action, payload, original)[1]


async def routed_after(res) -> bool:
    """A reservation held only by his words the manager has not routed yet (`his_words`, CT4) waits for that decision;
    True: routed, the act goes again (each new hold is newer words, each waited for) — words that change this task are on its row by then and hold it, any other
    words let it go with no new question (INI-103-T2)."""
    from nucleo.conversation_host import sessions
    return (isinstance(res, dict) and bool(res.get("his_words"))
            and await sessions.routed(res["his_words"]["ivs"], res["his_words"]["account"]))


def _unread(line, row) -> dict:   # his words entered with or after the row's last ones, unrouted in ITS account's inbox
    from nucleo.conversation_host import sessions
    from observability import identity
    e = line.get("entered") or ((row.get("progress") or {}).get(ledger.CARD) or {}).get("entered") or {}
    acct = str(e.get("account") or identity.user_id())
    ivs = sessions.words_entered_since(int(e.get("ms") or 0), set(e.get("ivs") or ()), acct)
    return {"ivs": ivs, "account": acct} if ivs else {}


def _blocked(rec, row, line, expected, timed, terms):
    if (getattr(rec, "status", "") == "cancelled" or row.get("state") not in ledger.store().LIVE_STATES
            or ended.paused(row)):
        return "inactive"
    if (line and not line.get("decision")) or any(i.state == "pending" and i.source == "operator"
            and not getattr(i, "intervention", None) for i in getattr(rec, "injects", ())):
        return "pending"
    if expected[0] != line.get("seq", 0):
        return "superseded"
    for key in ["task", *terms]:
        intent = line.get("intents", {}).get(key, {})
        if intent.get("plan", 0) > expected[1]:
            return "superseded"
        if intent.get("decision") in ("wait", "stop") or (intent.get("decision") == "defer" and not timed):
            return "held"
    return ""


class Claim:
    def __init__(self, rec, action, payload, expected, original, review):
        from nucleo import dispatch
        from nucleo.circuit import later

        self.rec, self.uid, self.expected = rec, str(getattr(rec, "uid", "") or ""), expected
        self.live = bool(getattr(rec, "_token", "")) or dispatch.get_record(getattr(rec, "task_id", "")) is rec
        self.payload, self.action, self.review = payload, action, dict(review or {})
        self.effective = self.review.pop("held_effective", "")
        self.original = original or requested(action, payload)
        self.terms, self.keys = _keys(action, payload, original)
        self.scheduling = bool(payload.get(later.RUN_AT)) or action == "schedule"
        if original and not self.scheduling:
            self.keys += self.terms  # due now: both the original clock and the immediate dispatch
        self.effect, self.line, self.owner, self.unread = "", {}, runtime_ids.request_token(), {}

    def _move(self, stage):
        from nucleo.circuit import later
        art = ledger.store().artifact_read(self.uid, later.SLOT) or {}
        call = exit_review._clock(self.payload, art) if art.get("origin_review") else self.payload
        origin = art.get("origin_review") or {}
        proof = origin.get("review") or self.review
        self.ref = exit_review.exact(call) if proof or origin else ""
        pin = stage == "start" and not self.scheduling
        expected = origin.get("effective") or proof.get("effective") or self.effective
        moved = False
        if self.action == "widget_data" and (expected or stage == "question" or self.scheduling):
            actual = exit_review.exact(call, effective=True, pin=pin)
            moved = any(value and value != actual for value in (expected, proof.get("effective"), self.effective))
            self.effective = actual
        with ledger.store().artifact_edit(self.uid, task_record.SAID_SLOT, SLOT, exit_review.SLOT, later.SLOT) as (row, slots):
            rows = slots.get(task_record.SAID_SLOT, [])
            self.line = task_record.latest(rows)
            from nucleo import dispatch
            reason = _blocked(self.rec, row, self.line, self.expected, self.scheduling, self.terms + self.keys)
            if moved:
                reason = "permission"
            self.unread = _unread(self.line, row)
            if task_record.waiting_in(rows, time.time()) or self.unread:
                reason = "pending"
            if self.live and dispatch.get_record(self.rec.task_id) is not self.rec:
                reason = "session"
            if not reason and stage != "question":
                reason = exit_review.check(self, row, slots, self.ref)
            effects = slots.get(SLOT, {})
            if stage in ("reserve", "question"):
                if reason:
                    return reason
                for key, entry in effects.items():
                    if set(self.keys).intersection(entry["keys"]):
                        self.effect = key
                        if entry["state"] != "reserved" or time.time() < entry["until"]:
                            return "duplicate"
                if stage == "question":
                    return ""
                self.replaced = bool(self.effect)
                self.effect = self.effect or runtime_ids.new_id("efx", effects)
                effects[self.effect] = dict(state="reserved", keys=self.keys, owner=self.owner,
                                            until=time.time() + RESERVATION_S, seq=self.expected[0], plan=self.expected[1])
                slots[SLOT] = effects
            elif (entry := effects.get(self.effect, {})).get("state") != "reserved" or entry.get("owner") != self.owner:
                return "displaced"
            elif time.time() >= entry["until"]:
                return "expired"
            elif reason:
                del effects[self.effect]
            else:
                entry["state"] = "started"
            return reason

    def origin(self):
        return {"plan": self.expected[1], "seq": self.expected[0], "keys": self.keys, "effective": self.effective,
                "review": self.review, "effect_id": self.effect, "ref": self.ref or exit_review.exact(self.payload)}

    def check(self, stage):
        try:
            reason = self._move(stage)
        except Exception:  # noqa: BLE001 — no store, no exit
            reason = "store"
        accepted = "reclaimed" if stage == "reserve" and getattr(self, "replaced", False) else "accepted"
        task_record.trace(self.uid, self.review or self.line, stage, "scheduler" if self.scheduling else "executor",
                          act_ref=self.keys[0], effect_id=self.effect, reason=reason or accepted,
                          authorization_id=self.review.get("authorization_id", ""), current_seq=self.line.get("seq", 0))
        if reason:
            message = {"duplicate": "Already reserved or attempted. Check the receipt before acting.",
                       "inactive": "The task is inactive or paused. Nothing ran.",
                       "held": "The reviewed instruction holds this act. Nothing ran.",
                       "store": "Could not verify the task. Nothing ran."}.get(reason, READ)
            return {"ok": False, "error": message, "outcome": "not_run", **({"his_words": self.unread} if self.unread else {})}
        self.started = time.monotonic()
        return None

    def finish(self, result):
        result = result if isinstance(result, dict) else {}
        state = ("not_run" if result.get("outcome") == "not_run" else "scheduled" if result.get("scheduled")
                 else "accepted" if result.get("ok") else "uncertain")
        elapsed = round((time.monotonic() - self.started) * 1000)
        try:
            with ledger.store().artifact_edit(self.uid, SLOT) as (_, slots):
                entry = slots[SLOT].get(self.effect, {})
                if entry.get("owner") != self.owner or entry.get("state") != "started":
                    state = "displaced"
                elif state == "not_run":
                    del slots[SLOT][self.effect]
                else:
                    entry["state"] = state
        except Exception:  # noqa: BLE001 — started remains a barrier
            state = "store"
        task_record.trace(self.uid, self.review or self.line, "result", "scheduler" if self.scheduling else "executor",
                          act_ref=self.keys[0], effect_id=self.effect, reason=state, execution_ms=elapsed,
                          authorization_id=self.review.get("authorization_id", ""))


def reserve(rec, action, payload, expected, *, stage="reserve", original="", review=None, immediate=False):
    from nucleo.circuit import later
    from nucleo.request import send_receipt
    if (action == "widget_data" and (immediate or not payload.get(later.RUN_AT))
            and not send_receipt.is_send({"action": action, "payload": payload})):
        return None, None
    claim = Claim(rec, action, payload, expected, original, review)
    if immediate:
        claim.scheduling = False
        claim.keys += claim.terms  # reserve the approved clock and the immediate effect together
    return claim, claim.check(stage)
