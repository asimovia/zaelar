"""The run's mouth: publish a line, stay silent, ask him to go on, seal the batch, and what decides whether it parks.
Split out of `run.py`; it imports only `ending` and `act`."""
from __future__ import annotations

import asyncio
import dataclasses
from typing import TYPE_CHECKING

from conversation.gateway.authority import whole
from conversation.inbox.mailbox import MONOLOGUE, Batch
from conversation.inbox import ordering
from conversation.manager import hold
from conversation.manager import record as records
from conversation.mouth import Device, choose
from conversation.composer.compose import BARGE
from conversation.ports import RELIEVED
from conversation.types import EnvelopeKind, MgrState
from conversation.manager.ending import COVER, DOOR, FAILURE, LISTENING, REPLY, RESTATED, _Stop, _emit, _grace, close

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation, Running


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


def _last_answer(conv: "Conversation") -> str:
    """Where our last ANSWER to a request came from ('' with none): a notice said since is not an answer."""
    for _k, row in conv.store.view(conv.account).recent("says", 8):
        if row.get("origin") not in ("notice", COVER) and not row.get("notice_key"):
            return str(row.get("origin") or REPLY)
    return ""


def _park(conv: "Conversation", r: "Running", batch: Batch, cmd, text: str | None, steps: int, now: int) -> bool:
    """The order waits for its grace: a ready reply the short one, a silent close (`text` None, read as incomplete)
    the one that waits for his rest. True: parked."""
    r.publish_at = _grace(conv, batch, rest=text is None)
    if r.publish_at is None or now >= r.publish_at:
        return False
    r.parked = (text, steps, batch, getattr(cmd, "reason", ""))
    r.stages["parked_at"] = now
    _emit(conv, "held", r, waits_for="grace", until_ms=r.publish_at, complete=getattr(cmd, "complete", None))
    return True


def _silent(conv: "Conversation", r: "Running", reason: str, now: int) -> None:
    hold.absorb(conv, r)                        # a dead reply of an acted run closes with this one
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


#: why a line that waited is not said: a fact he changed since, or a fact that moved with no words to say it now
UNWORDED = "unworded"


async def _reread(conv: "Conversation", r: "Running", text: str, *, waited: bool = True) -> tuple[str | None, str]:
    """The facts a line asserts as DONE (`r.facts` whose receipt said `met`, each with its reservation), re-read NOW
    where they live (`Tools.attest`) — only a done fact can have fallen since; one that was still `started` may only
    have risen, and its line stays. All as they were → the line as it is; some changed by a later order of his
    (`RELIEVED`) and none otherwise → nothing to say; one that reads otherwise now → the line redone from the facts as
    they read now (`_acted`), in the language of his words — and with no words for it, nothing (`UNWORDED`), never the
    line that is no longer true. Never a word of the line is read: only its facts. A line that did NOT wait reads only
    whether a later order of his moved what an act of it started or did (`RELIEVED`): an earlier run never says «it
    plays» over his «stop» (H4). (line or None, why not)"""
    attest = getattr(conv.tools, "attest", None)
    if attest is None:
        return text, ""
    facts, moved, relieved, read = [], [], False, {}
    for f in r.facts:
        was = (f.get("data") or {}).get("done")
        now = await asyncio.to_thread(attest, f["effect"]) if f.get("effect") else None
        if now is not None and now != was:
            read[f["effect"]] = now             # the book keeps it: TIMELINE draws the act as it reads now
        if now == RELIEVED:                     # a later order of his moved it: whether it was done or started
            relieved = True
            continue
        if now is not None and now != was and was == "met" and waited:
            moved.append({"act": f.get("act"), "was": was, "now": now})
            f = {**f, "data": {**(f.get("data") or {}), "done": now}}
        facts.append(f)
    if read:
        with conv.book.tx() as b:
            for effect, now in read.items():
                b.reread(effect, now)
    if waited or relieved:                      # a line said at once that nothing moved: no re-read to tell
        _emit(conv, "command", r, command="reread", facts=len(r.facts), moved=moved, relieved=relieved)
    if not moved:
        return (None, RELIEVED) if relieved else (text, "")
    r.facts = facts                             # as they read now: what an unworded line still owes him
    return (await _acted(conv, r, facts, rest="") or None), UNWORDED


async def _acted(conv: "Conversation", r: "Running", acts: list[dict], rest: str = "not_done") -> str:
    """The host's line for what landed, in the language of his words; it may block (a model words it): in a thread.
    `rest`: what those acts do not cover — `not_done` (the run did not reach its end), "" (a finished line re-read)."""
    if r.promise_pending:  # A re-read can change a verdict but cannot identify which request it covered.
        rest = "partial"
    acted = getattr(conv.words, "acted", None)
    return str(await asyncio.to_thread(acted, acts, _his_text(r), rest) or "") if acted is not None else ""


async def _publish(conv: "Conversation", r: "Running", batch: Batch, text: str, steps: int, *,
                   due: str | None = None) -> None:
    """Seal, say, close the requests, account the batch. Never by voice over his open voice: the reply waits, parked
    (`hold.park`); `due` says it waited and why it goes now — `wall`: as text only. A line that waited re-reads the
    facts it asserts first (`_reread`)."""
    waited = due is not None or "parked_at" in r.stages     # for his voice, or for its grace: its facts may have moved
    reply = choose(batch.envelopes, conv.devices.get(r.ctx.endpoint or "", Device(r.ctx.endpoint)),
                   text_gets_voice=bool(conv.prefs("reply_voice_to_text", True)))     # his rule, as it stands now
    if r.sounding and r.origin in (REPLY, RESTATED):  # what he asked to hear is sounding: the reply is written only
        reply = dataclasses.replace(reply, channels=frozenset({"text"}), voice_unavailable=False)
    if due is None and batch.reason == MONOLOGUE:    # a monologue past its ceiling: the wall while he still speaks,
        due = "wall" if hold.open_on(conv, *hold.devices_of(r)) is not None else "voice"   # the voice once he stopped
    if due is None and hold.floor_his(conv, r, voice="voice" in reply.channels):
        hold.park(conv, r, batch, text, steps)  # his voice is open, or he said more since: it waits for those words
        return
    if r.facts:                                 # waited: every fact re-read; not: only a later order of his on it
        text, why = await _reread(conv, r, text, waited=waited)
        if text is None:
            if why == UNWORDED:                 # facts moved and nothing words them now: what still landed is owed
                from conversation.manager.failed import landed_facts, owe
                if acts := landed_facts(r):
                    owe(conv, r, why, acts=acts)
            hold.drop(conv, why, r)             # he changed what it was about since, or it has no true words: unsaid
            return
    if due == "wall":
        reply = dataclasses.replace(reply, channels=frozenset({"text"}))
    hold.absorb(conv, r)                        # a dead reply of an acted run is answered with this one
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
                           origin=r.origin, asks=r.door_asks if r.origin == DOOR else "")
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
    ivs = [env.refs.intervention_id for env in batch.envelopes if whole(env, r.ctx)]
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
