"""One run: compose → model → tools through the gateway → say → close (§6.3, I9).

Superseded interventions re-enter the queue. Interrupts apply at checkpoints between events and tools.
Calls use the gateway and guard deadlines. The first publication seals the batch.

EVERY exit of a run accounts for its batch with what happened: answered → `told`; a deliberate silence →
`silent`; superseded → back to the queue; anything else — the provider failed or timed out, a tool raised, the
steps ran out — → `failed`, its requests closed `recovered`, and the person owed a line that says so (`Owed.owe`:
the host words it in the person's language; the model that failed never does). A numeric claim that does not match its evidence
gets ONE repair round with the reason; then the run stays silent. The first publication seals the batch's
interventions; one that cannot seal fences the run.
"""
from __future__ import annotations

import asyncio
import dataclasses
import hashlib
from typing import TYPE_CHECKING

from conversation import guard
from conversation.composer import compose, snapshot, timeline, view_from
from conversation.composer.blocks import alerted, entry_facts
from conversation.composer.compose import ended as composer_ended
from conversation.gateway.authority import RunCtx
from conversation.gateway.outbox import PERSON_SPEAKING
from conversation.inbox.mailbox import Batch
from conversation.manager import before_model, commands, events, hold
from conversation.manager import cover, focus, stop
from conversation.telemetry import root
from conversation.ports import ARRIVED, RELAY, UNCLAIMED, Command, Done, Failed, StaleEpoch, TextDelta, ToolCall, ToolResult
from conversation.types import EnvelopeKind, MgrState
from conversation.manager.failed import fail as _fail, let_go as _let_go, say_lost as _say_lost
from conversation.manager.ending import REQUEST_KINDS, _Stop, _emit, _grace, _open, _requests, _zone, close
from conversation.manager.act import READS_DONE, STEPS_DONE, STEPS_ID, _is_read, _read_budget, _real, _tool
from conversation.manager.say import _hold
from conversation.manager.order import NO_ORDER, UNREAD, _command
ID_PREFIXES = {"run_": "legacy: a run (a counter)"}  # its ids' kinds (runtime_ids)


class _Relay(Exception):
    """The titular erred before the step did anything: the same step goes to the stand-in (`ports.RELAY`)."""

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation, Running


#: the interrupt of a run whose model request is technically hung: past its transport timeout and `liveness_ms` more,
#: it returned neither data nor an error (`cut_hung`). Its run takes it as that request's error, as any other.
HUNG = "hung"


def cut_hung(conv: "Conversation") -> None:
    """The pulse's turn (INI-103-T2): a model request still in flight past its own transport timeout and
    `liveness_ms` more is technically hung — its run is cut there and takes it as that request's ERROR (`HUNG`): the
    stand-in takes the step once, or he is told once it could not be done. Nothing else is touched or tried again."""
    r, t = conv.current, conv._run_task
    if r is None or not r.model_until or conv.clock.mono_ms() < r.model_until + conv.cfg.liveness_ms:
        return
    if t is not None and not t.done() and r.interrupt is None:
        r.interrupt = HUNG
        t.cancel()


async def _armed(conv: "Conversation", r: "Running", events, budget_ms: int):
    """The pulse's mark (`Running.model_until`), armed ONLY while the run waits on the provider and cleared as each
    event arrives: a tool the model already asked for runs with nothing to cut (INI-103-T2)."""
    clock, end = conv.clock, object()
    try:
        while True:
            t0 = clock.mono_ms()
            r.model_until = t0 + budget_ms
            try:
                ev = await anext(events, end)
            finally:
                r.model_until = 0
            if ev is end:
                return
            budget_ms -= clock.mono_ms() - t0
            yield ev
    finally:
        await events.aclose()


def _hung(r: "Running", e: BaseException) -> bool:
    """A cancel the pulse made of a hung request (`cut_hung`) is that request's ERROR, taken back here; any other
    cancel goes on up as it came."""
    if not isinstance(e, asyncio.CancelledError):
        return False
    if r.interrupt != HUNG:
        raise e
    asyncio.current_task().uncancel()
    r.interrupt = None
    return True


async def run_batch(conv: "Conversation", batch: Batch) -> str | None:
    from conversation.manager.loop import Running
    if events.is_event_batch(batch):            # an event of the world: its route, by the host's door, never the model
        return await events.run_event_batch(conv, batch)
    users = [e for e in batch.envelopes if e.is_user]
    endpoint = next((e.endpoint for e in users if e.endpoint), None)
    reqs = _requests(batch)
    run_id = conv.ids.new("run")
    content = [e for e in users if e.kind in REQUEST_KINDS]
    r = Running(run_id, tuple(e.id for e in batch.envelopes), reqs,
                RunCtx(run_id, reqs[0] if reqs else run_id, {e.id: e for e in batch.envelopes}, endpoint),
                batch_seq=batch.run_seq, entries=tuple((e.sealed_ms, e.endpoint) for e in content),
                publish_at=_grace(conv, batch))
    r.trace = root({"req": reqs[0]} if reqs else {}) or run_id
    r.stages["queue_ms"] = max(0, conv.clock.now_ms() - max((e.accepted_ms for e in batch.envelopes), default=0))
    conv.em.bind(run_id, r.trace)
    conv.current, conv.state = r, MgrState.RUNNING
    if hold.speaking(conv, *hold.devices_of(r)):
        r.actions_held = PERSON_SPEAKING        # his voice was already up, with words, when it started: no act over it
    _emit(conv, "started", r, batch_envs=list(r.batch_ids), reason=batch.reason)
    _emit(conv, "input", r, text=[getattr(e.body, "text", None) for e in batch.envelopes],
          entries=[{k: v for k, v in f.items() if k != "text"}
                   for f in entry_facts(batch.envelopes, _zone(conv, conv.clock.now_ms())[0])])
    iv = content[0].refs.intervention_id if len(content) == 1 else None
    words = " ".join(str(getattr(e.body, "text", "") or "").strip() for e in content).strip()
    origin = (content[0].onset_ms, content[0].endpoint) if len(content) == 1 else None
    first_ms = min((e.onset_ms or 0 for e in content), default=None)
    token = before_model.observation.set({"first_ms": first_ms, "origin": origin, "typed": any(e.kind is EnvelopeKind.USER_TEXT for e in content),
                                          "iv": iv, "words": words, "run": run_id, "calls": {},
                                          "entered": {"ms": max((e.sealed_ms for e in content), default=0), "account": conv.inbox.acct,
                                                      "ivs": [e.refs.intervention_id for e in content]}})
    try:
        order = hold.order_of(conv, r)          # an order that went back runs again: its row starts, and what it did
        if order:                               # is read from the book — and its words are the model's, never a door's
            r.ctx = dataclasses.replace(r.ctx, replay_trigger=order)
            hold.resume(conv, r, order)
        if content and not order and await before_model.taken(conv, r, batch, content):
            return                              # his words went to what is open: its door answered, no model
        if not content or any(alerted(e) or str(getattr(e.body, "text", "") or "").strip() for e in content):
            await _steps(conv, r, batch)
            if r.parked is None and not r.requeued and _open(conv, r):
                _emit(conv, "command", r, command="unended")    # a run never ends with his request open
                await _fail(conv, r, "unended")
        else:                                   # nothing he said reached us whole: no model, never an empty INPUT
            await _fail(conv, r, "no_words")
    except _Stop as why:
        r.said.append(("stopped", str(why)))   # the checkpoint already accounted the batch and said why
    except StaleEpoch:
        raise                                   # another process owns the account; its recovery takes the batch
    except asyncio.CancelledError:
        if not stop.cut(conv, r):
            conv.inbox.requeue(list(r.batch_ids))  # the process is stopping: the batch waits for the next one
            raise
    except Exception as e:  # noqa: BLE001 — every failure of a run ends visibly; the class is recorded by name
        await _fail(conv, r, f"{type(e).__name__}")
    finally:
        before_model.observation.reset(token)
        if r.composed:                          # one per run: what the prompt held, by layer, and what was cached
            _emit(conv, "composed", r, **r.composed)
        if r.parked is None:                    # a reply waiting for its grace keeps the run as the one in course
            conv.current = None
            if conv.state is MgrState.RUNNING:
                conv.state = MgrState.IDLE


def _checkpoint(conv: "Conversation", r: "Running") -> None:
    if r.interrupt is None:
        return
    if r.interrupt == "held":                      # his voice held an act: the order goes back, with its row (Q2)
        hold.give_back(conv, r)
        raise _Stop()
    if r.interrupt in ("resumed", "superseded") and r.claimed:
        r.interrupt = None                         # asked to stop before its act landed: it landed — the run goes on
        return                                     # to its answer, and what he said meanwhile is the next batch
    if r.interrupt == "resumed" and not r.claimed:
        _hold(conv, r, r.resumed_iv)               # the run stops; its batch waits for that voice
        raise _Stop()
    if r.interrupt == "superseded" and not r.claimed:
        conv.inbox.requeue(list(r.batch_ids))
        _emit(conv, "superseded", r, reason=r.interrupt)
        raise _Stop()
    now = conv.clock.now_ms()
    conv.inbox.account(list(r.batch_ids), "silent", now)
    _let_go(conv, r)                               # what of it landed, or the order it was, named on the screen
    for req in r.requests:
        close(conv, req, "silent", "silent", r, reason="stopped")
    _emit(conv, "cancelled", r, reason=r.interrupt)
    raise _Stop()


async def _prompt(conv: "Conversation", r: "Running", batch: Batch) -> tuple:
    """The run's prompt and the catalogue it goes with: memory read, the stable layers kept or rewritten (HIM,
    TIMELINE's fold), the layers composed, what the engine put there kept as evidence, and the `prompt` event —
    what the model saw, by its layers, but for the prefix it shares with every run."""
    now = conv.clock.now_ms()
    offset, zone = _zone(conv, now)                 # his local time, never the host's UTC
    since = now - conv.cfg.timeline_hours * 3_600_000
    asked = focus.ask(conv, batch.envelopes, focus.exchange(conv, now))   # FOCUS reads beside the other reads
    memory, him_read, ended = await _memory(conv, r, since)
    r.arrived = tuple(k for b in memory if b.title == ARRIVED for k in str(b.ref or "").split("\n") if k)
    him, rebuilt = snapshot.him(conv.store, conv.lease, conv.account, him_read and him_read.text, now)
    view = view_from(conv.store.view(conv.account), prefix=conv.prefix, now_ms=now, tz_offset_min=offset,
                     tz_name=zone, rows=conv.cfg.timeline_rows, since_ms=since,
                     voice_endpoint=r.ctx.endpoint, memory=tuple(memory), him=him, act_rows=conv.cfg.act_rows)
    batch_ms = min((e.sealed_ms for e in batch.envelopes), default=now)
    folded, until, folded_why = snapshot.timeline(conv.store, conv.lease, conv.account, view, ended, batch_ms, conv.cfg)
    view = dataclasses.replace(view, folded=tuple(folded), until_ms=until, ended=tuple(ended or ()))
    prompt = compose(view, batch.envelopes, conv.cfg)
    r.known = {"HIM": {"text": prompt.him, "clocks": ()},
               "TIMELINE": timeline.evidence(list(view.folded), view.until_ms, list(view.turns),
                                             composer_ended(view, conv.cfg), now, conv.cfg, offset)}
    lines, focus_meta = await focus.take(conv, asked)
    text, evidence, did = focus.block(lines, conv.cfg, set(str((him_read and him_read.ref) or "").split("\n")) - {""},
                                      r.known, since)
    if text:                                        # last in the tail: what the model reads last
        prompt = dataclasses.replace(prompt, state=f"{prompt.state}\n\n{text}")
        r.known["FOCUS"] = evidence
    if earlier := hold.earlier(conv, r):            # his words of an acted run whose reply died: read, never redone
        prompt = dataclasses.replace(prompt, input=f"{prompt.input}\n{earlier}")
    tools = conv.tools.catalog()                    # the whole catalog: ordered at most, never cut (I7)
    r.composed = {"layers_est": snapshot.measure(prompt, tools), "calls": 0, "prompt_tokens": 0,
                  "prompt_cache_hit_tokens": 0, "rebuilt": {k: v for k, v in (("HIM", rebuilt),
                                                                             ("TIMELINE", folded_why)) if v},
                  **({"focus": {**focus_meta, **did, "lines": len(did["ids"])}} if focus_meta is not None else {})}
    seen = {x.name: x.content for x in prompt.layers()}
    state = "\n\n".join(x for x in (seen.get("HIM", ""), seen.get("TAIL", "")) if x)
    _emit(conv, "prompt", r, prompt_chars=len(state) + len(seen["INPUT"]), tools=len(tools),
          prefix_hash=hashlib.sha256(prompt.prefix.encode()).hexdigest()[:12], prefix_chars=len(prompt.prefix),
          state=state, conversation=[{"role": t.role, "text": t.text} for t in seen.get("TIMELINE", ())],
          input=seen["INPUT"])
    return prompt, tools


async def _steps(conv: "Conversation", r: "Running", batch: Batch) -> None:
    prompt, tools = await _prompt(conv, r, batch)
    steps: list = list(r.inherited)                 # an act run before it (a shortcut's): its receipt, never redone
    repaired = reply_only = False
    model_id = r.model_id = conv.cfg.model_id   # every try starts on the titular: only an error relays
    channel = "voice" if any(e.kind is EnvelopeKind.USER_UTTERANCE for e in batch.envelopes) else "text"
    t0 = conv.clock.mono_ms()
    refs = {"run": r.run_id}
    if channel == "voice":
        cover.start(conv, r)                        # chosen in parallel with the model; said at a tool's seam
    for n_step in range(conv.cfg.max_steps):
        called, first, text, dropped = False, True, "", []
        if (last := n_step == conv.cfg.max_steps - 1) and steps:    # steps as reads: told, then every call refused
            steps.append((ToolCall(STEPS_ID, "steps_check", {}), ToolResult("refused", data={"reason": STEPS_DONE})))
        elif not r.read_capped and _read_budget(conv, r, steps):     # told once why it is offered no read
            steps.append((ToolCall("reads", "reads_check", {}), ToolResult("refused", data={"reason": READS_DONE})))
        t_step, sent = conv.clock.mono_ms(), dataclasses.replace(prompt, steps=tuple(steps), channel=channel)
        events = conv.model.stream(sent, tools, run_id=r.run_id,
                                   model_id=model_id)      # the whole catalog always (I7): past the budget, refused
        timeout = guard.model_timeout_ms(conv.cfg, sum(snapshot.measure(sent, tools).values()), channel)
        stream = before_model.Rest(_armed(conv, r, guard.stream(conv.em, conv.cfg, events, refs, timeout), timeout))
        try:
            async for ev in stream:
                _checkpoint(conv, r)
                if first:
                    first = False
                    _emit(conv, "model_first_token", r, ttft_ms=conv.clock.mono_ms() - t0)
                    stage = "model_first_ms" if n_step == 0 else "model_after_tool_ms"
                    r.stages[stage] = r.stages.get(stage, 0) + conv.clock.mono_ms() - t_step
                if prompt.alerted and isinstance(ev, (ToolCall, Command)):
                    ev = before_model.review(conv, r, ev)
                if reply_only and (isinstance(ev, ToolCall) or isinstance(ev, Command) and ev.name in commands.STOPS):
                    if r.facts and await _say_lost(conv, r, batch, steps, "missing_work"):
                        return
                    return await _fail(conv, r, "missing_work")
                if isinstance(ev, TextDelta):
                    text += ev.text
                elif isinstance(ev, ToolCall):
                    called = True
                    if not text:                         # work before any word of the answer: the cover, once
                        await cover.say(conv, r, ev.name, ev.args)
                    over = last or (_is_read(conv, ev) and _read_budget(conv, r, steps))   # never made past either
                    result = await _invoke(conv, r, ev, over, last, prompt.alerted)
                    steps.append((ev, result))
                    _checkpoint(conv, r)
                    if r.door_line:                      # the act's door answered him: its line, as is, ends the run —
                        asks = r.door_asks or steps[-1][1].status != "ok"    # unless it only REPORTED and this same
                        if asks or not await stream.more():                  # answer holds another call: his sentence
                            return await before_model.door(conv, r, batch, _real(steps), stream)   # asked for more,
                        r.door_line = ""                 # so the receipt is a step and the model tells the whole
                        _emit(conv, "command", r, command="door_goes_on", tool=ev.name)
                elif isinstance(ev, Command):
                    order = commands.parse(ev)
                    r.reading = getattr(order, "complete", r.reading)     # its last reading of his thought
                    _emit(conv, "command", r, command=ev.name, complete=getattr(order, "complete", None),
                          work=getattr(order, "work", None), sole=ev.args.get("sole") is True,
                          later=ev.args.get("later") if isinstance(ev.args.get("later"), bool) else None,
                          needs_input=getattr(order, "needs_input", None), offers=getattr(order, "offers", None), not_his=getattr(order, "not_his", None),
                          derived=sum(c.derived for c in getattr(order, "claims", ())),
                          unclaimed=ev.args.get(UNCLAIMED))
                    r.unclaimed = int(ev.args.get(UNCLAIMED) or 0)
                    if isinstance(order, commands.Stop):
                        called = True
                        if prompt.alerted and r.cut:
                            steps.append((ToolCall(ev.name, ev.name, {}), ToolResult("refused", data={"reason": "unsealed"})))
                        elif await stop.take(conv, r, order, steps) and order.scope in commands.ABANDONS:
                            await stop.stopped(conv, r)  # the run in course is abandoned: nothing more of it
                            return
                        continue                         # a stop of our voice or of what plays: the run may go on
                    if isinstance(order, commands.Reply):
                        r.ordered = True                 # a reply is an order: a stop after it stops nothing
                    r.judged_not_his = getattr(order, "not_his", False)
                    if r.handed and r.handed == _real(steps) and not getattr(order, "later", False):
                        return await cover.handed(conv, r, batch, steps)
                    if await _command(conv, r, batch, order, steps, last_try=repaired):
                        return
                    reply_only |= bool(steps and steps[-1][0].name == "orders_check" and steps[-1][1].data.get("reply_only"))
                    repaired, called = True, True        # one repair round, with the reason as a step
                    break
                elif isinstance(ev, Failed):
                    if not called and model_id != RELAY:     # the titular ERRED, nothing of the step done: the same
                        raise _Relay(f"{ev.whose}:{ev.reason}")    # step goes once to the stand-in
                    await _fail(conv, r, f"{ev.whose}:{ev.reason}")
                    return
                elif isinstance(ev, Done):
                    usage = ev.usage or {}
                    r.model = (str(usage.get("model") or ""), str(usage.get("provider") or "")) if usage.get(
                        "model") else r.model           # who answered: the titular, or its stand-in after a relay
                    _emit(conv, "model_done", r, usage=ev.usage, model=r.model[0], provider=r.model[1])
                    r.composed["calls"] += 1                # what the provider counted, summed over the run's calls
                    for k in ("prompt_tokens", "prompt_cache_hit_tokens"):
                        r.composed[k] += int(usage.get(k) or 0)
                    dropped = [d.get("name") for d in (ev.usage or {}).get("dropped", ()) if isinstance(d, dict)]
        except (_Relay, asyncio.CancelledError) as why:
            if _hung(r, why) and (called or model_id == RELAY):
                return await _fail(conv, r, f"provider:{HUNG}")
            model_id = r.model_id = RELAY           # nothing said, nothing fired: the stand-in takes the same step
            _emit(conv, "command", r, command="relay", reason=str(why) or f"provider:{HUNG}")
            continue
        finally:                                    # a stop, a cut, a command: the provider's stream is closed now
            r.model_until = 0
            await stream.aclose()                   # never left to the garbage collector
        _checkpoint(conv, r)
        if r.stopped and called and not r.ordered and _real(steps) <= len(r.inherited):   # a stop, and nothing more:
            # the batch closes stopped, unsaid — an act it also ran in this answer is told, by the model's next order
            await stop.stopped(conv, r)
            return
        if not called:                              # no order came: text instead, or one the client could not read
            _emit(conv, "command", r, command="text_without_order" if text else "no_order", chars=len(text),
                  dropped=dropped)
            if not r.asked_for_order:               # once per run, whatever other repair it had: the order again
                r.asked_for_order, repaired = True, True
                steps.append((ToolCall("orders", "orders_check", {}),
                              ToolResult("refused", data={"reason": UNREAD if dropped else NO_ORDER})))
                continue
            if not await _say_lost(conv, r, batch, steps, "no_order"):   # never a no_reply: he is told
                await _fail(conv, r, "no_order")
            return
    if not await _say_lost(conv, r, batch, steps, "max_steps"):   # reads to the cap: he still hears something
        await _fail(conv, r, "max_steps")


async def _memory(conv: "Conversation", r: "Running", since_ms: int) -> tuple[list, str | None, list | None]:
    """The tail's blocks, HIM and what ended today, as read now (None: not read — the snapshot is sent)."""
    if conv.memory is None:
        return [], None, None

    async def reads():                      # one read failing never takes the others, nor the run
        return await asyncio.gather(conv.memory.state_blocks(conv.account, budget_tokens=conv.cfg.state_tokens),
                                    conv.memory.him(conv.account, budget_tokens=conv.cfg.him_tokens),
                                    conv.memory.ended(conv.account, since_ms=since_ms), return_exceptions=True)
    try:
        got = await guard.call(conv.em, conv.cfg, "memory", reads(), conv.cfg.memory_ms, {"run": r.run_id})
        r.said += [("memory", repr(x)) for x in got if isinstance(x, BaseException)]
        blocks, him, ended = (None if isinstance(x, BaseException) else x for x in got)
        return list(blocks or ()), him, ended
    except guard.PortTimeout as late:
        r.said.append(("memory", str(late)))  # the state goes without memory this time; port_slow said why
        return [], None, None


async def _invoke(conv, r, ev, over, last, alerted):
    """One tool invocation owns its evidence until dispatch returns, even on cancellation."""
    observe = before_model.observation.get()["calls"].pop(ev.call_id, None)
    receipts = []
    proof = await before_model.assess(ev.call_id, r.cut or over or alerted)
    _checkpoint(conv, r)
    approval = before_model.answer.set(proof)
    token = before_model.receipts.set(receipts)
    try:
        result = (ToolResult("refused", data={"reason": STEPS_DONE if last else READS_DONE})
                  if over else await _tool(conv, r, ev))
    finally:
        before_model.receipts.reset(token)
        before_model.answer.reset(approval)
    if observe:
        observe(result.status, receipts, r.cut)
    return result
