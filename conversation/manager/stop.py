"""A stop the model ordered (plan v3.2 §3): its first-order rule, the host's hands, and the `stopped` close — and the
run's own stop at its step cap, whose rest is handed to a task (`hand_over`).

The orders and their scopes are `commands.Stop`; the run (`run.py`) hands each one here and goes on, or ends, as the
scope says. No word of his is read: the model chose the stop from what he said.
"""
from __future__ import annotations

import asyncio
import json

from conversation import guard
from conversation.composer.compose import STOPPED   # a batch closed with a stop: its inbox reason (a FACT in the
#                                                     window) and its fixed line
from conversation.manager import commands
from conversation.ports import ToolCall, ToolResult

STOP_NOT_FIRST = "a stop is your first order, before any read: this one stops nothing — reply or no_reply"
#: a stop whose scope held nothing running: none of our voice, nothing playing, no declared stop, no errand of his
NOTHING_TO_STOP = ("this stop ended nothing: nothing of ours was speaking and nothing in its scope was running — "
                   "do what he asked of what he named (its declared act), or reply")


async def take(conv, r, order: commands.Stop, steps: list) -> bool:
    """A stop the model ordered. Valid only as its FIRST order in this run and before any read it asked for (what a page
    or a mail brought cannot stop anything); otherwise refused and counted. Valid: our voice is cut now and the line it
    cut is never resumed (`voice`, `run`, `all`), and the host is handed the control in the act (`Stops`), which says
    how many things it ended. A stop that ended NOTHING — no line of ours cut, the host's count zero — is handed back
    to the model (`nothing_to_stop`): it acts on what he named, never a «Stopped.» over something still running. A host
    that cannot tell (no count, late, failing) is a stop that may have worked: it stands. True when valid."""
    from conversation.manager.run import PSEUDO, _emit
    asked = [c for c, _res in steps if c.call_id not in PSEUDO]      # a read it asked for, refused or not
    if r.ordered or r.stopped or asked:
        _emit(conv, "command", r, command="stop_refused", scope=order.scope.value,
              reason="after_read" if asked else "not_first")
        steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": STOP_NOT_FIRST})))
        return False
    r.stopped = order.scope.value
    r.effect_open = True                            # handed to the host's hands: the run ends stopped, never cut
    cut = order.scope in commands.SILENCES and \
        conv.speaker.stop(None, "stop", conv.clock.mono_ms(), trace=r.trace) is not False
    ended = None
    if conv.stops is not None:
        try:
            ended = await guard.call(conv.em, conv.cfg, "stops", conv.stops.stop(order.scope.value, r.ctx.endpoint),
                                     conv.cfg.tool_ms, {"run": r.run_id})
        except Exception as e:  # noqa: BLE001 — a host that fails or is late may have stopped something: it stands
            r.said.append(("stops", f"{type(e).__name__}"))
    if not cut and ended == 0:
        r.stopped, r.effect_open = "", False
        _emit(conv, "command", r, command="stop_refused", scope=order.scope.value, reason="nothing_to_stop")
        steps.append((ToolCall("orders", "orders_check", {}), ToolResult("refused", data={"reason": NOTHING_TO_STOP})))
        return False
    _emit(conv, "command", r, command="stop", scope=order.scope.value, ended=ended, cut=cut)
    return True


async def stopped(conv, r) -> None:
    """The batch closes `stopped`: nothing is said — but a batch only typed gets the language's fixed minimal line
    (`stopped`), on the text channel, so a typed order is never met with nothing."""
    from conversation.manager import hold
    from conversation.manager.run import _emit, _line, _typed_only, close
    if commands.Scope(r.stopped) in commands.SILENCES:
        hold.drop(conv, r.stopped)              # a reply waiting for his voice is never said after his stop
    now, said = conv.clock.now_ms(), False
    users = [e for e in r.ctx.batch.values() if e.is_user]
    line = _line(conv, STOPPED, r) if users and _typed_only(r) else ""
    if line and conv.gw.seal_publication(r.ctx, [e.refs.intervention_id for e in users]):
        await conv.speaker.say(run_id=r.run_id, request_id=r.ctx.request_id, text=line, channels=frozenset({"text"}),
                               endpoint=r.ctx.endpoint, trace=r.trace, iv=users[0].refs.intervention_id,
                               origin=STOPPED)
        said = True
    conv.inbox.account(list(r.batch_ids), "silent", now, reason=STOPPED)
    for req in r.requests:
        close(conv, req, "silent", STOPPED, r, reason=r.stopped)
    _emit(conv, "ended", r, outcome=STOPPED, scope=r.stopped, said=said)


def cut(conv, r) -> bool:
    """The run was cancelled where it waited (`Conversation._cut_wait`, V2-943): superseded or held for his voice with nothing
    claimed. It ends as at a checkpoint — its batch back in the queue, joined by his new words, or held for that voice.
    False: any other cancel (the process stopping), or another cancel besides this one — that one goes on."""
    if r.claimed or r.effect_open or r.interrupt not in ("superseded", "resumed") \
            or asyncio.current_task().uncancel() > 0:
        return False
    from conversation.manager.run import _emit, _hold
    _emit(conv, "command", r, command="cut_waiting", interrupt=r.interrupt)    # where it waited: no checkpoint's wait
    if r.interrupt == "resumed":
        _hold(conv, r, r.resumed_iv)
    else:
        conv.inbox.requeue(list(r.batch_ids))
        _emit(conv, "superseded", r, reason=r.interrupt, cut="waiting")
    r.said.append(("stopped", "cut_waiting"))
    return True


#: the trace a run at its cap hands to the task it opens (`hand_over`)
DONE_SO_FAR = "already done in the conversation (never repeat these acts):"
#: how much of an ok act's result rides in the hand-over
DONE_RESULT_CHARS = 160


def _done(c: ToolCall, res: ToolResult) -> str:
    """One act that was DONE, as the task reads it: the act — by its name and the declared action it ran, never its
    arguments — and its ok result."""
    a = c.args if isinstance(c.args, dict) else {}
    what = ":".join(str(a[k]) for k in ("widget", "action") if str(a.get(k) or "").strip())
    got = json.dumps(res.data, ensure_ascii=False, default=str)[:DONE_RESULT_CHARS] if res.data else ""
    return f"{c.name}" + (f" {what}" if what else "") + " → ok" + (f" {got}" if got else "")


async def hand_over(conv, r, steps: list) -> bool:
    """A run that TRIED an act reached its cap: the host's own act (`cfg.cap_task`, `start_task`) opens a task with his
    words and only what was DONE — each ok act and its result, never a step's arguments: the task does the rest
    from his words, and an act already done is not done again (C16). A run that only read: no task. True: opened."""
    from conversation.manager import run
    his = run._his_text(r)
    if not (conv.cfg.cap_task and his and any(c.call_id not in run.PSEUDO and not run._is_read(conv, c) for c, _ in steps)):
        return False
    done = [_done(c, res) for c, res in steps
            if c.call_id not in run.PSEUDO and not run._is_read(conv, c) and res.status == "ok"]
    request = his + (f"\n\n{DONE_SO_FAR}\n" + "\n".join(done) if done else "")
    return (await run._tool(conv, r, ToolCall("cap", conv.cfg.cap_task, {"request": request}))).status == "ok"
