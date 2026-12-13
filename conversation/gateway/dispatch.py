"""Reads and actions through the `Tools` port. An action is submitted ONCE and never retried blind.

Before `Tools.call` of an action — the last point the manager controls — one transaction checks again: the lease
(fencing, I5), the writes switch, and the effect still `claimed` (never resubmitted from any other state). Then the
effect moves to `submitting` and commits BEFORE the call (the write-ahead). Whatever comes back maps to one state; an exception or a timeout is `submission_unknown`,
which keeps its slot and is reconciled by looking, never by sending again.
"""
from __future__ import annotations

import asyncio
import hashlib

from conversation.gateway import authority
from conversation.gateway.outbox import FLAGS, Gateway
from conversation.ports import RECEIPT_FIELDS, ToolCall, ToolResult, Tools
from conversation.ledger.items import TRANSITIONS, UNRESOLVED
from conversation.types import EffectClass, ItemKind


def _shown(data) -> str:
    """What an act's door answered, as its event carries it: bounded, never the whole of it."""
    return _whole(data)[:400]


def _settled(status: str) -> str:
    """The provider's answer → the effect's state. Anything not clearly accepted or refused is unknown."""
    if status == "ok":
        return "provider_accepted"
    if status in ("rejected", "failed"):
        return "rejected"
    return "submission_unknown"


def status_of(state: str) -> str:
    """A reserved effect's state as a step's status: `ok` only when the provider accepted it — an unknown submission is
    never read as done. One mapping for a repeat and for what an order that ran again inherits."""
    return "ok" if state == "provider_accepted" else "refused"


def went(status: str) -> bool:
    """May the act have happened? Yes unless it was refused before it left, or the provider itself said no: accepted
    and unknown both mean the world may hold it, and nothing that read «it never happened» may order it again."""
    return status != "refused" and _settled(status) != "rejected"


async def read(gw: Gateway, tools: Tools, call: ToolCall, deadline_mono_ms: int, ctx=None) -> ToolResult:
    """A read goes straight to the port — only a read (the catalog says so), without the model's attribution
    hint, under its deadline: no seal, no reservation, nothing to undo. What it answered is said (`answered`), as an
    act's receipt is: its first characters, its length and its hash — a read the model reasoned from is observable."""
    spec = gw.specs().get(call.name)
    if spec is None or spec.effect_class is not EffectClass.READ:
        return ToolResult("refused", data={"reason": "not_a_read"})
    args = authority.own_args(spec, call.args)
    budget = max(1, deadline_mono_ms - gw.clock.mono_ms())
    try:
        result = await asyncio.wait_for(tools.call(call.name, args, effect_id=None, idempotency_key=None,
                                                   deadline_mono_ms=deadline_mono_ms), timeout=budget / 1000)
    except asyncio.TimeoutError:
        result = ToolResult("failed", data={"reason": "timeout"})
    whole = _whole(result.data)
    gw._note("answered", ctx, tool=call.name, status=result.status, result=whole[:400], chars=len(whole),
             sha=hashlib.sha256(whole.encode("utf-8", "replace")).hexdigest()[:16])
    gw._flush()
    return result


def _whole(data) -> str:
    import json
    try:
        return json.dumps(data, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return str(data)


async def submit(gw: Gateway, tools: Tools, effect_id: str, deadline_mono_ms: int) -> ToolResult | None:
    """Submit a claimed effect. None when it did not go (disabled, fenced, already past `claimed`)."""
    def gate(b):
        row = b.get(effect_id)
        if row is None or row["kind"] != str(ItemKind.EFFECT):
            gw._note("refused", None, effect=effect_id, reason="no_reservation")
            b.tx.put(FLAGS, "write_disabled", {"on": True, "reason": "a call reached dispatch without a reservation",
                                               "t_ms": b.now})
            gw._note("write_disabled", None, reason="no_reservation")
            return None
        if row["state"] != "claimed":
            gw._note("refused", None, effect=effect_id, reason="not_claimed", state=row["state"])
            return None
        if (b.tx.get(FLAGS, "write_disabled") or {}).get("on"):
            gw._note("refused", None, effect=effect_id, reason="write_disabled")
            return None
        b.move(effect_id, "submitting")
        gw._note("submitted", None, effect=effect_id, tool=row["data"]["tool"], req=row["data"].get("req"),
                 run=row["data"].get("run"))
        return row
    row = gw._decide(gate)
    if row is None:
        return None
    budget = max(1, deadline_mono_ms - gw.clock.mono_ms())
    try:
        result = await asyncio.wait_for(tools.call(row["data"]["tool"], row["data"]["args"], effect_id=effect_id,
                                                   idempotency_key=effect_id, deadline_mono_ms=deadline_mono_ms),
                                        timeout=budget / 1000)
    except asyncio.CancelledError:
        _settle_unknown(gw, effect_id, "cancelled")        # the call may have gone: unknown, never resent
        raise
    except Exception as e:  # noqa: BLE001 — whatever the adapter raised, we do not know whether it went
        result = ToolResult("unknown", data={"error": type(e).__name__})
    to = _settled(result.status)

    def settle(b):
        b.move(effect_id, to, data={"receipt": result.receipt,     # a repeat reads its verdict back — and what it
                                    "said": _shown(result.data),  # said, which an order run again reads as its step
                                    "kept": _kept(result.data),   # the receipt's fields TIMELINE draws it from
                                    **_verdict(result.data, gw.cfg.verdicts)})
        gw._note("unknown" if to == "submission_unknown" else "receipt", None, effect=effect_id, state=to,
                 req=row["data"].get("req"), run=row["data"].get("run"), status=result.status,
                 result=_shown(result.data), **_verdict(result.data, gw.cfg.verdicts))
    gw._decide(settle)
    return result


def _kept(data) -> dict:
    """The receipt's declared fields (`RECEIPT_FIELDS`: class, handle, a refusal's code and field), structured and
    short — never the door's prose."""
    if not isinstance(data, dict):
        return {}
    return {k: str(data[k])[:80] for k in RECEIPT_FIELDS if isinstance(data.get(k), (str, int)) and str(data[k]).strip()}


def _verdict(data, verdicts) -> dict:
    """What the act's effect was read back as (`done`, and `why` when the screen had nothing to do), on the receipt
    event itself: the result beside it is cut, the verdict never. Only a value of the host's vocabulary
    (`Config.verdicts`) is a verdict — a door's own `done: <act>` from before them is not."""
    if not isinstance(data, dict) or data.get("done") not in verdicts:
        return {}
    return {"done": data["done"], **({"why": data["why"]} if isinstance(data.get("why"), str) else {})}


def _settle_unknown(gw: Gateway, effect_id: str, why: str) -> None:
    def fn(b):
        if (b.get(effect_id) or {}).get("state") == "submitting":
            b.move(effect_id, "submission_unknown", reason=why)
            gw._note("unknown", None, effect=effect_id, reason=why)
    gw._decide(fn)


def reconcile(gw: Gateway, effect_id: str, found: str, receipt: dict | None = None) -> None:
    """An unknown submission, settled by LOOKING at the provider (`found`: provider_accepted | rejected). A receipt
    for an effect we never reserved cuts the writes."""
    def fn(b):
        if b.get(effect_id) is None:
            b.tx.put(FLAGS, "write_disabled", {"on": True, "reason": "a receipt without a reservation", "t_ms": b.now})
            gw._note("write_disabled", None, effect=effect_id, reason="receipt_without_reservation")
            return
        b.move(effect_id, found, data={"receipt": receipt})
        gw._note("reconciled", None, effect=effect_id, state=found)
    gw._decide(fn)


def sweep(gw: Gateway, view, *, live_runs: set, now_ms: int, unknown_ms: int, receipt=None) -> list[dict]:
    """The clock's turn over the reservations (V2-943 follow-up, 2026-11-21): nothing stays in OPEN for ever.

      · `claimed` with no run alive to submit it was provably never sent → `withdrawn`;
      · an unknown submission (`submission_unknown`, or one already `unresolved`) is settled by the act's own door when
        it can tell (`receipt(effect_id)` → provider_accepted | rejected | None), never resent;
      · `submission_unknown` past `unknown_ms` with no receipt → `unresolved`: out of OPEN, and returned so the
        person is told ONCE that we do not know whether it went through — never that it did not.

    Reads first (`view`): an idle conversation opens no write transaction. Returns the rows that became unresolved."""
    rows = [r for _k, r in view.scan("items", ("claimed", "submission_unknown", UNRESOLVED))
            if r["kind"] == str(ItemKind.EFFECT)]
    todo = []
    for r in rows:
        found = receipt(r["id"]) if receipt is not None and r["state"] != "claimed" else None
        if found in ("provider_accepted", "rejected"):
            todo.append((r["id"], found, "receipt"))
        elif r["state"] == "claimed" and r["data"].get("run") not in live_runs:
            todo.append((r["id"], "withdrawn", "no_run"))
        elif r["state"] == "submission_unknown" and now_ms - r.get("updated_ms", now_ms) >= unknown_ms:
            todo.append((r["id"], UNRESOLVED, "deadline"))
    if not todo:
        return []
    lapsed = []

    def fn(b):
        for eid, to, why in todo:
            row = b.get(eid)
            if row is None or to not in TRANSITIONS[ItemKind.EFFECT].get(row["state"], ()):
                continue                            # moved meanwhile: its new state decides
            b.move(eid, to, reason=why)
            gw._note("reconciled" if why == "receipt" else to, None, effect=eid, state=to, reason=why)
            if to == UNRESOLVED:
                lapsed.append(row)
    gw._decide(fn)
    return lapsed


def recover(gw: Gateway) -> list[str]:
    """After a restart: `claimed` is provably not sent (the clock's first sweep withdraws it, no run is alive); `submitting` may or may not have gone —
    `submission_unknown`, never resent."""
    def fn(b):
        out = []
        for row in b.items(ItemKind.EFFECT, ("submitting",)):
            b.move(row["id"], "submission_unknown", reason="restart")
            gw._note("unknown", None, effect=row["id"], reason="restart")
            out.append(row["id"])
        return out
    return gw._decide(fn)
