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
from conversation.types import EnvelopeKind, ItemKind, MgrState
from conversation.manager.failed import fail as _fail, let_go as _let_go, lost as _lost, say_lost as _say_lost
from conversation.manager.ending import REQUEST_KINDS, _Stalled, _Stop, _emit, _grace, _open, _requests, _zone, close
from conversation.manager.act import READS_DONE, STEPS_DONE, STEPS_ID, _is_read, _read_budget, _real, _tool
from conversation.manager.say import _hold
from conversation.manager.order import NO_ORDER, UNREAD, _command
ID_PREFIXES = {"run_": "legacy: a run (a counter)"}  # its ids' kinds (runtime_ids)

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation, Running


def sweep_liveness(conv: "Conversation", now: int) -> None:
    """I9: a request still open past the budget is closed `stalled`, the run in course too: its run is stopped at the
    next checkpoint. The budget counts from when its batch is eligible (v3.1 §1.6): from the close of the LAST entry
    of his still in course with it — waiting for him to finish a thought said in pieces is not stalling, and each piece
    starts the budget of the batch again. A batch held for a resumed voice waits at most `resume_hold_max_ms`, well
    inside the budget, so no hold has to suspend it. A run whose life runs out before ANY act (nothing claimed, nothing
    reserved) is not closed the first time: its requests are marked (`RETRY`, their budget starts again) and its batch
    goes back to the queue to run once more (`retry`); a second time, it closes `stalled` as any other."""
    running = set(conv.current.requests) if conv.current else set()
    w = conv.waiting                            # a reply waiting while his voice is open is no stall (R3)
    waiting = set(w.requests) if w is not None and hold.open_on(conv, *hold.devices_of(w)) is not None else set()
    rows = [r for _k, r in conv.store.view(conv.account).scan("items", ("open",))      # a read, outside any transaction
            if r["kind"] == str(ItemKind.REQUEST)]
    told: set = set()                           # an order (or a waiting reply) owes ONE line, however many requests
    if not rows:
        return
    carried, last = conv.inbox.in_course()
    chains = conv.current is None and conv.inbox.chains()      # his batch waits for the piece he is still saying
    for row in rows:
        if row["id"] in waiting or row["data"].get("event"):    # an event closes with its own run, owing him nothing
            continue
        if chains and row["data"].get("iv") in carried:         # …and that is no stall: its ceiling is the monologue's
            continue
        if now - _start(row, carried, last) >= conv.cfg.liveness_ms:
            mine = conv.current if row["id"] in running else None
            if mine is not None and (mine.interrupt == "retry" or _retry(conv, mine, row, now)):
                continue                                   # its batch runs once more, with a budget of its own
            if close(conv, row["id"], "failed", "stalled", mine, reason="stalled"):
                if mine is not None:
                    conv.current.interrupt = "stalled"     # its run says the line, or owes it, when it stops
                elif conv.owed is not None:                # no run in course: he is owed the line — what landed and
                    _owe_stalled(conv, row, told)          # what did not, when an act of it went out


#: the mark a request carries once its run ran out of life before any act and its batch went back to run once more:
#: the time of that retry after it — its budget counts from there, and a second run out of life closes it
RETRY = "retry:"


def _start(row: dict, carried, last) -> int:
    """Where a request's budget starts: its close, the close of his last piece still in course with it, or its retry."""
    start = row["data"].get("sealed_ms", row["created_ms"])
    if row["data"].get("iv") in carried and last is not None:
        start = max(start, last)
    return max([start] + [int(str(a)[len(RETRY):]) for a in row.get("attached") or () if str(a).startswith(RETRY)])


def _retry(conv: "Conversation", r: "Running", row: dict, now: int) -> bool:
    """A run out of life with no act — nothing claimed, reserved or in flight — and no answer in hand (no reply ordered,
    none waiting for its grace), never retried: its requests are marked, it stops at its next checkpoint or where it
    waits, and its batch goes back to the queue (`_checkpoint`)."""
    if r.claimed or r.effect_open or r.effects or r.ordered or r.parked is not None or r.interrupt is not None \
            or any(str(a).startswith(RETRY) for a in row.get("attached") or ()):
        return False
    with conv.book.tx() as b:
        for req in r.requests:
            if b.get(req) is not None:
                b.attach(req, f"{RETRY}{now}", decided_by="id")
    r.interrupt = "retry"
    conv._cut_wait()
    return True


def _life_left(conv: "Conversation", r: "Running") -> int | None:
    """What is left of the run's life: the budget of its first request to run out (`sweep_liveness`), or None."""
    mine = set(r.requests)
    carried, last = conv.inbox.in_course()
    starts = [_start(row, carried, last) for _k, row in conv.store.view(conv.account).scan("items", ("open",))
              if row["id"] in mine]
    return min(starts) + conv.cfg.liveness_ms - conv.clock.now_ms() if starts else None


def _first_ms(conv: "Conversation", r: "Running", relayed: bool) -> int | None:
    """The deadline of a step's first event, derived from the run's life: the titular is given at most half of what is
    left, so the stand-in (`RELAY`) still has the other half; the stand-in, at most what is left. Never past
    `model_first_ms`."""
    left = _life_left(conv, r)
    if left is None:
        return None
    return max(1, min(conv.cfg.model_first_ms, left if relayed else left // 2))


def _owe_stalled(conv: "Conversation", row: dict, told: set | None = None) -> None:
    """The line a request the liveness closed with no run in course owes: what of it landed — the order it belongs to
    (its mark), or the reply that waited for his voice — and what did not; with nothing landed, «I lost that»."""
    from conversation.manager.failed import by_key, in_book
    key = next((str(a)[len(hold.ORDER):] for a in row.get("attached") or () if str(a).startswith(hold.ORDER)), "")
    w = conv.waiting if conv.waiting is not None and row["id"] in conv.waiting.requests else None
    acts = by_key(conv, key) if key else in_book(conv, w.ctx) if w is not None else []
    whose = key or (w.run_id if w is not None else "")
    if acts and told is not None:
        if whose in told:
            return                                 # its line is owed already, under its first request's key
        told.add(whose)
    more = {"acts": tuple(acts), "what": " ".join(hold._his(w)) if w is not None else ""} if acts else {}
    if acts and w and w.promise_pending:
        more["rest"] = "partial"
    conv.owed.owe(conv.account, f"conv:failed:{row['id']}", "failed:stalled", **more)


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
            if r.parked is None and not r.requeued and _open(conv, r):
                _emit(conv, "command", r, command="unended")    # a run never ends with his request open
                await _fail(conv, r, "unended")
        else:                                   # nothing he said reached us whole: no model, never an empty INPUT
            await _fail(conv, r, "no_words")
    except _Stalled:
        await _lost(conv, r, "stalled")         # closed by the liveness: the line is said in place, or owed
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
    if r.interrupt == "retry":                     # its life ran out before any act: its batch runs once more —
        if r.claimed:                              # …unless an act went out meanwhile: it goes on, with a new budget
            r.interrupt = None
            return
        conv.inbox.requeue(list(r.batch_ids))
        _emit(conv, "command", r, command="retry", reason="stalled")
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
    model_id = conv.cfg.model_id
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
        t_step = conv.clock.mono_ms()
        events = conv.model.stream(dataclasses.replace(prompt, steps=tuple(steps), channel=channel), tools, run_id=r.run_id,
                                   model_id=model_id)      # the whole catalog always (I7): past the budget, refused
        stream = before_model.Rest(guard.stream(conv.em, conv.cfg, events, refs,
                                                first_ms=_first_ms(conv, r, relayed=model_id == RELAY)))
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
        except guard.PortTimeout:
            if first and model_id != RELAY:        # the deadline passed with nothing from the model: the same step
                model_id = RELAY                    # goes once to the stand-in — nothing said, nothing fired
                _emit(conv, "command", r, command="relay", reason="provider:timeout")
                continue
            await _fail(conv, r, "provider:timeout")
            return
        finally:                                    # a stop, a deadline, a command: the provider's stream is closed now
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
