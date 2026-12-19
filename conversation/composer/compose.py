"""The composer: a PURE function — (view of the state, batch) → the prompt (§5.4). No store, no clock, no I/O.

`view_from` reads one coherent snapshot of the `Store` into a `View` (the manager calls it once per run); `compose`
turns the view and the batch into `PromptParts`, read in the order of its layers: a `prefix` that is byte-identical
between runs (the cache), HIM (who he is, as the host's snapshot keeps it), the conversation, the tail (NOW · OPEN ·
the host's blocks) and the input. Every id appears once in tail + input. Only the tail and the input carry a relative
age: what a stable layer says of time is a clock time, so a line once sent never changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from conversation import envelopes as E
from conversation.composer import acts, blocks, timeline
from conversation.config import Config
from conversation.ledger.items import SETTLED_FOR_NOW, TRANSITIONS
from conversation.ports import Block, PromptParts
from conversation.types import ItemKind

ITEMS, INBOX, SAYS, IVS = "items", "inbox", "says", "interventions"
#: a line of ours whose sound is settled: what it was heard is known, and it may fold
SAID = "ended"
CONTENT = ("user.utterance", "user.text")
#: an entry of his that cut our reply and was answered with silence: in the window it is that FACT, never his words —
#: a «para, para» left there as a standing order silenced the questions after it
BARGE = "barge_in"
STOPPED_US = "[he stopped our reply]"
#: …and an entry closed by a STOP (reason `stopped`: his «para» the model answered with a stop, an order a stop dropped
#: while it waited, or one the model answered with a stop by mistake): its words stay, marked as already answered by
#: that stop — never a standing order a later run obeys again (2026-11-21: his «para, para» at 23:28 stopped a group
#: he asked for at 23:39), and never replaced by a «he stopped» that would erase an order of his and state a falsehood
STOPPED = "stopped"
STOPPED_THEN = "[answered then with a stop]"
#: a discard that is no lost voice of his: the tail of the voice that just closed, and our own voice heard back
#: discards that lost nothing of his: no voice at all, our own echo — and a stop, his control, never a sentence
NOT_LOST = frozenset({"no_voice", "echo"}) | {"stop"}


@dataclass(frozen=True)
class View:
    prefix: str
    now_ms: int
    items: tuple[dict, ...] = ()
    turns: tuple[dict, ...] = ()
    tz_offset_min: int = 0
    tz_name: str = ""
    lang: str = ""
    voice_endpoint: str | None = None
    memory: tuple[Block, ...] = field(default_factory=tuple)
    him: str = ""                                   # the HIM layer, resolved by the manager from its snapshot
    folded: tuple[dict, ...] = ()                   # TIMELINE's fold as the manager keeps it, and its point
    until_ms: int = 0
    ended: tuple[dict, ...] = ()                    # what ended today, by the host: a task of his
    acts: tuple[dict, ...] = ()                     # our acts as the book holds them (`effect` items), newest first
    lost: tuple[tuple[int, str, str], ...] = ()     # (when, intervention, why): his voices that brought nothing whole


#: the item states still in course: an OPEN item is one of these, read by state — never the ledger's history
OPEN_STATES = tuple(sorted({s for by_kind in TRANSITIONS.values() for s in by_kind} - SETTLED_FOR_NOW))


#: the interventions a run reads for a voice of his that was lost: the newest
LOST_ROWS = 48


def view_from(snapshot, *, prefix: str, now_ms: int, rows: int = 400, since_ms: int = 0, act_rows: int = 200,
              **kw) -> View:
    """Today's turns come from the person's entries and our lines — the inbox and the says — in the order they
    happened, each with its time and whether it is final; no table of turns keeps a second copy (the durable pair goes
    to the host's record). Every read is BOUNDED: the open items by state, and the newest `rows` of his entries (by
    their kind, since `since_ms`: the world's events in the same inbox never push them out) and of our lines — so a
    run costs what is in course and today, never the account's history."""
    items = tuple(r for _k, r in snapshot.scan(ITEMS, OPEN_STATES))
    inbox = [r for _k, r in snapshot.recent(INBOX, rows, CONTENT, since_ms)]
    theirs = [(r["accepted"], 0, {"role": "user", "channel": r["env"]["channel"],
                                  "text": STOPPED_US if r.get("reason") == BARGE else
                                  f"{STOPPED_THEN} «{r['env']['body']['text']}»" if r.get("reason") == STOPPED
                                  else r["env"]["body"]["text"],
                                  "heard_chars": None, "ref": r["env"]["body"]["intervention_id"], "at": r["accepted"]})
              for r in inbox if r["kind"] in CONTENT and r["state"] == "accounted"]
    ours = [(r["t_ms"], 1, {"role": "agent", "channel": "+".join(r["channels"]), "text": r["text"],
                            "heard_chars": r["heard_chars"], "ref": r["say_id"], "at": r["t_ms"],
                            "final": r.get("state") == SAID})
            for _k, r in snapshot.recent(SAYS, rows)]
    turns = tuple(t for _at, _o, t in sorted(theirs + ours, key=lambda x: (x[0], x[1])))
    lost = [(r["updated_ms"], iv, r.get("reason") or "no_words") for iv, r in snapshot.recent(IVS, LOST_ROWS)
            if r.get("phase") == "discarded" and r.get("reason") not in NOT_LOST]
    lost += [(r["env"]["sealed_ms"], r["env"]["body"]["intervention_id"], r["env"]["body"].get("reason") or "incomplete")
             for r in inbox if r["kind"] == "user.utterance" and r["env"]["body"].get("coverage") == "incomplete"
             and not (snapshot.get(IVS, r["env"]["body"]["intervention_id"]) or {}).get("reviewed")]
    acts = tuple(r for _k, r in snapshot.recent(ITEMS, act_rows, (str(ItemKind.EFFECT),), since_ms))
    return View(prefix=prefix, now_ms=now_ms, items=items, turns=turns, lost=tuple(sorted(lost)), acts=acts, **kw)


def ended(view: View, cfg: Config) -> list[dict]:
    """What ended, for TIMELINE: the host's lines (a task of his) and our acts drawn from their receipts since the
    fold point — never folded: an act older than the fold point leaves."""
    drawn = acts.lines(view.acts, view.until_ms, cfg.effects_max)
    return sorted(list(view.ended) + drawn, key=lambda e: e["at"])


def compose(view: View, batch: tuple[E.Envelope, ...], cfg: Config) -> PromptParts:
    state = [blocks.now_block(view.now_ms, view.tz_offset_min, view.tz_name, view.voice_endpoint,
                              view.lang),
             blocks.open_block(list(view.items), cfg.open_budget)]
    for m in view.memory:
        state.append(f"{m.title}\n{m.text}")
    if any(e.kind.value == "user.text" for e in batch):              # U44: a text after a voice of his that was lost
        here = {getattr(e.body, "intervention_id", None) for e in batch}          # an id once in state + input
        lost = [x for x in view.lost if view.now_ms - x[0] <= cfg.voice_lost_window_ms and x[1] not in here]
        if lost:
            state.append(blocks.lost_block(view.now_ms, lost))
    return PromptParts(prefix=view.prefix, state="\n\n".join(state),
                       conversation=timeline.layer(list(view.folded), view.until_ms, list(view.turns),
                                                   ended(view, cfg), view.now_ms, cfg, view.tz_offset_min),
                       input=blocks.input_block(batch, view.tz_offset_min), alerted=any(map(blocks.alerted, batch)),
                       him=f"{blocks.Title.HIM.value}\n{view.him}" if view.him else "")
