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
from conversation.manager.failed import fail as _fail, let_go as _let_go, lost as _lost, say_lost as _say_lost
from conversation.manager.ending import REQUEST_KINDS, _Stalled, _Stop, _emit, _grace, _open, _requests, _zone, close
from conversation.manager.act import READS_DONE, STEPS_DONE, STEPS_ID, _is_read, _read_budget, _real, _tool
from conversation.manager.say import _hold
from conversation.manager.order import NO_ORDER, UNREAD, _command
ID_PREFIXES = {"run_": "legacy: a run (a counter)"}  # its ids' kinds (runtime_ids)


class _Relay(Exception):
    """The titular erred before the step did anything: the same step goes to the stand-in (`ports.RELAY`)."""

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation, Running


#: the mark a request row carries while its turn is stopped, legible by the pulse: `data[STALL] = {why, since, tries,
#: next}` — why it stands (`model`: waiting on the model; `silent`: revived after the model went silent; a failure's
#: reason: its turn pending), since when, how many tries ended without an answer, and who answers the next try
STALL = "stall"


def revive_after(conv: "Conversation", tries: int) -> int:
    """The silence the pulse waits before reviving a turn: `liveness_ms`, doubled with each try past the first."""
    return conv.cfg.liveness_ms * 2 ** min(max(0, tries - 1), 6)


def stall(conv: "Conversation", reqs, why: str, *, tried: bool = False, nxt: str = "") -> int:
    """Write on each request row why its turn stands and since when (`STALL`); `tried`: one more try ended without an
    answer. Returns the tries the rows now hold."""
    now, tries = conv.clock.now_ms(), 0
    with conv.book.tx() as b:
        for req in reqs:
            row = b.get(req)
            if row is None:
                continue
            was = row["data"].get(STALL) or {}
            tries = max(tries, int(was.get("tries") or 0) + (1 if tried else 0))
            row["data"][STALL] = {"why": why, "since": now, "tries": int(was.get("tries") or 0) + (1 if tried else 0),
                                  "next": nxt}
            row["updated_ms"] = now
            b.tx.put("items", req, row)
    return tries


def stalled(conv: "Conversation", reqs) -> dict:
    """The stop mark of a batch's requests as their rows hold it: the most tried one."""
    view = conv.store.view(conv.account)
    marks = [((view.get("items", q) or {}).get("data") or {}).get(STALL) or {} for q in reqs]
    return max(marks, key=lambda m: int(m.get("tries") or 0), default={})


def give_back(conv: "Conversation", why: str, keys=None) -> None:
    """Pending turns go back to the queue — his next entry, or the pulse once their silence is over — and run again."""
    for key in list(conv.pending if keys is None else keys):
        got = conv.pending.pop(key, None)
        if got is None:
            continue
        conv.inbox.requeue(list(got["envs"]))
        conv.em.emit("conv_run", "revived", owner="manager", cause={"kind": "pulse", "ref": why},
                     refs={"req": key}, trace=key, why=why, requests=list(got["reqs"]))
        conv.dirty = True


def revive(conv: "Conversation", now: int) -> None:
    """The pulse's revival (INI-103-T2), never a close. A run whose model gave no event for `revive_after` (silence,
    never age) is abandoned where it waits: its batch goes back to the queue and the next try goes to the other model;
    its mark (`interrupt='revive'`) makes any late event of the abandoned call stop at the checkpoint, unread. A turn
    left pending (`failed.pend`) goes back once its own silence is over. What waits for him — a reply held for his
    voice, a question of a task — is never touched; a run that already acted is left to its own end."""
    r = conv.current
    if r is not None and r.parked is None and r.interrupt is None and not r.claimed and not r.effect_open:
        mark = stalled(conv, r.requests)
        if now - r.heard_ms >= revive_after(conv, int(mark.get("tries") or 0)):
            stall(conv, r.requests, "silent", tried=True,
                  nxt="titular" if r.model_id == RELAY else "relay")
            r.interrupt = "revive"
            _emit(conv, "command", r, command="revive", silent_ms=now - r.heard_ms)
            conv._cut_wait()
    elif r is not None and r.parked is None and r.interrupt is None and r.claimed and not r.effect_open \
            and now - r.heard_ms >= revive_after(conv, int(stalled(conv, r.requests).get("tries") or 0)):
        from conversation.manager.failed import in_book
        if in_book(conv, r.ctx):                    # it acted and its model went silent: what went out is its answer,
            for req in r.requests:                  # read from the book and said by its receipts — never redone
                close(conv, req, "failed", "stalled", r, reason="stalled")
            r.interrupt = "stalled"
            _emit(conv, "command", r, command="revive", silent_ms=now - r.heard_ms, acted=True)
            t = conv._run_task
            if t is not None and not t.done() and t is not asyncio.current_task():
                t.cancel()
    held = {e for x in (conv.current, conv.waiting) if x is not None for e in x.batch_ids}
    held |= {e for p in conv.pending.values() for e in p["envs"]}
    from conversation.types import EnvelopeKind
    lost = [k for k, row in conv.store.view(conv.account).scan("inbox", ("dequeued",))      # a run of a process
            if k not in held and row["kind"] != str(EnvelopeKind.USER_CONTROL)]            # that is gone: its batch
    if lost:                                                                                 # runs again
        conv.inbox.requeue(lost)
        conv.em.emit("conv_run", "revived", owner="manager", cause={"kind": "pulse", "ref": "orphan"},
                     trace=f"revive:{lost[0]}", why="orphan", envs=lost)
        conv.dirty = True
    due = [k for k, p in conv.pending.items()
           if now - int(stalled(conv, p["reqs"]).get("since") or 0)
           >= revive_after(conv, int(stalled(conv, p["reqs"]).get("tries") or 0))]
    if due:
        give_back(conv, "pulse", due)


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
                                          "iv": iv, "words": words, "run": run_id, "calls": {}})
    try:
        order = hold.order_of(conv, r)          # an order that went back runs again: its row starts, and what it did
        if order:                               # is read from the book — and its words are the model's, never a door's
            r.ctx = dataclasses.replace(r.ctx, replay_trigger=order)
            hold.resume(conv, r, order)
        if content and not order and await before_model.taken(conv, r, batch, content):
            return                              # his words went to what is open: its door answered, no model
        if not content or any(alerted(e) or str(getattr(e.body, "text", "") or "").strip() for e in content):
            await _steps(conv, r, batch)
            if r.parked is None and not r.requeued and not r.pended and _open(conv, r):
                _emit(conv, "command", r, command="unended")    # a run never ends with his request open
                await _fail(conv, r, "unended")
        else:                                   # nothing he said reached us whole: no model, never an empty INPUT
            await _fail(conv, r, "no_words")
    except _Stalled:
        await _lost(conv, r, "stalled")         # an act it ran, said by its receipts
    except _Stop as why:
        r.said.append(("stopped", str(why)))   # the checkpoint already accounted the batch and said why
    except StaleEpoch:
        raise                                   # another process owns the account; its recovery takes the batch
    except asyncio.CancelledError:
        if r.interrupt == "stalled" and asyncio.current_task().uncancel() == 0:
            await _lost(conv, r, "stalled")     # the pulse cut it where its model hung, after it acted
            return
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
    if r.interrupt == "revive":                    # the pulse gave its batch back: a late event of it is never read
        conv.inbox.requeue(list(r.batch_ids))
        _emit(conv, "superseded", r, reason="revive")
        raise _Stop()
    if r.interrupt == "stalled":
        raise _Stalled()                           # its requests are closed already; what he is owed is said after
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
    model_id = r.model_id = RELAY if stalled(conv, r.requests).get("next") == "relay" else conv.cfg.model_id
    stall(conv, r.requests, "model")                # waiting on the model since now: what the pulse reads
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
        t_step, r.heard_ms = conv.clock.mono_ms(), conv.clock.now_ms()     # its silence counts from each call
        events = conv.model.stream(dataclasses.replace(prompt, steps=tuple(steps), channel=channel), tools, run_id=r.run_id,
                                   model_id=model_id)      # the whole catalog always (I7): past the budget, refused
        stream = before_model.Rest(guard.stream(conv.em, conv.cfg, events, refs))
        try:
            async for ev in stream:
                r.heard_ms = conv.clock.now_ms()         # a sign of life: the pulse measures silence from here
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
        except _Relay as why:
            model_id = r.model_id = RELAY           # nothing said, nothing fired: the stand-in takes the same step
            _emit(conv, "command", r, command="relay", reason=str(why))
            continue
        finally:                                    # a stop, a revival, a command: the provider's stream is closed now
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
