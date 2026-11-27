"""A run that failed, and what he is told (§6.3): its batch accounted `failed`, its requests closed `recovered`, and the
host's own line in his language — said in place for typed entries, else owed (`Owed.owe`); never the failed model's
words. `say_lost`: the line when a run ends with nothing to say — «I lost that», or what it did when an act landed. Split from `run.py` (modularity §8)."""
from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from conversation.manager import commands
from conversation.mouth import Device, choose
from conversation.ports import StaleEpoch
from conversation.types import EnvelopeKind

if TYPE_CHECKING:
    from conversation.inbox.mailbox import Batch
    from conversation.manager.loop import Conversation, Running


def _run():
    from conversation.manager import run
    return run


async def fail(conv: "Conversation", r: "Running", reason: str) -> None:
    """The run failed: its batch is accounted `failed` and its requests close `recovered`, with the line that says so,
    worded by the host in the person's language, never by the model that just failed. A batch of typed entries is
    answered with that line in place — the mouth's text half, the request's own answer. Otherwise (his voice, or no
    line) the person is owed it — a row of the ledger of what is owed (`Owed.owe`), said when the manager is free, or
    pushed, or shown."""
    now = conv.clock.now_ms()
    conv.inbox.account(list(r.batch_ids), "failed", now)            # accounted first: whatever the mouth does next
    said, screen = False, _run()._barge_cut(conv, r)    # a batch that cut our voice and fails says so on screen only
    try:                                    # said BEFORE the close: whoever waits on the close finds the line there
        said = await _say_failed_safely(conv, r, screen_only=screen)
    finally:                                # …and closed whatever the mouth did, a cancel included
        closed = [req for req in r.requests if _run().close(conv, req, "recovered", "recovered", r, reason=reason)]
    if not said:                            # never silence: unsaid, it is owed — on the screen only when it cut us
        owe(conv, r, reason, closed, voice=not screen)
    _run()._emit(conv, "ended", r, outcome="failed", reason=reason, said=said)


async def lost(conv: "Conversation", r: "Running", reason: str) -> None:
    """A run whose requests the liveness closed: its batch accounted, and the line said in place or owed."""
    conv.inbox.account(list(r.batch_ids), "failed", conv.clock.now_ms())
    screen = _run()._barge_cut(conv, r)
    said = await _say_failed_safely(conv, r, screen_only=screen)
    if not said:
        owe(conv, r, reason, voice=not screen)
    _run()._emit(conv, "ended", r, outcome="failed", reason=reason, said=said)


def owe(conv: "Conversation", r: "Running", reason: str, requests=None, *, voice: bool = True) -> None:
    if conv.owed is not None:
        for req in (r.requests if requests is None else requests):
            if voice:
                conv.owed.owe(conv.account, f"conv:failed:{req}", f"failed:{reason}")
            else:                               # a batch that cut our voice: its line never goes back to the voice
                conv.owed.owe(conv.account, f"conv:failed:{req}", f"failed:{reason}", voice=False)


async def _say_failed_safely(conv: "Conversation", r: "Running", screen_only: bool = False) -> bool:
    """`_say_failed`, and a mouth that raises is a line not said: it is owed instead, never an escape from the run."""
    try:
        return await _say_failed(conv, r, screen_only)
    except (StaleEpoch, asyncio.CancelledError):
        raise
    except Exception as e:  # noqa: BLE001 — the mouth's failure is counted; the person is owed the line
        _run()._emit(conv, "command", r, command="mouth_failed", error=type(e).__name__)
        return False


async def _say_failed(conv: "Conversation", r: "Running", screen_only: bool = False) -> bool:
    """The failure line as the answer to a batch of typed entries: sealed and said on the text channel. False when the
    batch holds his voice, there is no line, or the publication is fenced. `screen_only`: the batch cut our voice (a
    stop may be what he said): its line goes on the screen, whatever the batch held, and never on the voice."""
    envs = tuple(r.ctx.batch.values())
    users = [e for e in envs if e.is_user]
    line = _run()._line(conv, "mute_lines", r)
    if not line or not users or (not screen_only and any(e.kind is not EnvelopeKind.USER_TEXT for e in users)):
        return False
    from conversation.manager import hold
    if r.claimed and hold.floor_his(conv, r):       # it acted and was not restarted for his voice: its line is owed,
        return False                                # said once he is done — never in place over what he is saying
    if not conv.gw.seal_publication(r.ctx, [e.refs.intervention_id for e in users]):
        _run()._emit(conv, "fenced", r)
        return False
    r.effect_open = True                            # sealed: its line is going out
    reply = choose(envs, conv.devices.get(r.ctx.endpoint or "", Device(r.ctx.endpoint)), text_gets_voice=False)
    channels = frozenset({"text"}) if screen_only else reply.channels
    await conv.speaker.say(run_id=r.run_id, request_id=r.ctx.request_id, text=line, channels=channels,
                           endpoint=r.ctx.endpoint, trace=r.trace, iv=users[0].refs.intervention_id, origin=_run().FAILURE)
    return True


async def say_lost(conv: "Conversation", r: "Running", batch: Batch, steps: list, why: str) -> bool:
    """Never silence, counted as `why` — a run that called past its last step (told to say what it did and what is still
    to do, `STEPS_DONE`) ends here too. Nothing landed: the language's own «I lost that» line (`mute_lines`). Something
    landed: never «say it again» — the host's line of what its receipts say (`Words.acted`). False with no line."""
    acts = landed(conv, steps)
    line = await _acted(conv, r, acts) if acts else _run()._line(conv, "mute_lines", r)
    if not line:
        return False
    _run()._emit(conv, "command", r, command=why, **({"acted": len(acts)} if acts else {}))
    r.origin, r.lost = _run().FAILURE, why
    held = commands.Reply(line, complete=r.reading)    # it waits the grace the model's last reading gave the thought
    if not _run()._park(conv, r, batch, held, line, _run()._real(steps), conv.clock.now_ms()):
        await _run()._publish(conv, r, batch, line, _run()._real(steps))
    return True


def landed(conv: "Conversation", steps: list, effects: dict | None = None) -> list[dict]:
    """The acts of the run that went out — not a read, not refused, not read back `unmet`, not the gateway's answer to
    a repeat of one (`repeat`) — each as its call and what came back (`act`, `args`, `data`): what the host words.
    Given the run's reservations (`effects`), each also carries its own (`effect`): what the publish door re-reads."""
    def went(res) -> bool:
        data = res.data if isinstance(res.data, dict) else {}
        return res.status in ("ok", "unknown") and data.get("done") != "unmet" and not data.get("repeat")
    return [{"act": c.name, "args": dict(c.args or {}), "data": dict(res.data) if isinstance(res.data, dict) else {},
             **({"effect": effects[c.call_id]} if effects and c.call_id in effects else {})}
            for c, res in steps if c.call_id not in _run().PSEUDO and not _run()._is_read(conv, c) and went(res)]


async def _acted(conv: "Conversation", r: "Running", acts: list[dict]) -> str:
    """The host's line for what landed, in the language of his words; it may block (a model words it): in a thread."""
    acted = getattr(conv.words, "acted", None)
    return str(await asyncio.to_thread(acted, acts, _run()._his_text(r)) or "") if acted is not None else ""
