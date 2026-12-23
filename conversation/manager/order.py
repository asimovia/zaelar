"""Execute a reply, silence or repair round and explain the decision to the model."""
from __future__ import annotations

import asyncio
import dataclasses
from typing import TYPE_CHECKING

from conversation.inbox.mailbox import Batch
from conversation.manager import claims as CL, commands, stop
from conversation.ports import ACT_CLASS, ADD, EDIT, GO, READ, RELIEVED, ToolCall, ToolResult
from conversation.manager.failed import fail as _fail, landed as _landed, say_lost as _say_lost, went as _went
from conversation.manager.ending import RECEIPT, RESTATED, UNVERIFIED, UNVERIFIED_ALT, _emit, close
from conversation.manager.act import _reads, _real, _said_something
from conversation.manager.say import _acted, _barge_cut, _last_answer, _line, _listening, _park, _publish, _read_effect, _silent, _typed_only

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation, Running


#: a refused figure's repair: the answer again without what it cannot back — the honest line only if that fails too
RESTATE = "these figures are not in the evidence they cite: reply again without them (what was found, or a question)"
#: an order written as the reply's words, and a silence after a refused act: what the repair round says
AS_TEXT = "the text is what the person hears: the order is the call itself, never its words"
SAY_THE_ACT = "an act held or refused is a reply that says so"
EMPTY = "a reply is the words he hears: it has none"
OWES_AN_ANSWER = "an entry in this batch was waiting for its answer: a reply answers it, or says what is missing"
HIS_TURN = "his words in this batch are addressed to you: reply to them, or no_reply with not_his if they are not his"
#: the task whose consent question he heard last still waits, and the run neither acted nor asked (V2-965)
QUESTION_OPEN = ("{n} is still waiting on the question he heard last: if his words answer it, task_say {n} with them; "
                 "if they are about something else, answer that and leave {n} open; never say done without the act, "
                 "and never ask him about it yourself: only its task asks")
#: the source of an evidence built from his own entries
HIS_WORDS = "his_words"
NO_ORDER = "the answer is an order: reply or no_reply"
NO_ACT = ("work=action or later, and no act landed for it: work is started only by its call — call the act it needs "
          "now, never retry a submission or override a refusal, or reply as conversation saying what is missing or what "
          "was refused (needs_input=true)")
UNREAD = "your order could not be read (its arguments were not valid JSON): send it again"
SAY_WHAT_WAS_FOUND = "you read for his words: a reply says what was found, or what is missing to answer"
#: the orders' names, as the model could write them in its text instead of calling them
ORDER_NAMES = ("reply", "no_reply", *commands.STOPS)
ORDER_TEXT = tuple(f"{n}(" for n in ORDER_NAMES) + tuple(f"<{n}" for n in ORDER_NAMES) + ("no_reply ",)


def _unsayable(cmd) -> tuple[str, str] | None:
    """Reject malformed orders before accepting any of their prose."""
    if not isinstance(cmd, commands.Reply):
        return None
    if cmd.work not in commands.WORK:
        return "missing_work", "Classify the reply's work. Do not repeat calls."
    if not cmd.text.strip():
        return "empty_reply", EMPTY
    return ("order_as_text", AS_TEXT) if cmd.text.strip().casefold().startswith(ORDER_TEXT) else None


async def _question_open(conv, r, steps) -> bool:
    """Use host task identity, never his words. Hand back an open consent once before acting. Reads are not acts."""
    from conversation.manager.act import PSEUDO, _is_read
    if any(c.call_id not in PSEUDO and res.status != "refused" and not _is_read(conv, c) for c, res in steps) or any(
            isinstance(res.data, dict) and res.data.get("question_open") for _c, res in steps):
        return False
    if (heard := getattr(getattr(conv, "route", None), "heard_open", None)) is None:
        return False
    try:
        n = str(await asyncio.to_thread(heard, conv.account) or "")
    except Exception as e:  # noqa: BLE001 — unreadable: the reply goes as written, the question stays on its row
        _emit(conv, "command", None, command="question_open_unread", detail=repr(e)[:200])
        return False
    if not n:
        return False
    _emit(conv, "command", r, command="question_open", task=n)
    steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": QUESTION_OPEN.format(n=n), "question_open": n})))
    return True


def _asked_after_hand_back(conv, r, cmd, steps) -> None:
    """One repair round only (INI-103-T14): a reply after the hand-back that still asks him itself is counted."""
    if isinstance(cmd, commands.Reply) and (cmd.needs_input or cmd.offers) and (n := next((res.data["question_open"]
            for _c, res in steps if isinstance(res.data, dict) and res.data.get("question_open")), "")):
        _emit(conv, "command", r, command="asked_after_hand_back", task=n)


def _made_for_a_change(steps: list) -> bool:
    """Use receipt classes, never names. A creation after a failed edit is not a correction. A landed edit wins."""
    failed = made = False
    for _c, res in steps:
        cls = res.data.get(ACT_CLASS) if isinstance(res.data, dict) else None
        if cls == EDIT and _went(res):
            return False                        # the change landed: whatever else was made, his reply says it
        failed = failed or cls == EDIT
        made = made or (failed and cls == ADD and _went(res))
    return made


#: a receipt's verdicts that say the act went out but its end state was not seen (yet): `started`, `unverifiable`
UNSEEN = ("started", "unverifiable")
CONFIRM_EVERY_MS = 250


async def _unconfirmed(conv, r) -> bool:
    """Only an initial missing read skips verification. Later gaps cannot retract an outstanding verdict."""
    attest = getattr(conv.tools, "attest", None)
    todo = [i for i, f in enumerate(r.facts) if f.get("effect") and (f.get("data") or {}).get("done") in UNSEEN]
    until, unseen = conv.clock.mono_ms() + conv.cfg.confirm_wait_ms, set()
    while attest is not None and todo:
        for i in todo:
            now = await _read_effect(r, attest, r.facts[i]["effect"])
            if now == "met":
                r.facts[i] = {**r.facts[i], "data": {**(r.facts[i].get("data") or {}), "done": "met"}}
            if now in ("met", RELIEVED):
                unseen.discard(i)
            elif now is not None:
                unseen.add(i)
        todo = sorted(unseen)
        if not todo or conv.clock.mono_ms() >= until:
            break
        await conv.clock.sleep_until(min(until, conv.clock.mono_ms() + CONFIRM_EVERY_MS))
    for i in unseen:            # read and not seen: said as asked and not confirmed — «started» is worded as under way
        r.facts[i] = {**r.facts[i], "data": {**(r.facts[i].get("data") or {}), "done": "unverifiable"}}
    return bool(unseen)


async def _by_receipt(conv, r, batch: Batch, steps: list, now: int, *, report: bool) -> bool:
    """When receipts own the reply, missing words must never restore the model's claim."""
    made = _made_for_a_change(steps)
    unseen = await _unconfirmed(conv, r)
    if not r.facts or not (made or unseen or r.promise_pending or report):
        return False
    line = await _acted(conv, r, r.facts, rest="not_done" if made else "")
    if not line:
        await _fail(conv, r, "promise_unstarted" if r.promise_pending else "unworded")
        return True
    why = "correction" if made else "promise_unstarted" if r.promise_pending else "unconfirmed" if unseen else "action"
    _emit(conv, "command", r, command="said_by_receipt", acted=len(r.facts), why=why)
    r.origin = RECEIPT
    if not _park(conv, r, batch, commands.Reply(line, complete=getattr(r, "reading", None)), line, _real(steps), now):
        await _publish(conv, r, batch, line, _real(steps))
    return True


def _asked_on_his_turn(conv, r, cmd, steps: list, reads: list, typed: bool) -> bool:
    """Ask once on his turn (CRIT-CT6). A barge stops us, an incomplete thought without a read waits."""
    if not isinstance(cmd, commands.NoReply) or r.judged_not_his:
        return False
    if (reads or (cmd.complete is not False and not _barge_cut(conv, r))) and _said_something(r) \
            and not r.asked_after_reads:
        r.asked_after_reads = True
        _emit(conv, "command", r, command="no_reply_after_reads" if reads else "no_reply_on_his_turn", tools=reads)
        steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data=(
            {"read": reads, "reason": SAY_WHAT_WAS_FOUND} if reads else {"reason": HIS_TURN}))))
        return True
    if r.asked_after_reads and cmd.complete is not False:
        _emit(conv, "command", r, command="silent_after_asked", voice=not typed)
    return False


def _a_question(cmd, r: "Running") -> bool:
    """`work=action` that declares `needs_input` and landed nothing asks for what the act lacks: it claims no act.
    Never a promise (`later`): an unstarted promise stays one, whatever it asks (INI-103-T18)."""
    return (isinstance(cmd, commands.Reply) and cmd.work == "action" and cmd.needs_input and not cmd.later
            and not r.facts)


def _no_act(conv: "Conversation", r: "Running", cmd, steps: list, last_try: bool) -> bool:
    """It did not act when it should — `work=action` with no act landed, or work promised for later with none started:
    ONE class, one path, the one repair round «no order» has, with its reason (INI-103-T2); a second time it is told
    and ends."""
    if (not isinstance(cmd, commands.Reply) or last_try or r.asked_for_order
            or not (cmd.later or cmd.work == "action" and not r.facts)):
        return False
    r.asked_for_order = True
    _emit(conv, "command", r, command="promise_unstarted" if cmd.later else "action_without_act", acted=len(r.facts))
    steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": NO_ACT})))
    return True


async def _command(conv: "Conversation", r: "Running", batch: Batch, cmd, steps: list, *, last_try: bool) -> bool:
    """Return False to repair the order or True to end the run."""
    now, r.facts = conv.clock.now_ms(), _landed(conv, steps, r.effects)   # r.facts: what a line of it asserts, re-read
    if _a_question(cmd, r):    # it asks a prerequisite with nothing landed: a question, never a claim to verify (T18)
        _emit(conv, "command", r, command="question_not_act")
        cmd = dataclasses.replace(cmd, work="conversation")
    report = isinstance(cmd, commands.Reply) and cmd.work == "action"
    later = isinstance(cmd, commands.Reply) and cmd.later
    # A confirmed view serving data is itself a read answer. Never send that answer
    # to a second writer after checking its claims, or permit another act during repair.
    view = bool(r.facts) and all(f["data"].get(ACT_CLASS) in (GO, READ) and f["data"].get("done") == "met"
                                 and f["data"].get("result") is not None for f in r.facts)
    view = view and len(r.facts) + len(_reads(steps, conv)) == _real(steps)
    unsaid = _unsayable(cmd)
    if view and report and not last_try and not later:
        unsaid = ("missing_work", "The view returned data. Answer the question from those data as mixed. No more calls.")
    if not last_try and not later and not r.facts and getattr(cmd, "work", None) == "mixed":
        unsaid = ("missing_work", "No change landed. Reply only with the read result or clarification.")
    if later and not r.promise_pending:
        r.promise_pending = len(steps) + 1
    if unsaid is not None:      # an answer he would not hear, or our protocol's words: never said
        _emit(conv, "command", r, command=unsaid[0])
        if not last_try:
            steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": unsaid[1], "reply_only": unsaid[0] == "missing_work"})))
            return False
        if unsaid[0] == "missing_work" and not r.facts:
            await _fail(conv, r, unsaid[0])
        elif not await _say_lost(conv, r, batch, steps, unsaid[0]):
            _silent(conv, r, unsaid[0], now)
        return True
    if _no_act(conv, r, cmd, steps, last_try):
        return False
    if isinstance(cmd, commands.Reply) and await _by_receipt(conv, r, batch, steps, now, report=report):
        return True
    # Repair can change the wording, never discharge declared work just by reclassifying the reply.
    repair = steps[r.promise_pending:] if r.promise_pending else []
    refused = any(c.name in r.acts_refused and res.status != "ok" for c, res in repair)
    answer = isinstance(cmd, commands.Reply) and cmd.work == "conversation" and not cmd.offers
    owed = r.promise_pending and not (answer and (refused or cmd.needs_input))
    # A successful read can answer the factual part, never attest the missing action.
    read = owed and answer and _reads([(c, res) for c, res in repair if res.status == "ok"], conv)
    partial = _line(conv, "acted_not_done", r) if read else ""
    if later or report or (owed and not partial):
        await _fail(conv, r, "unverified_action" if report and not cmd.later else "promise_unstarted")
        return True
    if isinstance(cmd, commands.Reply) and not r.cut and not last_try and await _question_open(conv, r, steps): return False  # noqa: E701
    _asked_after_hand_back(conv, r, cmd, steps)
    if isinstance(cmd, commands.Reply):
        this_run = frozenset(e.id for _call, res in steps for e in getattr(res, "evidence", ()))
        his = CL.his_words(conv, r)                 # his figures are evidence too: never ours
        evidence = {**CL.valid(conv.store.view(conv.account), now), **his}
        bad = CL.check(list(cmd.claims), evidence, this_run, conv.cfg.derived_claims_open, tuple(r.refused))
        cmd, offer = CL.offer_reply(conv, r, cmd, steps, evidence, bad)
        r.refused += [c.value for c, _why in bad if not c.derived]     # refused here, never laundered as derived
        block = offer or bool(conv.prefs("claims_block", False))   # his rule (genesis `conversation.prefs`): off, a shadow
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
        if offer:
            CL.publication(conv, r, cmd.claims, evidence)
        CL.count_sources(conv, r, [c for c in cmd.claims if c not in held], this_run, his)
        if r.restates:                              # the repair worked: the answer stands without what it could not back
            _emit(conv, "command", r, command="restated", claims=len(cmd.claims), rounds=r.restates)
            r.origin = RESTATED
        if r.acts_refused:                          # an act the gateway refused, then a reply: the judge reads this one
            _emit(conv, "command", r, command="act_refused_then_reply", tools=list(r.acts_refused))
        if cmd.offers and (suggest := getattr(conv.route, "suggest", None)):
            suggest(conv.account, r.run_id)
        text = f"{cmd.text} {partial}" if partial else cmd.text
        if cmd.work == "mixed" and not view and r.facts and (receipt := await _acted(conv, r, r.facts, rest="")):
            text = f"{text} {receipt}"
        if not _park(conv, r, batch, cmd, text, _real(steps), now):
            await _publish(conv, r, batch, text, _real(steps))
        return True
    return await _without_reply(conv, r, batch, cmd, steps, now, last_try)


async def _without_reply(conv, r, batch, cmd, steps, now, last_try):
    """Decide whether silence is allowed or the model owes a reply."""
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
    if r.cut and isinstance(cmd, commands.NoReply) and not cmd.not_his:
        if not last_try:
            steps.append((ToolCall("orders", "orders_check", {}),
                          ToolResult("refused", data={"reason": "Reply asking for the missing part."})))
            return False
        await _fail(conv, r, "no_order")
        return True
    from conversation.manager import hold
    if isinstance(cmd, commands.NoReply) and not r.asked_after_reads and hold.order_of(conv, r):
        r.asked_after_reads = True
        _emit(conv, "command", r, command="no_reply_on_requeued")
        steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": OWES_AN_ANSWER})))
        return False
    typed = _typed_only(r)
    if _asked_on_his_turn(conv, r, cmd, steps, _reads(steps, conv), typed):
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
