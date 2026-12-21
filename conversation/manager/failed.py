"""A run that failed, and what he is told (§6.3): its batch accounted `failed`, its requests closed `recovered`, and the
host's own line in his language — said in place for typed entries, else owed (`Owed.owe`); never the failed model's
words. A run that ends with NOTHING of it out is never closed (INI-103-T2): its turn is pending (`pend`) — its batch
kept, his words left «not started» to the next run (`hold.UNSTARTED`), one honest line, and the pulse tries it again.
`say_lost`: what it did when an act landed. Split from `run.py` (modularity §8)."""
from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from conversation.manager import act, commands, ending, hold, say
from conversation.mouth import Device, choose
from conversation.ports import StaleEpoch
from conversation.types import EnvelopeKind

if TYPE_CHECKING:
    from conversation.inbox.mailbox import Batch
    from conversation.manager.loop import Conversation, Running


async def fail(conv: "Conversation", r: "Running", reason: str) -> None:
    """The run failed: its batch is accounted `failed` and its requests close `recovered`, with the line that says so,
    worded by the host in the person's language, never by the model that just failed. A batch of typed entries is
    answered with that line in place — the mouth's text half, the request's own answer. Otherwise (his voice, or no
    line) the person is owed it — a row of the ledger of what is owed (`Owed.owe`), said when the manager is free, or
    pushed, or shown. Nothing of it out: its turn is pending instead (`pend`) — but when none of his words reached us
    (`no_words`): there is no order to start, and the honest line asks for them (`say_again`)."""
    now = conv.clock.now_ms()
    if reason != "no_words" and r.requests and not in_book(conv, r.ctx):
        return pend(conv, r, reason)
    conv.inbox.account(list(r.batch_ids), "failed", now)            # accounted first: whatever the mouth does next
    said, screen, acts = False, say._barge_cut(conv, r), in_book(conv, r.ctx)    # what of it landed, from the book
    try:                                    # said BEFORE the close: whoever waits on the close finds the line there
        said = await _say_failed_safely(conv, r, screen_only=screen, acts=acts)
    finally:                                # …and closed whatever the mouth did, a cancel included
        closed = [req for req in r.requests if ending.close(conv, req, "recovered", "recovered", r, reason=reason)]
    if not said:                            # never silence: unsaid, it is owed — on the screen only when it cut us
        owe(conv, r, reason, closed, voice=not screen, acts=acts)
    ending._emit(conv, "ended", r, outcome="failed", reason=reason, said=said)


def pend(conv: "Conversation", r: "Running", reason: str) -> None:
    """A run that ended with nothing of it out: its turn is PENDING, never closed. Its batch stays out of the queue,
    unaccounted (a restart gives it back), its requests open with why and since when (`run.STALL`); his words go to the
    next run as not started (`hold.fell`); he hears ONE honest line on its first try; and the pulse (`run.revive`) —
    or his next entry — gives the batch back to run again."""
    from conversation.manager import run
    tries = run.stall(conv, r.requests, reason, tried=True)
    conv.pending[r.requests[0]] = {"envs": tuple(r.batch_ids), "reqs": tuple(r.requests)}
    r.pended = True
    hold.fell(conv, r)
    if tries <= 1 and conv.owed is not None:
        typed = all(e.kind is EnvelopeKind.USER_TEXT for e in r.ctx.batch.values() if e.is_user)
        conv.owed.owe(conv.account, f"conv:pending:{r.requests[0]}", "pending",
                      voice=not typed and not say._barge_cut(conv, r))     # typed: on his screen, never by voice
    ending._emit(conv, "command", r, command="pending", reason=reason, tries=tries)   # not ended: its batch runs again


async def lost(conv: "Conversation", r: "Running", reason: str) -> None:
    """A run that acted and whose model then went silent (`run.revive`): its batch accounted, and what landed said in
    place or owed — read from the book, never redone."""
    conv.inbox.account(list(r.batch_ids), "failed", conv.clock.now_ms())
    screen, acts = say._barge_cut(conv, r), in_book(conv, r.ctx)     # never «I lost that» over what landed
    said = await _say_failed_safely(conv, r, screen_only=screen, acts=acts)
    if not said:
        owe(conv, r, reason, voice=not screen, acts=acts)
    ending._emit(conv, "ended", r, outcome="failed", reason=reason, said=said)


def owe(conv: "Conversation", r: "Running", reason: str, requests=None, *, voice: bool = True, acts=()) -> None:
    """The line a failed or lost run owes him — what landed and what did not (the host words it from the receipts).
    `voice` False: a batch that cut our voice — its line never goes back to the voice."""
    if conv.owed is not None:
        more = {"acts": tuple(acts), "what": say._his_text(r)} if acts else {}
        if acts and r.promise_pending:
            more["rest"] = "partial"
        reqs = list(r.requests if requests is None else requests)
        for req in reqs[:1] if acts else reqs:      # what landed is ONE line for the end, keyed by its first request
            conv.owed.owe(conv.account, f"conv:failed:{req}", f"failed:{reason}", voice=voice, **more)


def _covered(facts, missed=False):
    """Only accepted acts can be owed. Filtering one out does not verify the entire request."""
    kept = [f for f in facts if (f.get("data") or {}).get("done") != "unmet"]
    return [dict(f, incomplete=True) for f in kept] if missed or len(kept) != len(facts) else kept


def landed_facts(r: "Running") -> list[dict]:
    return _covered([{k: v for k, v in f.items() if k in ("act", "args", "data", "incomplete")} for f in r.facts])


def in_book(conv: "Conversation", ctx) -> list[dict]:
    """What of a batch went out, read from the BOOK by its trigger — never a run's memory: the acts an automatic end
    tells (`act`, `args`, `data` with its `done`). An act refused, rejected, withdrawn or read back `unmet` is not one."""
    from conversation.gateway import authority as A
    first = A.trigger(ctx) if ctx is not None else None
    return by_key(conv, first.id if first is not None else None)


def by_key(conv: "Conversation", trigger: str | None) -> list[dict]:
    rows = conv.gw.done_for(trigger)
    return _covered([{"act": e["tool"], "args": dict(e["args"] or {}),
             "data": _receipt({k: e[k] for k in ("done", "why") if k in e}, unknown=e["state"] == "submission_unknown")}
            for e in rows if e["state"] in WENT], any(e.get("done") == "unmet" for e in rows))


#: the states of an effect that may have happened: accepted, or sent with no answer (never read as done: `status_of`)
WENT = ("provider_accepted", "submission_unknown")


def let_go(conv: "Conversation", r: "Running | None", key: str = "", *, requests=(), words: str = "") -> bool:
    """His stop let an order go (a stop the model ordered, his cancel of a run, a stop before a run started): ONE line on
    the screen, never by voice, naming what landed and that the rest was let go — or, with nothing landed, the order
    he dropped. Nothing landed and no order: nothing to name (a plain stop is silence). True when it named something."""
    if conv.owed is None:
        return False
    from conversation.manager import hold
    reqs = tuple(requests) or (r.requests if r is not None else ())
    orders = hold._orders(conv, None) if not key else {}
    key = key or next((k for q, k in orders.items() if q in reqs), "")
    acts = in_book(conv, r.ctx) if r is not None else by_key(conv, key)
    words = say._his_text(r) if r is not None else words
    if not acts and not key or not reqs:
        return False
    conv.owed.owe(conv.account, f"conv:stopped:{reqs[0]}", "stopped", voice=False, what=words, acts=tuple(acts),
                  rest="partial" if r and r.promise_pending else "let_go")
    return True


async def _say_failed_safely(conv: "Conversation", r: "Running", screen_only: bool = False, acts=()) -> bool:
    """`_say_failed`, and a mouth that raises is a line not said: it is owed instead, never an escape from the run."""
    try:
        return await _say_failed(conv, r, screen_only, acts)
    except (StaleEpoch, asyncio.CancelledError):
        raise
    except Exception as e:  # noqa: BLE001 — the mouth's failure is counted; the person is owed the line
        ending._emit(conv, "command", r, command="mouth_failed", error=type(e).__name__)
        return False


async def _say_failed(conv: "Conversation", r: "Running", screen_only: bool = False, acts=()) -> bool:
    """The failure line as the answer to a batch of typed entries: sealed and said on the text channel. False when the
    batch holds his voice, there is no line, or the publication is fenced. `screen_only`: the batch cut our voice (a
    stop may be what he said): its line goes on the screen, whatever the batch held, and never on the voice."""
    envs = tuple(r.ctx.batch.values())
    users = [e for e in envs if e.is_user]
    line = await say._acted(conv, r, list(acts)) if acts else ""
    if not line or not users or (not screen_only and any(e.kind is not EnvelopeKind.USER_TEXT for e in users)):
        return False
    from conversation.manager import hold
    if r.claimed and hold.floor_his(conv, r):       # it acted and was not restarted for his voice: its line is owed,
        return False                                # said once he is done — never in place over what he is saying
    if not conv.gw.seal_publication(r.ctx, [e.refs.intervention_id for e in users]):
        ending._emit(conv, "fenced", r)
        return False
    r.effect_open = True                            # sealed: its line is going out
    reply = choose(envs, conv.devices.get(r.ctx.endpoint or "", Device(r.ctx.endpoint)), text_gets_voice=False)
    channels = frozenset({"text"}) if screen_only else reply.channels
    await conv.speaker.say(run_id=r.run_id, request_id=r.ctx.request_id, text=line, channels=channels,
                           endpoint=r.ctx.endpoint, trace=r.trace, iv=users[0].refs.intervention_id, origin=ending.FAILURE)
    return True


async def say_lost(conv: "Conversation", r: "Running", batch: Batch, steps: list, why: str) -> bool:
    """Never silence, counted as `why` — a run that called past its last step (told to say what it did and what is still
    to do, `STEPS_DONE`) ends here too. Nothing landed: its turn is pending (`pend`), never «say it again». Something
    landed: the host's line of what its receipts say (`Words.acted`). False with no line."""
    acts = landed(conv, steps)
    if not acts and r.requests:
        ending._emit(conv, "command", r, command=why)
        pend(conv, r, why)
        return True
    line = await say._acted(conv, r, acts, rest="") if acts else ""
    if not line:
        return False
    ending._emit(conv, "command", r, command=why, **({"acted": len(acts)} if acts else {}))
    r.origin, r.lost = ending.FAILURE, why
    held = commands.Reply(line, complete=r.reading)    # it waits the grace the model's last reading gave the thought
    if not say._park(conv, r, batch, held, line, act._real(steps), conv.clock.now_ms()):
        await say._publish(conv, r, batch, line, act._real(steps))
    return True


def went(res) -> bool:
    """An act's receipt says it went out: not refused, not read back `unmet`, not the gateway's answer to a repeat."""
    data = res.data if isinstance(res.data, dict) else {}
    return res.status in ("ok", "unknown") and data.get("done") != "unmet" and not data.get("repeat")


def _receipt(raw, *, unknown: bool) -> dict:
    """Submission certainty bounds the verdict both live and when recovering from the book."""
    data = dict(raw) if isinstance(raw, dict) else {}
    if unknown:
        data["done"] = "unverifiable"
    elif data.get("started"):
        data.setdefault("done", "started")
    return data


def landed(conv: "Conversation", steps: list, effects: dict | None = None) -> list[dict]:
    """The acts of the run that went out — not a read, not refused, not read back `unmet`, not the gateway's answer to
    a repeat of one (`repeat`) — each as its call and what came back (`act`, `args`, `data`): what the host words.
    Given the run's reservations (`effects`), each also carries its own (`effect`): what the publish door re-reads."""
    calls = [(c, res) for c, res in steps if c.call_id not in act.PSEUDO and not act._is_read(conv, c)]
    return _covered([{"act": c.name, "args": dict(c.args or {}),
             "data": _receipt(res.data, unknown=res.status == "unknown"),
             **({"effect": effects[c.call_id]} if effects and c.call_id in effects else {})}
            for c, res in calls if went(res)], any(isinstance(r.data, dict) and r.data.get("done") == "unmet" for _, r in calls))


