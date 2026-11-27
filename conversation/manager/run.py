"""One run: compose → model → tools through the gateway → say → close (§6.3, I9).

The batch's requests were opened when their entries were accepted, keyed by the intervention, so a superseded run
leaves them OPEN and the next run receives them again. Between two model events and between two tools is a
CHECKPOINT: an interrupt set by the policy or the sweep (superseded, cancelled, stalled) takes effect there; a tool
the model asked for and that did not start is skipped. Every tool the model sees is the catalog's — ordered at most,
never cut (I7). Every port call has its deadline (`conversation.guard`).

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

from conversation.gateway import seal as SEAL
from conversation import envelopes as E
from conversation import guard
from conversation.composer import compose, snapshot, timeline, view_from
from conversation.composer.blocks import entry_facts
from conversation.gateway import dispatch
from conversation.gateway.authority import RunCtx, whole
from conversation.gateway.outbox import ASKED_WHICH, ASKS, PERSON_SPEAKING, WHY, Claimed, Read
from conversation.inbox.mailbox import MONOLOGUE, Batch
from conversation.inbox import ordering
from conversation.manager import claims as CL
from conversation.manager import before_model, commands, events, hold
from conversation.manager.failed import fail as _fail, landed as _landed, lost as _lost, owe as _owe, say_lost as _say_lost  # noqa: E402,F401
from conversation.manager import record as records
from conversation.manager import cover, focus, stop
from conversation.mouth import Device, choose
from conversation.telemetry import root
from conversation.ports import COVER as PORT_COVER
from conversation.ports import (ARRIVED, RELAY, SOUND, UNCLAIMED, Command, Done, Failed, StaleEpoch, TextDelta,
                                ToolCall, ToolResult)
from conversation.composer.compose import BARGE, CONTENT, INBOX
from conversation.types import EffectClass, EnvelopeKind, Evidence, ItemKind, MgrState

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation, Running

REQUEST_KINDS = (EnvelopeKind.USER_UTTERANCE, EnvelopeKind.USER_TEXT)


class _Stop(Exception):
    """End the run here with this outcome (raised at a checkpoint)."""


class _Stalled(_Stop):
    """The liveness closed the run's requests `stalled`: they still owe him a line (never silence)."""


def _emit(conv: "Conversation", label: str, r: "Running | None", **payload) -> None:
    refs = {"run": r.run_id, "req": r.requests[0] if r and r.requests else None,
            "endpoint": r.ctx.endpoint if r else None} if r else {}
    conv.em.emit("conv_run", label, owner="manager", cause={"kind": "batch"}, refs=refs, **payload)


def close(conv: "Conversation", req: str, to: str, label: str, run: "Running | None" = None, **metrics) -> bool:
    """Move a request to its end and say so — at most once: the move is a compare-and-set from `open`. Its
    intervention is final from then on: nothing seals it later. A request closed by a run carries that run, and its
    close joins that run's flow: every request of a batch, not only the first, is answered there."""
    with conv.book.tx() as b:
        row = b.get(req)
        if row is None or row["state"] != "open":
            return False
        b.move(req, to, reason=metrics.get("reason"), cause={"kind": "close", "ref": label})
        opened = row["data"].get("sealed_ms", row["created_ms"])
        iv = row["data"].get("iv")
        if iv:
            SEAL.finish(b.tx, iv, b.now)
    answered_by = {"model": run.model[0], "provider": run.model[1]} if run and run.model[0] else {}
    conv.em.emit("conv_close", label, owner="manager", cause={"kind": "request", "ref": req},
                 refs={"req": req, "run": run.run_id if run else None}, trace=run.trace if run else None,
                 total_ms=conv.clock.now_ms() - opened, **answered_by, **metrics)
    return True


def sweep_liveness(conv: "Conversation", now: int) -> None:
    """I9: a request still open past the budget is closed `stalled`, the run in course too: its run is stopped at the
    next checkpoint. The budget counts from when its batch is eligible (v3.1 §1.6): from the close of the LAST entry
    of his still in course with it — waiting for him to finish a thought said in pieces is not stalling, and each piece
    starts the budget of the batch again. A batch held for a resumed voice waits at most `resume_hold_max_ms`, well
    inside the budget, so no hold has to suspend it."""
    running = set(conv.current.requests) if conv.current else set()
    w = conv.waiting                            # a reply waiting while his voice is open is no stall (R3)
    waiting = set(w.requests) if w is not None and hold.open_on(conv, *hold.devices_of(w)) is not None else set()
    rows = [r for _k, r in conv.store.view(conv.account).scan("items", ("open",))      # a read, outside any transaction
            if r["kind"] == str(ItemKind.REQUEST)]
    if not rows:
        return
    carried, last = conv.inbox.in_course()
    chains = conv.current is None and conv.inbox.chains()      # his batch waits for the piece he is still saying
    for row in rows:
        if row["id"] in waiting or row["data"].get("event"):    # an event closes with its own run, owing him nothing
            continue
        if chains and row["data"].get("iv") in carried:         # …and that is no stall: its ceiling is the monologue's
            continue
        start = row["data"].get("sealed_ms", row["created_ms"])
        if row["data"].get("iv") in carried and last is not None:
            start = max(start, last)
        if now - start >= conv.cfg.liveness_ms:
            mine = conv.current if row["id"] in running else None
            if close(conv, row["id"], "failed", "stalled", mine, reason="stalled"):
                if mine is not None:
                    conv.current.interrupt = "stalled"     # its run says the line, or owes it, when it stops
                elif conv.owed is not None:                # no run in course: he is owed the line
                    conv.owed.owe(conv.account, f"conv:failed:{row['id']}", "failed:stalled")


def _grace(conv: "Conversation", batch: Batch, complete: bool | None = None) -> int | None:
    """Not before: the grace of the batch's voice entries — the model's own reading when it gave one (§1.6 quater),
    the fixed graces of the marks otherwise (§1.6 ter). A batch with no voice entry has none."""
    voice = [(e.sealed_ms, e.body.terminal) for e in batch.envelopes
             if e.is_user and e.kind is EnvelopeKind.USER_UTTERANCE]
    c = conv.cfg
    return ordering.publish_at(voice, c.terminal_grace_ms, c.nonterminal_grace_ms, complete, c.complete_grace_ms,
                               c.incomplete_grace_ms)


def _zone(conv: "Conversation", now: int) -> tuple[int, str]:
    """His local zone at `now` (the `Clock` port's optional `zone`): UTC when the clock does not say."""
    return getattr(conv.clock, "zone", lambda _t: (0, "UTC"))(now)


def _open(conv: "Conversation", r: "Running") -> list[str]:
    """The run's requests still open: none, once a run has ended — answered, silent, failed or handed back."""
    mine = set(r.requests)
    return [row["id"] for _k, row in conv.store.view(conv.account).scan("items", ("open",)) if row["id"] in mine]


def _requests(batch: Batch) -> tuple[str, ...]:
    return tuple(dict.fromkeys(f"r_{e.refs.intervention_id}" for e in batch.envelopes
                               if e.kind in REQUEST_KINDS and e.refs.intervention_id))


async def run_batch(conv: "Conversation", batch: Batch) -> None:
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
    try:
        if content and await before_model.taken(conv, r, batch, content):
            return                              # his words went to what is open: its door answered, no model
        if any(str(getattr(e.body, "text", "") or "").strip() for e in content) or not content:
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
        if r.composed:                          # one per run: what the prompt held, by layer, and what was cached
            _emit(conv, "composed", r, **r.composed)
        if r.parked is None:                    # a reply waiting for its grace keeps the run as the one in course
            conv.current = None
            if conv.state is MgrState.RUNNING:
                conv.state = MgrState.IDLE


def _line(conv: "Conversation", key: str, r: "Running") -> str:
    """The host's fixed line for `key`, in the language of what it answers (his words in the run's batch)."""
    if conv.words is None:
        return ""
    return conv.words.line(key, near=_his_text(r))


def _his_text(r: "Running") -> str:
    """His words in the run's batch, as one line."""
    return " ".join(str(getattr(e.body, "text", "") or "") for e in r.ctx.batch.values() if e.is_user).strip()


def resumed(conv: "Conversation", r: "Running", iv: str, endpoint: str | None, t_ms: int) -> bool:
    """The person speaks again on a device that contributed to the batch, within the window of its last entry there —
    or even before it closed (he went on while the provider was ending) — and the run has not published: the
    publication waits for that voice (it may be the rest of the sentence), at most `resume_hold_max_ms` from the close
    of the batch's last entry. The same predicate as the inbox's (`ordering.waits_for_voice`). «Not published» needs no
    flag: a run is held only at its checkpoints, while its reply waits for its grace, and right before it seals."""
    return not r.claimed and ordering.waits_for_voice(
        list(r.entries), [(iv, t_ms, endpoint)], conv.clock.now_ms(), conv.cfg.resume_window_ms,
        conv.cfg.resume_hold_max_ms) is not None


def _resumed_voice(conv: "Conversation", r: "Running") -> tuple[str, int, str] | None:
    """The check repeated right before sealing: a voice open on a device that contributed to the batch."""
    return next(((iv, onset, ep) for iv, onset, ep in conv.ear.open_interventions()
                 if resumed(conv, r, iv, ep, onset)), None)


def _hold(conv: "Conversation", r: "Running", iv: str | None, onset: int | None = None,
          endpoint: str | None = None) -> None:
    """The run stops and its batch goes back; the inbox keeps it until that voice ends, or the hold's bound. A voice
    whose onset never reached the manager (it opened after the last checkpoint) is noted open here, so the inbox
    holds by the same rule the run did."""
    conv.inbox.requeue(list(r.batch_ids))
    if iv is not None and onset is not None:
        conv.inbox.voice_open(iv, onset, endpoint)
    _emit(conv, "held", r, waits_for=iv)


def _checkpoint(conv: "Conversation", r: "Running") -> None:
    if r.interrupt is None:
        return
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
    if r.interrupt == "stalled":
        raise _Stalled()                           # its requests are closed already; what he is owed is said after
    now = conv.clock.now_ms()
    conv.inbox.account(list(r.batch_ids), "silent", now)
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
                     voice_endpoint=r.ctx.endpoint, memory=tuple(memory), him=him)
    batch_ms = min((e.sealed_ms for e in batch.envelopes), default=now)
    folded, until, folded_why = snapshot.timeline(conv.store, conv.lease, conv.account, view, ended, batch_ms, conv.cfg)
    view = dataclasses.replace(view, folded=tuple(folded), until_ms=until, ended=tuple(ended or ()))
    prompt = compose(view, batch.envelopes, conv.cfg)
    r.known = {"HIM": {"text": prompt.him, "clocks": ()},
               "TIMELINE": timeline.evidence(list(view.folded), view.until_ms, list(view.turns), list(view.ended),
                                             now, conv.cfg, offset)}
    lines, focus_meta = await focus.take(conv, asked)
    text, evidence, did = focus.block(lines, conv.cfg, set(str((him_read and him_read.ref) or "").split("\n")) - {""},
                                      r.known, since)
    if text:                                        # last in the tail: what the model reads last
        prompt = dataclasses.replace(prompt, state=f"{prompt.state}\n\n{text}")
        r.known["FOCUS"] = evidence
    waiting = hold.note(conv, r)                    # a reply ready before these entries waits for his voice (R3)
    if waiting:
        prompt = dataclasses.replace(prompt, input=f"{prompt.input}\n{waiting}")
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
    repaired = False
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
        stream = guard.stream(conv.em, conv.cfg, events, refs)
        try:
            async for ev in stream:
                _checkpoint(conv, r)
                if first:
                    first = False
                    _emit(conv, "model_first_token", r, ttft_ms=conv.clock.mono_ms() - t0)
                    stage = "model_first_ms" if n_step == 0 else "model_after_tool_ms"
                    r.stages[stage] = r.stages.get(stage, 0) + conv.clock.mono_ms() - t_step
                if isinstance(ev, TextDelta):
                    text += ev.text
                elif isinstance(ev, ToolCall):
                    called = True
                    if not text:                         # work before any word of the answer: the cover, once
                        await cover.say(conv, r, ev.name)
                    over = last or (_is_read(conv, ev) and _read_budget(conv, r, steps))   # never made past either
                    steps.append((ev, ToolResult("refused", data={"reason": STEPS_DONE if last else READS_DONE})
                                   if over else await _tool(conv, r, ev)))
                    _checkpoint(conv, r)
                    if r.door_line:                      # the act's door answered him: its line, as is, ends the run
                        return await before_model.door(conv, r, batch, _real(steps), stream)
                elif isinstance(ev, Command):
                    order = commands.parse(ev)
                    r.reading = getattr(order, "complete", r.reading)     # its last reading of his thought
                    _emit(conv, "command", r, command=ev.name, complete=getattr(order, "complete", None),
                          later=getattr(order, "later", None), not_his=getattr(order, "not_his", None),
                          derived=sum(c.derived for c in getattr(order, "claims", ())),
                          unclaimed=ev.args.get(UNCLAIMED))
                    r.unclaimed = int(ev.args.get(UNCLAIMED) or 0)
                    if isinstance(order, commands.Stop):
                        called = True
                        if await stop.take(conv, r, order, steps) and order.scope in commands.ABANDONS:
                            await stop.stopped(conv, r)  # the run in course is abandoned: nothing more of it
                            return
                        continue                         # a stop of our voice or of what plays: the run may go on
                    if isinstance(order, commands.Reply):
                        r.ordered = True                 # a reply is an order: a stop after it stops nothing
                    r.judged_not_his = getattr(order, "not_his", False)
                    if r.handed and r.handed == _real(steps):   # all it did was hand his words on: the cover answers
                        return await cover.handed(conv, r, batch, steps)
                    if await _command(conv, r, batch, order, steps, last_try=repaired):
                        return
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
        if r.stopped and called and not r.ordered:  # a stop, and nothing more: the batch closes stopped, unsaid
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


async def _tool(conv: "Conversation", r: "Running", call: ToolCall) -> ToolResult:
    held = r.actions_held or (PERSON_SPEAKING if r.claimed and conv.inbox.pending() else None)
    decision = conv.gw.request(r.ctx, call, held=held)   # a run that acted and was not restarted: words of his it
                                                         # has not read hold its next act, as his open voice does
    deadline = conv.clock.mono_ms() + conv.cfg.tool_ms
    if isinstance(decision, Read):
        t_tool = conv.clock.mono_ms()
        with guard.measured(conv.em, conv.cfg, "tools", {"run": r.run_id}):
            result = await dispatch.read(conv.gw, conv.tools, call, deadline)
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
        if dispatch.went(result.status):
            r.claimed = True                        # it went out — landed, or we cannot tell: the run is never
        return result                               # restarted, and his next words FOLLOW it
    r.acts_refused.append(call.name)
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
        result = ToolResult("ok" if standing["state"] == "provider_accepted" else "refused",
                            data={**standing, "repeat": claimed.repeat})
    if result.status != "ok":
        r.acts_refused.append(call.name)
        if isinstance(result.data, dict) and result.data.get(ASKS[0]) == ASKS[1]:
            r.actions_held = ASKED_WHICH     # a refusal that asks him which: no other act this answer, only reads
    elif isinstance(result.data, dict) and result.data.get("says") == DOOR and met(result.data):   # its door's own
        r.door_line = str(result.data.get("say") or "").strip()      # dialogue, never reworded — once its effect is met
    elif isinstance(result.data, dict) and result.data.get("says") == COVER:
        r.handed += 1                        # it only handed his words on: the cover answers for it (`cover.handed`)
    r.sounding = result.status == "ok" and isinstance(result.data, dict) and result.data.get("says") == SOUND
    return result                            # its LAST act started what he hears: the reply is written, not spoken


def met(data: dict) -> bool:
    """May an act's own line be spoken as is? Only when its receipt says the effect was read back (`done: met`), or
    says nothing of it: an act whose effect is `unmet`, only `started` or `unverifiable` is the model's to tell."""
    return "done" not in data or data.get("done") == "met"


#: a refused figure's repair: the answer again without what it cannot back — the honest line only if that fails too
RESTATE = "these figures are not in the evidence they cite: reply again without them (what was found, or a question)"
#: an order written as the reply's words, and a silence after a refused act: what the repair round says
AS_TEXT = "the text is what the person hears: the order is the call itself, never its words"
SAY_THE_ACT = "an act held or refused is a reply that says so"
EMPTY = "a reply is the words he hears: it has none"
TYPED_TO_YOU = "a line typed to you is addressed to you: reply to it"
LATER = "work is started only by its call: call the act or start_task now, or reply with only what was done"
#: the source of an evidence built from his own entries
HIS_WORDS = "his_words"
NO_ORDER = "the answer is an order: reply or no_reply"
UNREAD = "your order could not be read (its arguments were not valid JSON): send it again"
SAY_WHAT_WAS_FOUND = "you read for his words: a reply says what was found, or what is missing to answer"


#: the call ids of the run's own repair steps: never a read
ORDERS_ID, CLAIMS_ID, READS_ID, STEPS_ID = "orders", "claims", "reads", "steps"
PSEUDO = frozenset({ORDERS_ID, CLAIMS_ID, READS_ID, STEPS_ID})
READS_DONE = "no more reads in this answer: reply with what you have, and say what is missing"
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
#: the orders' names, as the model could write them in its text instead of calling them
ORDER_NAMES = ("reply", "no_reply", *commands.STOPS)
ORDER_TEXT = tuple(f"{n}(" for n in ORDER_NAMES) + tuple(f"<{n}" for n in ORDER_NAMES) + ("no_reply ",)


def _order_text(text: str) -> bool:
    return str(text or "").strip().casefold().startswith(ORDER_TEXT)


#: where a line we said came from (`says.origin`): the model's reply, a reply restated after a refused figure, the
#: honest line for a figure it could not confirm (and its second wording), the language's failure line — and a
#: notice, which answers nothing
REPLY, RESTATED, UNVERIFIED, FAILURE, DOOR = "reply", "restated", "unverified_fact", "failure", "door"
UNVERIFIED_ALT = "unverified_fact_alt"
LISTENING = "listening"                 # half a thought whose rest never came: «go on, I'm listening»
COVER = PORT_COVER                      # the line said while a voice answer works: no answer, never one to repeat


def _last_answer(conv: "Conversation") -> str:
    """Where our last ANSWER to a request came from ('' with none): a notice said since is not an answer."""
    for _k, row in conv.store.view(conv.account).recent("says", 8):
        if row.get("origin") not in ("notice", COVER) and not row.get("notice_key"):
            return str(row.get("origin") or REPLY)
    return ""


async def _command(conv: "Conversation", r: "Running", batch: Batch, cmd, steps: list, *, last_try: bool) -> bool:
    """Carry out the model's order. False = repair (a claim did not match: the answer again without it; once more when
    the honest line was our last line, so it is never said twice in a row); True = the run is over."""
    now, r.facts = conv.clock.now_ms(), _landed(conv, steps, r.effects)   # r.facts: what a line of it asserts, re-read
    if isinstance(cmd, commands.Reply) and not str(cmd.text or "").strip():
        _emit(conv, "command", r, command="empty_reply")        # an answer he would not hear: never published
        if not last_try:
            steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": EMPTY})))
            return False
        if not await _say_lost(conv, r, batch, steps, "empty_reply"):
            _silent(conv, r, "empty_reply", now)
        return True
    if isinstance(cmd, commands.Reply) and _order_text(cmd.text):
        _emit(conv, "command", r, command="order_as_text")    # his line would be our protocol's words: never said
        if not last_try:
            steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": AS_TEXT})))
            return False
        if not await _say_lost(conv, r, batch, steps, "order_as_text"):
            _silent(conv, r, "order_as_text", now)
        return True
    if isinstance(cmd, commands.Reply) and cmd.later and not any(x.status == "ok" and isinstance(x.data, dict) and ("started" in x.data or x.data.get("done") == "started") for _, x in steps):
        _emit(conv, "command", r, command="promise_unstarted")   # promised, neither done nor started (a landed act whose receipt says `started` is)
        if not last_try:
            steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": LATER})))
            return False
        await _fail(conv, r, "promise_unstarted")   # a promise twice is never closed as his answer
        return True
    if isinstance(cmd, commands.Reply):
        this_run = frozenset(e.id for _call, res in steps for e in getattr(res, "evidence", ()))
        his = CL.his_words(conv, r)                 # his figures are evidence too: never ours
        evidence = {**CL.valid(conv.store.view(conv.account), now), **his}
        bad = CL.check(list(cmd.claims), evidence, this_run, conv.cfg.derived_claims_open, tuple(r.refused))
        r.refused += [c.value for c, _why in bad if not c.derived]     # refused here, never laundered as derived
        block = bool(conv.prefs("claims_block", False))   # his rule (genesis `conversation.prefs`): off, a shadow
        held = [c for c, _why in bad]               # what did not match: never counted as backed, even in shadow
        if (cmd := CL.read_or_cut(conv, r, cmd, evidence, steps, block=block, last_try=last_try)) is None:
            return False                            # a figure with no source: its one round to read it
        if (bad or r.unclaimed) and not block:      # shadow: said as the model wrote it, the figures only annotated
            CL.annotate(conv, r, bad, evidence, steps)
            bad = []
        if not bad and not last_try and block and conv.cfg.derived_claims_repair and any(
                c.derived for c in cmd.claims):
            steps.append((ToolCall("claims", "claims_check", {}),       # the switch on: its one round says the basis
                          ToolResult("refused", data={"derived": "say what each derived figure rests on"})))
            return False
        valid = evidence
        if bad:
            _emit(conv, "command", r, command="reply_blocked", claims=[why for _c, why in bad],
                  detail=[CL.detail(c, why, valid.get(c.evidence_id)) for c, why in bad])
            line = _line(conv, "unverified_fact", r)
            again = bool(line) and _last_answer(conv) == UNVERIFIED  # the honest line twice in a row is never said
            if not last_try or (again and not r.restated_again):
                r.restated_again = r.restated_again or last_try
                if last_try:
                    _emit(conv, "command", r, command="restate_forced")
                steps.append((ToolCall("claims", "claims_check", {}),
                              ToolResult("refused", data={"mismatch": [why for _c, why in bad], "restate": RESTATE})))
                r.restates += 1
                return False
            if again:                               # the restate failed twice: the honest line's second wording —
                _emit(conv, "command", r, command="figures_withheld_again", claims=[why for _c, why in bad])
                alt = _line(conv, UNVERIFIED_ALT, r)    # never «say it again» for a clear question
                if not alt:
                    await _fail(conv, r, "figures_unverified_again")
                    return True
                r.origin = UNVERIFIED_ALT
                if not _park(conv, r, batch, cmd, alt, _real(steps), now):
                    await _publish(conv, r, batch, alt, _real(steps))
                return True
            if line:                                # never silence: the language's honest line, with no figure
                _emit(conv, "command", r, command="figures_withheld", claims=[why for _c, why in bad])
                r.origin = UNVERIFIED
                if not _park(conv, r, batch, cmd, line, _real(steps), now):
                    await _publish(conv, r, batch, line, _real(steps))
                return True
            conv.inbox.account(list(r.batch_ids), "silent", now)
            for req in r.requests:
                close(conv, req, "silent", "silent", r, reason="claims_unverified")
            _emit(conv, "ended", r, outcome="silent", reason="claims_unverified")
            return True
        CL.count_sources(conv, r, [c for c in cmd.claims if c not in held], this_run, his)
        if r.restates:                              # the repair worked: the answer stands without what it could not back
            _emit(conv, "command", r, command="restated", claims=len(cmd.claims), rounds=r.restates)
            r.origin = RESTATED
        if r.acts_refused:                          # an act the gateway refused, then a reply: the judge reads this one
            _emit(conv, "command", r, command="act_refused_then_reply", tools=list(r.acts_refused))
        if _park(conv, r, batch, cmd, cmd.text, _real(steps), now):    # half a thought is not answered: it waits
            return True
        await _publish(conv, r, batch, cmd.text, _real(steps))
        return True
    reason = getattr(cmd, "reason", None) or getattr(cmd, "name", "")
    if isinstance(cmd, commands.NoReply) and r.stopped:     # a stop, then «nothing more»: stopped, never asked again
        await stop.stopped(conv, r)
        return True
    if isinstance(cmd, commands.NoReply) and r.acts_refused and not r.asked_to_say:
        r.asked_to_say = True                   # a held or refused act is said, never a silence: asked once
        _emit(conv, "command", r, command="no_reply_after_refused_act", tools=list(r.acts_refused))
        steps.append((ToolCall("orders", "orders_check", {}),
                      ToolResult("refused", data={"refused_act": list(r.acts_refused), "reason": SAY_THE_ACT})))
        return False
    reads = _reads(steps, conv)
    typed = _typed_only(r)
    if (isinstance(cmd, commands.NoReply) and (reads or (typed and not _barge_cut(conv, r))) and _said_something(r)
            and not r.asked_after_reads and not r.judged_not_his):   # «not his», read for or not, is its judgement           # it read for him, or he typed to us — and then nothing: asked
        r.asked_after_reads = True                  # once. A no_reply to his VOICE is the model's judgement: final
        _emit(conv, "command", r, command="no_reply_after_reads" if reads else "no_reply_typed", tools=reads)
        steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data=(
            {"read": reads, "reason": SAY_WHAT_WAS_FOUND} if reads else {"reason": TYPED_TO_YOU}))))
        return False
    if isinstance(cmd, commands.NoReply) and cmd.complete is False and _park(conv, r, batch, cmd, None, _real(steps), now):
        return True                             # «something is missing» and no reply: silent only once he did not go on
    if isinstance(cmd, commands.NoReply) and cmd.complete is False and typed:
        r.publish_at = now + conv.cfg.incomplete_grace_ms   # a typed fragment waits for its rest as a voice does
        r.parked = (None, _real(steps), batch, reason)
        _emit(conv, "held", r, waits_for="grace", until_ms=r.publish_at, complete=False)
        return True
    if isinstance(cmd, commands.NoReply) and cmd.complete is False and await _listening(conv, r, batch, _real(steps)):
        return True                             # its grace already over and no rest came: never nothing
    _silent(conv, r, reason, now)
    return True


def _park(conv: "Conversation", r: "Running", batch: Batch, cmd, text: str | None, steps: int, now: int) -> bool:
    """The order waits for its grace — the model's reading of the thought if it gave one, the marks' otherwise. True:
    parked (`text` None: a silent close waits)."""
    r.publish_at = _grace(conv, batch, getattr(cmd, "complete", None))
    if r.publish_at is None or now >= r.publish_at:
        return False
    r.parked = (text, steps, batch, getattr(cmd, "reason", ""))
    r.stages["parked_at"] = now
    _emit(conv, "held", r, waits_for="grace", until_ms=r.publish_at, complete=getattr(cmd, "complete", None))
    return True


def _silent(conv: "Conversation", r: "Running", reason: str, now: int) -> None:
    if conv.waiting is not None and conv.waiting is not r and r.judged_not_his:
        hold.not_his(conv, r.ctx.endpoint)      # a chunk the model judged not his while a reply waits
    for req in r.requests:
        close(conv, req, "silent", "silent", r, reason=reason)
    cut = _barge_cut(conv, r)
    conv.inbox.account(list(r.batch_ids), "silent", now, reason=BARGE if cut else None)
    _emit(conv, "ended", r, outcome="no_reply", reason=reason, after_refused_act=bool(r.acts_refused),
          after_reads=r.asked_after_reads, typed_only=_typed_only(r), barge_cut=cut)


def _barge_cut(conv: "Conversation", r: "Running") -> bool:
    """His voice in this batch began while a line of ours sounded, and that line ended CUT — by his voice, not by our
    stop: the batch is a barge-in that stopped us."""
    voice = [e.onset_ms for e in r.ctx.batch.values() if e.is_user and e.kind is EnvelopeKind.USER_UTTERANCE]
    if not voice:
        return False
    cut = [(row["t_ms"], row.get("ended_ms") or row["t_ms"]) for _k, row in conv.store.view(conv.account).recent(
        "says", 8) if row.get("outcome") == "cut" and not row.get("stopped")]
    return any(start <= onset <= end for onset in voice for start, end in cut)


def _typed_only(r: "Running") -> bool:
    """Every entry of his in the batch was typed: a line typed to the agent is addressed to it."""
    users = [e for e in r.ctx.batch.values() if e.is_user]
    return bool(users) and all(e.kind is EnvelopeKind.USER_TEXT for e in users)


async def _publish(conv: "Conversation", r: "Running", batch: Batch, text: str, steps: int, *,
                   due: str | None = None) -> None:
    """Seal, say, close the requests, account the batch. Never by voice over his open voice: the reply waits, parked
    (`hold.park`); `due` says it waited and why it goes now — `wall`: as text only."""
    reply = choose(batch.envelopes, conv.devices.get(r.ctx.endpoint or "", Device(r.ctx.endpoint)),
                   text_gets_voice=bool(conv.prefs("reply_voice_to_text", True)))     # his rule, as it stands now
    if r.sounding and r.origin in (REPLY, RESTATED):  # what he asked to hear is sounding: the reply is written only
        reply = dataclasses.replace(reply, channels=frozenset({"text"}), voice_unavailable=False)
    if due is None and batch.reason == MONOLOGUE:    # a monologue past its ceiling: the wall while he still speaks,
        due = "wall" if hold.open_on(conv, *hold.devices_of(r)) is not None else "voice"   # the voice once he stopped
    if due is None and hold.floor_his(conv, r, voice="voice" in reply.channels):
        hold.park(conv, r, batch, text, steps)  # his voice is open, or he said more since: it waits for those words
        return
    if due == "wall":
        reply = dataclasses.replace(reply, channels=frozenset({"text"}))
    hold.absorb(conv, r)                        # a reply that waited goes out with this one
    if not _seal_batch(conv, r, batch):
        conv.inbox.requeue(list(r.batch_ids))   # fenced: the batch waits; the request stays open
        r.requeued = True
        return
    if reply.voice_unavailable:
        conv.speaker.voice_unavailable(r.run_id, r.ctx.endpoint, r.trace)
    conv.state = MgrState.SPEAKING
    t_say = conv.clock.mono_ms()
    if "parked_at" in r.stages:
        r.stages["grace_wait_ms"] = max(0, conv.clock.now_ms() - r.stages.pop("parked_at"))
    say_id = await conv.speaker.say(run_id=r.run_id, request_id=r.ctx.request_id, text=text, channels=reply.channels,
                           endpoint=r.ctx.endpoint, trace=r.trace,
                           iv=next(iter(r.ctx.batch.values())).refs.intervention_id if r.ctx.batch else None,
                           origin=r.origin)
    _arrived_said(conv, r)
    lost = r.origin == FAILURE                  # «I lost that» said in place: told, and still a failure (as `_fail`)
    for req in r.requests:
        close(conv, req, *(("recovered", "recovered") if lost else ("answered", "answered")), r, steps=steps,
              stages={**r.stages, "publish_ms": conv.clock.mono_ms() - t_say}, **({"reason": r.lost} if lost else {}))
    conv.inbox.account(list(r.batch_ids), "told", conv.clock.now_ms())
    _emit(conv, "ended", r, outcome="failed" if lost else "answered", requests=len(r.requests),   # one close per
          **({"reason": r.lost, "said": True} if lost else {}))                                  # request, its req
    records.owe(conv, r.run_id, batch.envelopes, say_id)   # with what SOUNDED of it, when it ends


async def _listening(conv: "Conversation", r: "Running", batch: Batch, steps: int) -> bool:
    """Half a thought, and the rest never came: never nothing — the language's «go on, I'm listening», once (never
    twice in a row, by where our last answer came from). False: no line, or it was our last answer."""
    line = _line(conv, LISTENING, r)
    if not line or _last_answer(conv) == LISTENING:
        return False
    waits = _resumed_voice(conv, r)             # his voice up again on that device: it waits for its silence
    if waits is not None:
        _hold(conv, r, *waits)
        raise _Stop()
    _emit(conv, "command", r, command=LISTENING)
    r.origin = LISTENING
    await _publish(conv, r, batch, line, steps)
    return True


def _seal_batch(conv: "Conversation", r: "Running", batch: Batch) -> bool:
    """The first publication seals every intervention of the person's in the batch — all of them, or none and the run
    is fenced."""
    ivs = [env.refs.intervention_id for env in batch.envelopes if whole(env)]   # an incomplete one asks, unsealed
    if not conv.gw.seal_publication(r.ctx, ivs):
        _emit(conv, "fenced", r)
        return False
    r.effect_open = True                            # sealed: its answer is going out
    return True


def _arrived_said(conv: "Conversation", r: "Running") -> None:
    """The model's answer went out with the lines owed in its state (ARRIVED) in view: it carried them, so they are
    said — never said again in the next free moment. A line of the host's own (a failure, «go on») carried nothing."""
    if conv.owed is None or not r.arrived or r.origin not in (REPLY, RESTATED):
        return
    for key in r.arrived:
        conv.owed.settle(key)
    _emit(conv, "command", r, command="arrived_said", lines=len(r.arrived))
