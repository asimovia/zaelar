"""The model's order: carry out its reply or silence, its repair round, and the lines that tell the model why.
Split out of `run.py`; it imports only `ending`, `act`, `say` and `failed`."""
from __future__ import annotations

from typing import TYPE_CHECKING

from conversation.inbox.mailbox import Batch
from conversation.manager import claims as CL
from conversation.manager import commands
from conversation.manager import stop
from conversation.ports import ACT_CLASS, ADD, EDIT, ToolCall, ToolResult
from conversation.manager.failed import fail as _fail, landed as _landed, say_lost as _say_lost, went as _went
from conversation.manager.ending import RECEIPT, RESTATED, UNVERIFIED, UNVERIFIED_ALT, _emit, close
from conversation.manager.act import _reads, _real, _said_something
from conversation.manager.say import _acted, _barge_cut, _last_answer, _line, _listening, _park, _publish, _silent, _typed_only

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


LATER = "work is started only by its call: call the act or start_task now, or reply with only what was done"
#: the task whose consent question he heard last still waits, and the run neither acted nor asked (V2-965)
QUESTION_OPEN = ("{n} is still waiting on the question he heard last: if his words answer it, task_say {n} with them; "
                 "if they are about something else, answer that and leave {n} open; never say done without the act")


#: the source of an evidence built from his own entries
HIS_WORDS = "his_words"


NO_ORDER = "the answer is an order: reply or no_reply"


UNREAD = "your order could not be read (its arguments were not valid JSON): send it again"


SAY_WHAT_WAS_FOUND = "you read for his words: a reply says what was found, or what is missing to answer"


#: the orders' names, as the model could write them in its text instead of calling them
ORDER_NAMES = ("reply", "no_reply", *commands.STOPS)


ORDER_TEXT = tuple(f"{n}(" for n in ORDER_NAMES) + tuple(f"<{n}" for n in ORDER_NAMES) + ("no_reply ",)


def _order_text(text: str) -> bool:
    return str(text or "").strip().casefold().startswith(ORDER_TEXT)


def _unsayable(cmd) -> tuple[str, str] | None:
    """A reply that can never be said, with why and what the model is told: no words he would hear (`empty_reply`), or
    an order written as its words (`order_as_text`)."""
    if isinstance(cmd, commands.Reply) and not str(cmd.text or "").strip():
        return "empty_reply", EMPTY
    if isinstance(cmd, commands.Reply) and _order_text(cmd.text):
        return "order_as_text", AS_TEXT
    return None


def _owes_an_answer(conv, r, cmd, steps) -> bool:
    """A `no_reply` on a batch that carries an entry whose reply died for these words is asked once for the reply."""
    from conversation.manager import hold
    if not isinstance(cmd, commands.NoReply) or r.asked_after_reads or not hold.order_of(conv, r):
        return False
    r.asked_after_reads = True
    _emit(conv, "command", r, command="no_reply_on_requeued")
    steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": OWES_AN_ANSWER})))
    return True


async def _question_open(conv, r, steps) -> bool:
    """The task whose consent question he heard last still waits on it, and this run made no act (a read is none) and
    was not handed back for it already: the host's reading (`Route.heard_open`), never his words. Handed back with its
    `#n` (True)."""
    if not (n := await _heard_open(conv, steps)):
        return False
    _emit(conv, "command", r, command="question_open", task=n)
    steps.append((ToolCall("orders", "orders_check", {}),
                  ToolResult("refused", data={"reason": QUESTION_OPEN.format(n=n), "question_open": n})))
    return True


async def _heard_open(conv, steps) -> str:
    from conversation.manager.act import PSEUDO, _is_read
    if any(c.call_id not in PSEUDO and res.status != "refused" and not _is_read(conv, c) for c, res in steps) or any(
            isinstance(res.data, dict) and res.data.get("question_open") for _c, res in steps):
        return ""
    heard = getattr(getattr(conv, "route", None), "heard_open", None)
    if heard is None:
        return ""
    import asyncio
    try:
        return str(await asyncio.to_thread(heard, conv.account) or "")
    except Exception as e:  # noqa: BLE001 — unreadable: the reply goes as written, the question stays on its row
        _emit(conv, "command", None, command="question_open_unread", detail=repr(e)[:200])
        return ""


def _made_for_a_change(steps: list) -> bool:
    """In this run, a change that did not land, NO change that did, and a create that landed after it (by the receipts'
    `act_class`, never a name): what the run made is not the correction he asked for."""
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
#: how often an act's end state is read again while its reply waits for it (verify-after-act)
CONFIRM_EVERY_MS = 250


async def _unconfirmed(conv, r) -> bool:
    """Verify-after-act (V2-968): every act of this run whose receipt did not see its end state and whose end state
    can be read where it lives (`Tools.attest`) is read again until it holds or `confirm_wait_ms` passes; one that
    holds is a fact `met` from then on. True when one still does not — it is then a fact asked and not confirmed
    (`unverifiable`): the reply may not say it as done. An act with no end state to read, or one a later order of his
    moved, is not waited for. Never a word of the reply is read."""
    import asyncio
    attest = getattr(conv.tools, "attest", None)
    todo = [i for i, f in enumerate(r.facts) if f.get("effect") and (f.get("data") or {}).get("done") in UNSEEN]
    until, unseen = conv.clock.mono_ms() + conv.cfg.confirm_wait_ms, set()
    while attest is not None and todo:
        unseen = set()
        for i in todo:
            now = await asyncio.to_thread(attest, r.facts[i]["effect"])
            if now == "met":
                r.facts[i] = {**r.facts[i], "data": {**(r.facts[i].get("data") or {}), "done": "met"}}
            unseen |= {i} if now == "unmet" else set()
        todo = sorted(unseen)
        if not todo or conv.clock.mono_ms() >= until:
            break
        await conv.clock.sleep_until(min(until, conv.clock.mono_ms() + CONFIRM_EVERY_MS))
    for i in unseen:            # read and not seen: said as asked and not confirmed — «started» is worded as under way
        r.facts[i] = {**r.facts[i], "data": {**(r.facts[i].get("data") or {}), "done": "unverifiable"}}
    return bool(unseen)


async def _by_receipt(conv, r, batch: Batch, steps: list, now: int) -> bool:
    """The host's line of what the receipts say, never the model's words, when the words could say more than they do:
    a create is never said as a correction (CRIT-CT18) — the change did not land and a create did: what was made, and
    that the rest was not done —; and an act of this run whose end state does not hold after its wait (`_unconfirmed`,
    V2-968) is said as ordered, never as done. It bounds what is SAID; the objects are their doors'. No line in his
    language: the reply as is."""
    made = _made_for_a_change(steps)
    if not made and not await _unconfirmed(conv, r):
        return False
    line = await _acted(conv, r, r.facts, rest="not_done" if made else "")
    if not line:
        return False
    _emit(conv, "command", r, command="said_by_receipt", acted=len(r.facts), why="correction" if made else "unconfirmed")
    r.origin = RECEIPT
    if not _park(conv, r, batch, commands.Reply(line, complete=getattr(r, "reading", None)), line, _real(steps), now):
        await _publish(conv, r, batch, line, _real(steps))
    return True


def _asked_on_his_turn(conv, r, cmd, steps: list, reads: list, typed: bool) -> bool:
    """Silence only on «not his» (CRIT-CT6): a no_reply on a turn of his — voice or typed, read for or not — is asked
    ONCE (True); asked and silent again, it stands, counted apart. A barge that cut our line is his stop; half a thought
    with no read waits for its rest."""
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


async def _command(conv: "Conversation", r: "Running", batch: Batch, cmd, steps: list, *, last_try: bool) -> bool:
    """Carry out the model's order. False = repair (a claim did not match: the answer again without it; once more when
    the honest line was our last line, so it is never said twice in a row); True = the run is over."""
    now, r.facts = conv.clock.now_ms(), _landed(conv, steps, r.effects)   # r.facts: what a line of it asserts, re-read
    if (unsaid := _unsayable(cmd)) is not None:      # an answer he would not hear, or our protocol's words: never said
        _emit(conv, "command", r, command=unsaid[0])
        if not last_try:
            steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": unsaid[1]})))
            return False
        if not await _say_lost(conv, r, batch, steps, unsaid[0]):
            _silent(conv, r, unsaid[0], now)
        return True
    if isinstance(cmd, commands.Reply) and await _by_receipt(conv, r, batch, steps, now):
        return True
    if isinstance(cmd, commands.Reply) and cmd.later and not any(x.status == "ok" and isinstance(x.data, dict) and ("started" in x.data or x.data.get("done") in ("started", "met")) for _, x in steps):
        _emit(conv, "command", r, command="promise_unstarted")   # promised, neither done nor started (a landed act whose receipt says `started` or `met` is)
        if not last_try:
            steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": LATER})))
            return False
        await _fail(conv, r, "promise_unstarted")   # a promise twice is never closed as his answer
        return True
    if isinstance(cmd, commands.Reply) and not r.cut and not last_try and await _question_open(conv, r, steps): return False  # noqa: E701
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
        if _park(conv, r, batch, cmd, cmd.text, _real(steps), now):    # half a thought is not answered: it waits
            return True
        await _publish(conv, r, batch, cmd.text, _real(steps))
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
    if _owes_an_answer(conv, r, cmd, steps):
        return False
    reads = _reads(steps, conv)
    typed = _typed_only(r)
    if _asked_on_his_turn(conv, r, cmd, steps, reads, typed):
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
