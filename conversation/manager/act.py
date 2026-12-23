"""One call through the gateway and its limits: the act, its receipt, the run's real steps and its read budget.
Split out of `run.py`; it imports only `ending`."""
from __future__ import annotations

from typing import TYPE_CHECKING

from conversation import guard
from conversation.gateway import dispatch
from conversation.gateway.outbox import DECLINED, PERSON_SPEAKING, WHY, Claimed, Read, asked
from conversation.manager import claims as CL
from conversation.manager import hold
from conversation.ports import SOUND, ToolCall, ToolResult
from conversation.types import EffectClass
from conversation.manager.ending import COVER, DOOR, _emit

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation, Running


async def _tool(conv: "Conversation", r: "Running", call: ToolCall) -> ToolResult:
    held = r.actions_held or (PERSON_SPEAKING if r.claimed and conv.inbox.pending() else None)
    decision = conv.gw.request(r.ctx, call, held=held)   # a run that acted and was not restarted: words of his it
                                                         # has not read hold its next act, as his open voice does
    deadline = conv.clock.mono_ms() + conv.cfg.tool_ms
    if isinstance(decision, Read):
        t_tool = conv.clock.mono_ms()
        with guard.measured(conv.em, conv.cfg, "tools", {"run": r.run_id}):
            result = await dispatch.read(conv.gw, conv.tools, call, deadline, ctx=r.ctx)
        r.stages["tools_ms"] = r.stages.get("tools_ms", 0) + conv.clock.mono_ms() - t_tool
        with conv.store.tx(conv.lease) as tx:
            CL.remember(tx, result.evidence, conv.clock.now_ms(), conv.cfg.evidence_ttl_ms)
        return result
    if isinstance(decision, Claimed):
        r.effects[call.call_id], r.effect_open = decision.effect_id, True  # its reservation; in flight never cut, landed = a rerun finds its row
        try:
            result = await _act(conv, r, call, decision, deadline)
        finally:
            r.effect_open = False
        if isinstance(result.data, dict) and (why := WHY.get(result.data.get("reason"))):
            result.data.setdefault("why", why)      # its door's refusal, said what it means: the one table
        if dispatch.went(result.status):
            r.claimed = True                        # it went out — landed, or we cannot tell: the run is never
        return result                               # restarted, and his next words FOLLOW it
    r.acts_refused.append(call.name)
    if decision.reason == PERSON_SPEAKING and r.interrupt is None and hold.holds_order(conv, r):
        r.interrupt = "held"            # his voice held an ACT: the order goes back to the inbox at the checkpoint —
        return ToolResult("refused", data={"reason": decision.reason})    # never over a stop or the liveness that
    #                                                                       landed first; the model never reads this
    why = WHY.get(decision.reason)                  # a bare reason was repeated to the step cap: say what it means
    return ToolResult("refused", data={"reason": decision.reason, **({"why": why} if why else {})})


async def _act(conv: "Conversation", r: "Running", call: ToolCall, claimed: Claimed, deadline: int) -> ToolResult:
    """A local act, reserved once: submitted through the one dispatch (written ahead, never resent). The same
    operation on the same entries is the same row — never sent twice; the model is told where it stands. An act that
    did not land is one the reply says (`acts_refused`), never a silence."""
    t_tool = conv.clock.mono_ms()
    with guard.measured(conv.em, conv.cfg, "tools", {"run": r.run_id}):
        result = await dispatch.submit(conv.gw, conv.tools, claimed.effect_id, deadline)
    r.stages["acts_ms"] = r.stages.get("acts_ms", 0) + conv.clock.mono_ms() - t_tool     # never the reads' budget
    if result is None:
        standing = conv.gw.standing(claimed.effect_id)        # a repeat: where it stands, with its verdict
        result = ToolResult(dispatch.status_of(standing["state"]), data={**standing, "repeat": claimed.repeat})
    if result.status == "ok" and result.evidence:   # what an act answered backs a figure, as a read's answer does
        with conv.store.tx(conv.lease) as tx: CL.remember(tx, result.evidence, conv.clock.now_ms(), conv.cfg.evidence_ttl_ms)
    data = result.data if isinstance(result.data, dict) else {}
    if data.get(DECLINED) is True:
        r.actions_held = DECLINED
    if data.get("says") == DOOR and data.get("ask_id") and not str(data.get("asked") or "").strip():
        raise RuntimeError("Question unavailable")  # End through the run's failure path before any later action.
    if data.get("says") == DOOR and data.get("asked"):   # it waits for his yes: the gate says ITS question, tied to its
        r.door_gen = str(data.get("ask_gen") or "")
        r.door_line, r.door_asks = str(data["asked"]).strip(), str(data.get("ask_id") or "")   # row — never the model
    r.actions_held = asked(data) or r.actions_held   # it asks him (refused, or several to pick): only reads this answer
    if result.status != "ok":
        r.acts_refused.append(call.name)
        if data.get("says") == DOOR and data.get("verdict") == "asked" and str(data.get("why") or "").strip():
            r.door_line = str(data["why"]).strip()  # its door's own question, as is (H6: reworded, «it is set» was added
            # over nothing); a reason with no sentence of the card's is the model's to tell, never said raw
    elif data.get("says") == DOOR and not data.get("asked") and met(data):   # its door's own (never over a question)
        r.door_line = str(result.data.get("say") or "").strip()      # dialogue, never reworded — once its effect is met
    elif isinstance(result.data, dict) and result.data.get("says") == COVER:
        r.handed += 1                        # it only handed his words on: the cover answers for it (`cover.handed`)
    r.sounding = result.status == "ok" and isinstance(result.data, dict) and result.data.get("says") == SOUND
    return result                            # its LAST act started what he hears: the reply is written, not spoken


def met(data: dict) -> bool:
    """May an act's own line be spoken as is? Only when its receipt says the effect was read back (`done: met`), or
    says nothing of it: an act whose effect is `unmet`, only `started` or `unverifiable` is the model's to tell."""
    return "done" not in data or data.get("done") == "met"


#: the call ids of the run's own repair steps: never a read
ORDERS_ID, CLAIMS_ID, READS_ID, STEPS_ID = "orders", "claims", "reads", "steps"


PSEUDO = frozenset({ORDERS_ID, CLAIMS_ID, READS_ID, STEPS_ID})


READS_DONE = "no more reads this turn. Actions remain available under their usual rules. Hand off requested work with the original words. For information, answer from evidence and say what is missing."


STEPS_DONE = "last step of this answer: no more calls — reply now: say what you did and what is still to do"


def _real(steps: list) -> int:
    """The run's REAL steps — the reads and acts it made — never its own repair steps (`PSEUDO`): what a close counts."""
    return sum(1 for call, _res in steps if getattr(call, "call_id", "") not in PSEUDO)


def _is_read(conv: "Conversation", call: ToolCall) -> bool:
    """A call the budget of reads counts: anything but a known act (an unknown name is refused either way)."""
    spec = conv.gw.specs().get(call.name)
    return spec is None or spec.effect_class is EffectClass.READ


def _reads(steps: list, conv: "Conversation") -> list[str]:
    return [c.name for c, res in steps if c.call_id not in PSEUDO and res.status != "refused" and _is_read(conv, c)]


def _read_budget(conv: "Conversation", r: "Running", steps: list) -> bool:
    """True once the run has read `max_reads` times or for `read_wall_ms` in all: from then on every read it asks for
    is refused, with the reason to answer now (the catalog itself is never cut, I7). Counted once, by which budget
    ran out (`reads_capped`, `read_time_capped`)."""
    if r.read_capped:
        return True
    n, spent = len(_reads(steps, conv)), r.stages.get("tools_ms", 0)
    if n >= conv.cfg.max_reads or spent >= conv.cfg.read_wall_ms:
        r.read_capped = "reads_capped" if n >= conv.cfg.max_reads else "read_time_capped"
        _emit(conv, "command", r, command=r.read_capped, reads=n, tools_ms=spent)
    return bool(r.read_capped)


def _said_something(r: "Running") -> bool:
    """His batch holds words of his (an entry, not a noise): what was read, was read for him."""
    return any(str(getattr(e.body, "text", "") or "").strip() for e in r.ctx.batch.values() if e.is_user)
