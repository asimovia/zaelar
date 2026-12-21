"""His words before any model (plan F2 §3): something of his that is OPEN takes them by the host's doors (`Route`); the
line the door answers is said and the run ends with that door as its origin. Then its first stage that can act,
FlashBrain.Shortcut: his whole utterance, when it is verbatim a declared act the host may run now, is that act's
`ToolCall`, run through the SAME gateway and doors as a model's (`act._tool`); not `ok`, the model answers as if it
had not been tried. Split out of `run.py`, which calls it first thing in a run."""
from __future__ import annotations

import asyncio
from contextvars import ContextVar
from dataclasses import replace
from typing import TYPE_CHECKING, NamedTuple

from conversation import guard
from conversation.composer.blocks import alerted
from conversation.gateway.authority import floor
from conversation.gateway.outbox import ASKED_WHICH
from conversation.inbox.mailbox import Batch
from conversation.ports import Command, ToolCall
from conversation.types import EffectClass

#: how long the rest of a stream is read after a door's line, to name what it skipped: past it, «unknown»
DRAIN_S = 1.5

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation, Running


# Per-run observation follows the manager into the stream and tool workers. It is never part of a gateway key.
observation = ContextVar("observation", default=None)
receipts = ContextVar("receipts", default=None)


class Answer(NamedTuple):
    ask_id: str
    gen: str
    words: str
    reading: str
    judge: str


# An assessment is consumed by one invocation. Tool arguments and replay never supply it.
answer = ContextVar("answer", default=None)


async def assess(call_id, cut):
    state = observation.get()
    candidate = state.get("assessments", {}).pop(call_id, None)
    if not candidate or cut or not state.get("iv") or not state.get("origin"):
        return None
    aid, gen, reading, judge = candidate
    verdict = (await judge)[0] if reading in ("yes", "changes") and judge else "n/a"
    return Answer(aid, gen, state["words"], reading, verdict)


def review(conv, r, event):
    """Only the current stream can assess its input. A read carries no verdict. Strip the protocol field
    before dispatch: it neither belongs to the tool nor changes the idempotency key. A refusal sticks."""
    if isinstance(event, ToolCall):
        spec = conv.gw.specs().get(event.name)
        if not spec or spec.effect_class is not EffectClass.WRITE:
            return event
    reply = isinstance(event, Command) and event.name in ("reply", "no_reply")
    complete = event.args.get("complete" if reply else "input_complete")
    words = floor(r.ctx) or []
    r.cut |= not words or (alerted(words[-1]) and complete is not True)
    ids = frozenset(e.refs.intervention_id for e in words if alerted(e) and complete is True and not r.cut)
    r.ctx = replace(r.ctx, reviewed=ids)
    return event if reply else replace(event, args={k: v for k, v in event.args.items() if k != "input_complete"})


async def taken(conv: "Conversation", r: "Running", batch: Batch, content: list) -> bool:
    """Before any model, his words go to something of his that is OPEN by the host's doors (plan F2 §3): the line that
    door answers is said, and the run ends with that door as its origin. No hit, nobody took them, or the doors failed or were late: the model
    answers, as always."""
    text = " ".join(str(getattr(e.body, "text", "") or "").strip() for e in content).strip()
    if any(map(alerted, content)):             # neither a literal answer nor a shortcut may act before the model
        if remember := getattr(conv.route, "remember", None):
            remember(conv.account, text)
        return False
    if not text:
        return False
    for origin, door in (("routed", conv.route),):
        if door is None:
            continue
        r.effect_open = True                    # his words at a door: it may act on them — never cut meanwhile
        try:
            line = await guard.call(conv.em, conv.cfg, "tools", door.take(conv.account, text), conv.cfg.tool_ms,
                                    {"run": r.run_id})
        except Exception as e:  # noqa: BLE001 — a door that fails never silences him: the next one, or the model
            r.said.append((origin, f"{type(e).__name__}"))
            r.effect_open = False
            continue
        if line is None:
            r.effect_open = False               # nobody took them: nothing was done
            from conversation.manager import hold
            if not hold.answered_by_model(conv) and await _shortcut(conv, r, batch, door, text):
                return True
            continue
        from conversation.manager import ending, say
        ending._emit(conv, "command", r, command=origin, said=bool(line))
        if line:
            await say._publish(conv, r, batch, str(line), 0)
        else:
            say._silent(conv, r, origin, conv.clock.now_ms())
        return True
    return False


SHORTCUT = "shortcut"


async def _shortcut(conv: "Conversation", r: "Running", batch: Batch, door, text: str) -> bool:
    """His words as the declared act they are verbatim (`Route.shortcut`), run as a model's call would be: reserved
    on his entries, at its door. `ok` with its effect met (`act.met`): the act's own line (`say`) or nothing, and the run
    ends with origin `shortcut`. `ok` with its effect not read back: the model answers with the act and its receipt as
    a step already taken. Anything else: the model — a gateway row left `unknown` is the same operation, so a model's
    repeat is that row."""
    find = getattr(door, "shortcut", None)
    if find is None:
        return False
    from conversation.manager import act, ending, say
    try:
        call = await guard.call(conv.em, conv.cfg, "tools", find(conv.account, text), conv.cfg.tool_ms,
                                {"run": r.run_id})
    except Exception as e:  # noqa: BLE001 — a lookup that fails never silences him: the model
        r.said.append((SHORTCUT, f"{type(e).__name__}"))
        return False
    if call is None:
        return False
    t0 = conv.clock.mono_ms()
    result = await act._tool(conv, r, call)
    ms = conv.clock.mono_ms() - t0
    if result.status != "ok":
        r.door_line = ""
        if r.acts_refused and r.acts_refused[-1] == call.name:
            r.acts_refused.pop()                # tried before the model: the model's run starts clean
        if r.actions_held == ASKED_WHICH:
            r.actions_held = None               # …and its question with it: the model never read it, so it holds nothing
        ending._emit(conv, "command", r, command="shortcut_missed", tool=call.name, status=result.status, act_ms=ms)
        return False
    data = result.data if isinstance(result.data, dict) else {}
    if not act.met(data):                       # its effect not read back: the model reads the receipt and says it
        r.door_line = ""
        r.inherited.append((call, result))      # …as a step it already took: the act is not asked for again
        ending._emit(conv, "command", r, command="shortcut_unmet", tool=call.name, done=data.get("done"), act_ms=ms)
        return False
    line = r.door_line or str(data.get("say") or "").strip()
    r.origin = SHORTCUT
    ending._emit(conv, "command", r, command=SHORTCUT, tool=call.name, said=bool(line), act_ms=ms)
    if line:
        await say._publish(conv, r, batch, line, 0)
    else:
        say._silent(conv, r, SHORTCUT, conv.clock.now_ms())
    return True


class Rest:
    """A model's answer as the run reads it, with a look ahead: after an act whose door only REPORTED what it did (no
    question waits on him), is there another call in this same answer? Then his sentence held more than that act and
    the run goes on. The look is short (`DRAIN_S`); what it read is handed on in order, nothing is lost."""

    def __init__(self, stream) -> None:
        self._it, self._buf, self.late = stream, [], False

    def __aiter__(self):
        return self

    async def __anext__(self):
        return self._buf.pop(0) if self._buf else await self._it.__anext__()

    async def aclose(self) -> None:
        await self._it.aclose()

    async def more(self) -> bool:
        from conversation.ports import Command, Failed, ToolCall

        async def look() -> bool:
            while True:
                ev = await anext(self._it, None)
                if ev is None:                           # the answer ended there
                    return False
                self._buf.append(ev)
                if isinstance(ev, (ToolCall, Command, Failed)):
                    return isinstance(ev, ToolCall)
        try:
            return await asyncio.wait_for(look(), DRAIN_S)
        except Exception:  # noqa: BLE001 — the provider is late or failed after its act: what it would ask is unknown
            self.late = True
            return False


async def door(conv: "Conversation", r: "Running", batch: Batch, steps: int, stream) -> None:
    """An act's door answered him in its own words (its result `says: door`): that line, as is, ends the run —
    the model is asked nothing more, and the calls of the same answer it therefore never ran are named."""
    from conversation.manager import ending, say
    from conversation.ports import ToolCall
    ending._emit(conv, "command", r, command=ending.DOOR)
    r.origin = ending.DOOR
    await say._publish(conv, r, batch, r.door_line, steps)
    skipped, unread = [], bool(getattr(stream, "late", False))

    async def drain() -> None:
        async for e in stream:
            if isinstance(e, ToolCall):
                skipped.append(e.name)
    try:                                       # the run is answered: what the stream does now cannot touch it, nor hold
        await asyncio.wait_for(drain(), DRAIN_S)   # his next sentence past a short look
    except Exception:  # noqa: BLE001 — a provider late or failing after its act: what it would have asked is unknown
        unread = True
    if skipped or unread:
        ending._emit(conv, "command", r, command="door_skipped", tools=skipped + (["unknown"] if unread else []))
