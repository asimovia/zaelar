"""One writer per account under a store lease. One run at a time, from idle to running to speaking.
Hear, give and ack accept input. Pump handles available work. The independent sweep expires waits.
Stop, onset and acknowledgements never wait for the run. At its next checkpoint a new entry can
replace the run (never its request), queue a follow-up, cancel or silence it. Entry acceptance
and opening its request share a transaction so the liveness clock starts immediately.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Callable

from conversation import envelopes as E
from conversation.config import Config
from conversation.ear import Ear
from conversation.ear import signals as S
from conversation.gateway import dispatch
from conversation.gateway.authority import RunCtx
from conversation.gateway import seal as SEAL
from conversation.gateway.outbox import PERSON_SPEAKING, Gateway
from conversation.inbox import Inbox
from conversation.ledger import Book
from conversation.ledger.book import BookTx
from conversation import guard
from conversation.manager import ending, failed, focus, hold, policy, run, say
from conversation.manager import record as records
from conversation.mouth import Device, SayEnded, SayStarted, Speaker
from conversation.ports import (ACT_CLASS, GO, READ, Clock, Events, Memory, Model, Mouth, Owed, Prefs, Record, Route, StaleEpoch, Stops, Store, Tasks,
                                Telemetry, Tools, Words)
from conversation.telemetry import Emitter
from conversation.types import Channel, ControlOp, Coverage, EnvelopeKind, Ids, ItemKind, MgrState, Op
ID_PREFIXES = {"r_": "legacy: a request, from its entry id"}  # its ids' kinds (runtime_ids)

REQUESTS = (EnvelopeKind.USER_UTTERANCE, EnvelopeKind.USER_TEXT)


@dataclass
class Running:
    run_id: str
    batch_ids: tuple[str, ...]
    requests: tuple[str, ...]
    ctx: RunCtx
    batch_seq: int = 0
    claimed: bool = False
    interrupt: str | None = None          # superseded · cancelled · stalled · revive (the pulse gave its batch back)
    actions_held: str | None = None       # why its acts are held (`outbox.PERSON_SPEAKING` · `ASKED_WHICH`), or not
    entries: tuple = ()                   # (close, device) of the person's entries in the batch
    publish_at: int | None = None         # not before: the grace of its voice entries (`ending._grace`)
    parked: tuple | None = None           # (text, steps, batch, reason): an order waiting for its grace (text None: silent)
    resumed_iv: str | None = None         # the resumed voice that stopped this run
    trace: str = ""                       # the root of its first request: every event of the run carries it
    said: list = field(default_factory=list)
    offer_review: bool = False
    refused: list = field(default_factory=list)   # values of claims this run refused: they cannot return as derived
    restates: int = 0                     # repair rounds that asked for the answer again without the refused figures
    restated_again: bool = False          # the extra round taken because the honest line was our last line
    figures_round: bool = False           # the one round a figure with no source was given to be read
    origin: str = "reply"                 # where the line it publishes comes from (`says.origin`)
    cut: bool = False                     # an alerted thought the model did not find whole stays unsealed
    reading: bool | None = None           # the model's last reading of his thought (`complete`), for any line it parks
    acts_refused: list = field(default_factory=list)   # acts the gateway refused in this run, by name
    asked_to_say: bool = False            # a no_reply after a refused act was asked once to say it
    asked_after_reads: bool = False       # a no_reply after reads for his words was asked once for a reply
    asked_for_order: bool = False         # a step with no order (text, or one unreadable) was asked once for it
    lost: str = ""                        # why the line it says is «I lost that» (`_say_lost`): its close says so
    model: tuple = ("", "")               # (model, provider) of its last answer from the model: a relay is visible
    read_capped: str = ""                 # the read budget it spent (`reads_capped`, `read_time_capped`): no more reads
    requeued: bool = False                # its batch went back to the queue (fenced): its requests stay open
    stages: dict = field(default_factory=dict)    # where its time went, ms: queue, model, tools, grace, publish
    ordered: bool = False                 # the model replied in this run: a stop after it is refused (a no_reply the
                                          # manager pushed back on is no order — the next round may still stop)
    waits_voice: bool = False             # its ready reply waits for his voice to close (R3, `hold.py`)
    voice_parked_at: int = 0              # when that reply was ready
    judged_not_his: bool = False          # the model closed this run's entries as not his (a `no_reply` with `not_his`)
    before: tuple = ()                    # his words of the runs it absorbed (R3): what its reply answers too
    unstarted: tuple = ()                 # his words of a run that ended with no act, read in its prompt (`hold.earlier`)
    heard_ms: int = 0                     # when the model last gave it an event (or it started): what the pulse's
                                          # revival measures — silence, never age (`run.revive`)
    model_id: str = ""                    # who it calls now: the titular, or its stand-in (`ports.RELAY`)
    pended: bool = False                  # it ended with nothing done and its turn is pending (`failed.pend`)
    stopped: str = ""                     # the scope of the stop the model ordered first, if it did
    nothing_to_stop: bool = False         # a stop of this run ended nothing and was handed back, once
    door_line: str = ""                   # the line an act's own door answered (`ToolSpec.says`): said as is, run over
    door_gen: str = ""
    door_asks: str = ""                   # …when that line is a question of his yes: its row's `ask_id`, said with it
    effects: dict = field(default_factory=dict)   # call_id → the reservation of the act it claimed (`Claimed.effect_id`)
    promise_pending: int = 0             # first repair step after the promise check, zero when none
    relieved: set[str] = field(default_factory=set)  # superseded effects stay superseded through repair and publication
    facts: list = field(default_factory=list)     # what its reply asserts: the acts that landed, each with its reservation
    inherited: list = field(default_factory=list)   # (call, result) run before the model — a shortcut's act: it reads it
    cover: object = None                  # the host's cover line being chosen as the run starts (voice batches only)
    covered: bool = False                 # its cover line was said, or its moment passed: once per run
    cover_said: bool = False              # …and it SOUNDED in this run
    handed: int = 0                       # acts of this run that only handed his words on (`says: cover`)
    sounding: bool = False                # its last act started what he hears (`says: sound`): its reply is written
    arrived: tuple = ()                   # the keys of the lines owed that its state showed (ARRIVED): said by its reply
    composed: dict = field(default_factory=dict)   # its `composed` event: tokens per layer, calls, what was cached
    known: dict = field(default_factory=dict)      # what the engine put in the prompt from its stores: {HIM, TIMELINE}
    unclaimed: int = 0                    # figures in its last order's text with no claim declared
    effect_open: bool = False             # an effect in flight (an act submitted, his words at a door, a publication
                                          # sealed, a stop handed over): the run is never cut while it waits on one


class Conversation:
    def __init__(self, *, account: str, owner: str, model: Model, tools: Tools, store: Store, memory: Memory | None,
                 clock: Clock, mouth: Mouth, telemetry: Telemetry, config: Config | None = None, prefix: str = "",
                 ids: Ids | None = None, owed: Owed | None = None, tasks: Tasks | None = None,
                 prefs: Prefs | None = None, record: Record | None = None, words: Words | None = None,
                 figures: Callable[[str], tuple] | None = None, ear_guard: Callable[[str, str], str | None] | None = None,
                 stops: Stops | None = None, foreign_voice: Callable[[str, int], bool] | None = None,
                 route: Route | None = None, events: Events | None = None) -> None:
        self.account, self.cfg, self.prefix = account, config or Config(), prefix
        self.prefs: Prefs = prefs or (lambda _key, default: default)
        self.record, self.words = record, words
        #: the host's reader of figures in a text: (numbers, percents) — his own figures as evidence; None: not read
        self.figures = figures
        self.model, self.tools, self.memory, self.clock, self.owed, self.tasks = model, tools, memory, clock, owed, tasks
        self.stops = stops                  # the host's hands for a stop the model ordered (`Stops`); None: voice only
        self.waiting: Running | None = None  # the run whose ready reply waits for his voice to close (R3)
        self.unstarted: tuple = ()           # his words of the last run that ended with no act: the next run starts them
        #: turns left pending (`failed.pend`): their batch, dequeued and unaccounted, by its first request — `{req: {
        #: envs, reqs}}`. The pulse (`run.revive`) or his next entry gives it back to the queue; a restart does too
        self.pending: dict = {}
        self.focus: dict = {}               # FOCUS read while he speaks, per device: {iv, query, task} (`focus.early`)
        self.focus_late = None              # …and a whole read that came after its turn: the next turn's (`focus.take`)
        #: the host's reading of an open voice, `(device, onset_ms) -> bool`: True when it judged that voice another
        #: person's — that voice then never holds our line. None: every open voice holds it
        self.foreign_voice = foreign_voice
        self.route = route                  # the host's doors for his words to what is open (`Route`); None: none
        self.events = events                # the host's door for an event of the world (`Events`, R-2); None: refused
        self.lease = store.acquire(account, owner)
        self.em = Emitter(telemetry, clock, account, epoch=lambda: self.lease.epoch)
        self.store = guard.TimedStore(store, self.em, self.cfg)
        # ids unique across processes on one store: the epoch of the lease names this process's id space
        self.ids = ids or Ids("" if self.lease.epoch == 1 else f"{self.lease.epoch}x")
        lease = lambda: self.lease  # noqa: E731
        self.ear = Ear(account, self.cfg, self.em, self.ids)
        self.ear.guard = ear_guard
        # the controls this manager has a handler for; any other is refused when accepted
        handles = frozenset({ControlOp.STOP} | ({ControlOp.CANCEL_TASK} if tasks is not None else set()))
        self.inbox = Inbox(self.store, lease, account, self.cfg, self.em, self.ids, handles=handles)
        self.book = Book(self.store, lease, account, self.em, clock)
        self.gw = Gateway(self.book, account, self.cfg, self.em, clock, self.ids,
                          lambda: {t.name: t for t in tools.catalog()}, getattr(tools, "expiry_class", None))
        self.speaker = Speaker(self.store, lease, mouth, self.em, clock, self.ids, on_owed=self._owed_ended, on_ended=self._line_ended, config=self.cfg)
        self.devices: dict[str, Device] = {}
        self.state = MgrState.IDLE
        self.current: Running | None = None
        #: the task of the run in course: a run of his words with nothing claimed is cancelled while it waits (`_cut_wait`)
        self._run_task: asyncio.Task | None = None
        self.speaking_on: set[str] = set()
        self._heard: set[str] = set()           # open voices whose first word is written down (`voice_heard`)
        self._onsets: dict[str, S.Onset] = {}   # voices that rose and brought no word yet: they hold and cut nothing
        self.dirty = False                  # something was accepted since the last pump (a driver may pump only then)
        self._resume: dict | None = None    # a cut line to resume, unless an entry with words comes first
        self._swept_at = -1 << 62
        self.recover()

    # ── a new owner of the account ──────────────────────────────────────────────────────────────────────────────

    def recover(self) -> None:
        """What a dead process left behind: its dequeued batch back to the queue, an effect left `submitting` to
        `submission_unknown` (never resent), and a voice it was hearing — open under its epoch — ended incomplete
        (reason `restart`, with its event): no voice is left open for a text to wait behind, and the sentence the
        person was saying is not lost in silence — its words died with that process, so it is never an item for the
        model (an entry with no words is not one): he is OWED the language's «I lost that», through the one ledger."""
        now = self.clock.now_ms()
        self.inbox.recover(now)
        dispatch.recover(self.gw)
        for iv, voice in self.inbox.open_voices(self.lease.epoch):
            self._restarted(iv, voice, now)
        records.hand_over(self)                         # a pair owed before the crash goes now

    def _restarted(self, iv: str, voice: dict, now: int) -> None:
        endpoint = voice.get("endpoint")
        if voice.get("successor") and not voice.get("heard"):   # born at a close and never a word: no voice was lost
            self.em.emit("conv_ear", "discarded", owner="ear", cause={"kind": "restart"},
                         refs={"iv": iv, "endpoint": endpoint, "channel": "voice"}, text="", reason="restart_no_words")
            self.inbox.voice_done(iv, now)
            return
        self.em.emit("conv_ear", "incomplete", owner="ear", cause={"kind": "restart"},
                     refs={"iv": iv, "endpoint": endpoint, "channel": "voice"}, text="", reason="restart")
        self.give(E.make(EnvelopeKind.USER_UTTERANCE,
                         E.UtteranceBody(iv, "", coverage=Coverage.INCOMPLETE, reason="restart"),
                         producer=f"ear:{endpoint}", producer_id=f"{iv}:{Coverage.INCOMPLETE}", account=self.account,
                         onset_ms=voice.get("onset", now), sealed_ms=now, channel=Channel.VOICE, endpoint=endpoint,
                         refs=E.Refs(intervention_id=iv)))
        if self.owed is not None:
            self.owed.owe(self.account, f"conv:failed:r_{iv}", "failed:restart")

    # ── in ──────────────────────────────────────────────────────────────────────────────────────────────────────

    def hear(self, sig: S.Signal) -> None:
        for out in self.ear.feed(sig):
            if isinstance(out, S.Onset):
                self._onset(out)
            elif isinstance(out, S.VoiceDiscarded):
                self._discarded(out)
            else:
                self.give(out)
        if isinstance(sig, S.WordSpan) and sig.words:  # after the ear placed them: in the voice they belong to
            self._first_word(sig.stream)
        if isinstance(sig, S.EotHint) and sig.kind == "eager":
            focus.early(self, sig.stream)               # his voice about to end: FOCUS starts reading, lexically

    def _first_word(self, endpoint: str) -> None:
        """The first word of an open voice is written down once: a restart tells a lost sentence from no voice. Only
        cut a turn (INI-080 change 2): the voice begins to cut here, never at its rise."""
        for iv, _onset, ep in self.ear.open_interventions():
            if ep == endpoint and iv not in self._heard:
                self._heard.add(iv)
                if (o := self._onsets.pop(iv, None)) is not None:
                    self._voice_began(o)
                self.inbox.voice_heard(iv)

    def _discarded(self, d: S.VoiceDiscarded) -> None:
        """An open voice ended with nothing to answer: noted once, nothing waits behind it, it speaks no more."""
        with self.store.tx(self.lease) as tx:
            SEAL.note(tx, d.intervention_id, "discarded", d.t_ms, d.reason)
        self._onsets.pop(d.intervention_id, None)
        self.inbox.voice_done(d.intervention_id, self.clock.now_ms())
        self._voice_done(d.endpoint)
        focus.drop(self, d.endpoint)                    # what was read early for it: not his
        if d.reason != "stop" and Op.RESUME_LINE in policy.decide(d, self.state):   # a barge-in with no word: our
                                                                                     # line goes on — never his stop
            line = self.speaker.cut_line(d.endpoint, self.clock.now_ms(), self.cfg.resume_cut_within_ms)
            self._resume = line if line and not self.inbox.words_since(line["ended_ms"]) else None

    def give(self, env: E.Envelope) -> None:
        now = self.clock.now_ms()
        pending: list = []
        adm = self.inbox.accept(env, now, admit=lambda tx, e: self._admit(tx, e, now, pending),
                                trace=self._stops(env))
        self.dirty = True
        self.book.say(pending)
        if adm.envelope is None or adm.disposition == "unhandled":   # a duplicate, refused, or no handler here
            return
        env = adm.envelope
        if env.kind in REQUESTS:
            hold.his(self)                              # his words accepted: a waiting reply dies, its batch rejoins
        elif env.kind is EnvelopeKind.USER_CONTROL and env.body.op is ControlOp.STOP:
            hold.drop(self, "stop")                     # the button's stop: the reply that waits is never said
        self._voice_state(env)
        ops = policy.decide(env, self._column_state(), claimed=bool(self.current and self.current.claimed))
        self._apply(env, ops)
        hold.drop_parked(self)

    def _column_state(self) -> MgrState:
        """A batch that waits — held for his voice, or in the collect window — is a run that has not started: for the
        table it is running with no effect, so a stop cancels it like a run in course."""
        if self.state is MgrState.IDLE and self.inbox.pending():
            return MgrState.RUNNING
        return self.state

    def _stops(self, env: E.Envelope) -> str | None:
        """A stop joins the flow it stops: the run in course, else the line being said; anything else its own."""
        if env.kind is not EnvelopeKind.USER_CONTROL or env.body.op is not ControlOp.STOP:
            return None
        if self.current is not None:
            return self.current.trace
        line = self.speaker.live_line()
        return line["trace"] if line else None

    def _admit(self, tx, env: E.Envelope, now: int, pending: list) -> None:
        """Inside the acceptance's transaction, after the dedupe: how the intervention ended (noted once) and the
        person's request, opened with it."""
        k, b = env.kind, env.body
        if k is EnvelopeKind.EVENT:                 # an event opens its own request: counted and closed exactly once
            from conversation.manager.events import request_of
            BookTx(tx, now, pending).open(ItemKind.REQUEST, request_of(env), data={
                "req": request_of(env), "event": b.event_id, "origin": b.origin, "sealed_ms": env.sealed_ms},
                cause={"kind": "envelope", "ref": env.id})
            return
        if k not in REQUESTS:
            return
        whole = k is EnvelopeKind.USER_TEXT or b.coverage is Coverage.FULL
        SEAL.note(tx, b.intervention_id, "closed" if whole else "incomplete", now)
        if b.intervention_id:
            req = f"r_{b.intervention_id}"
            book = BookTx(tx, now, pending)
            book.open(ItemKind.REQUEST, req, data={"req": req, "iv": b.intervention_id, "sealed_ms": env.sealed_ms},
                      cause={"kind": "envelope", "ref": env.id})
            book.attach(req, env.id, decided_by="id", cause={"kind": "envelope", "ref": env.id})

    def _voice_state(self, env: E.Envelope) -> None:
        if env.kind is EnvelopeKind.USER_UTTERANCE and env.endpoint:
            self._onsets.pop(getattr(env.body, "intervention_id", None), None)   # a voice that ended decides nothing
            self._voice_done(env.endpoint)          # the voice ended — whole, or incomplete

    def _onset(self, o: S.Onset) -> None:
        """The person starts speaking: the batch, the acts and the reply waiting for its grace hold behind that voice
        (we never speak over him), but nothing is CUT: a rise with no word (a breath, the room, the tail of the piece
        that closed) stops no run. Cutting our voice is the voice's local rule; the run's cut waits for his first word."""
        self._onsets[o.intervention_id] = o
        self.speaking_on.add(o.endpoint)
        for op in policy.decide(o, self.state, claimed=bool(self.current and self.current.claimed)):
            if op is Op.WAIT_BEHIND_VOICE:
                self.inbox.voice_open(o.intervention_id, o.t_ms, o.endpoint, o.successor)
            elif op is Op.ACTIONS_WAIT and self.current is not None and not self.current.actions_held:
                self.current.actions_held = PERSON_SPEAKING   # an act asked for while they speak is refused with that reason
        hold.drop_parked(self)                           # a reply waiting for its grace is held the same way

    def _voice_began(self, o: S.Onset) -> None:
        """His voice brought its first word: only now may it cut the run it can (its batch waits for that voice)."""
        for op in policy.decide(o, self.state, claimed=bool(self.current and self.current.claimed)):
            if (op is Op.HOLD_FOR_VOICE and self.current is not None
                    and say.resumed(self, self.current, o.intervention_id, o.endpoint, o.t_ms)):
                self.current.interrupt = "resumed"      # stop it at its next checkpoint; its batch waits for that voice
                self.current.resumed_iv = o.intervention_id
                self._cut_wait()

    def _cut_wait(self) -> None:
        """A run of HIS words that claimed nothing, superseded or held for his resumed voice, is cancelled where it
        waits — the model, a read, the memory: all of them idempotent —, never at its next checkpoint, which a slow read
        put seconds away. Its batch goes back and joins his new words (`run_batch`). Never a run with an effect claimed
        (an act reserved, his words handed to a door, a publication sealed), never a reply waiting for its grace, never
        an event's run (it has no `current`), and never our voice: what sounds goes on. `effect_open` covers the act in
        flight; once it went out the run is `claimed` (sealed) and the policy's RUN_EFFECT column rules: his new words
        follow it, and the one gate (`hold.floor_his`) keeps its line from going out past them or over his voice."""
        r, t = self.current, self._run_task
        if r is None:                       # an event's run has no `current`: it is never cut
            return
        if r.claimed or r.effect_open or r.parked is not None or r.interrupt not in ("superseded", "resumed", "revive"):
            return
        if t is not None and not t.done() and t is not asyncio.current_task() and not t.cancelling():
            t.cancel()                      # once: his words may come as several entries

    def _voice_done(self, endpoint: str) -> None:
        if endpoint in self.speaking_on:
            self.speaking_on.discard(endpoint)
        if self.current is not None and not self.speaking_on and self.current.actions_held == PERSON_SPEAKING:
            self.current.actions_held = None            # only its own hold: a question to him waits for his words

    def _apply(self, env: E.Envelope, ops: tuple[Op, ...]) -> None:
        for op in ops:
            if op is Op.SILENCE:
                self.speaker.stop(None, "new_input" if env.kind is not EnvelopeKind.USER_CONTROL else "stop",
                                  self.clock.mono_ms(),
                                  trace=self.current.trace if self.current else (env.refs.intervention_id or env.id))
                if self.state is MgrState.SPEAKING:   # our voice is stopped: we are not speaking, ack or no ack
                    self.state = MgrState.IDLE
            elif op is Op.SUPERSEDE:
                if self.current is not None and not self.current.claimed and self.current.interrupt != "resumed":
                    self.current.interrupt = "superseded"   # already held for this voice: the hold carries it
                self._cut_wait()
            elif op is Op.CANCEL_RUN and self.current is not None:
                self.current.interrupt = "cancelled"
                hold.drop(self, "cancelled")            # a reply waiting for his voice goes with the run
            elif op is Op.CANCEL_RUN:                   # the run had not started: what waits for it is dropped
                hold.drop(self, "cancelled")
                rows = self.inbox.drop_pending(self.clock.now_ms())
                reqs = [f"r_{iv}" for row in rows if (iv := row["env"]["refs"].get("intervention_id"))]
                failed.let_go(self, None, requests=reqs, words=" ".join(   # an order it dropped is named on screen
                    str(row["env"]["body"].get("text") or "") for row in rows).strip())
                for req in reqs:
                    ending.close(self, req, "silent", "silent", reason="stopped")
            elif op is Op.BY_ID:
                self._by_id(env)
            # RUN, FOLLOW_UP: the queue keeps it; the next pump with the manager free runs it.
        if env.kind is EnvelopeKind.USER_CONTROL and env.body.op is ControlOp.STOP:
            self.inbox.applied(env.id, self.clock.now_ms())

    def _by_id(self, env: E.Envelope) -> None:
        """A control by id. Only those with a handler reach here (the inbox refused the rest when it accepted them):
        in F1, cancelling one of the host's tasks. Cancelling a task is never a stop and never a run's cancel."""
        if env.body.op is ControlOp.CANCEL_TASK and self.tasks is not None:
            guard.sync(self.em, self.cfg, "tasks", lambda: self.tasks.cancel(self.account, env.body.task_id or ""))
            self.inbox.applied(env.id, self.clock.now_ms())

    def ack(self, sig: SayStarted | SayEnded) -> None:
        self.speaker.ack(sig)

    @property
    def pumpable(self) -> bool:
        """Nothing executing: free, or the run in course is only a reply waiting for its grace. A driver pumps then."""
        free = self.state is MgrState.IDLE and self.current is None
        return free or (self.current is not None and self.current.parked is not None)

    def _line_ended(self, say_id: str) -> None:
        """A line ended — played, cut, or unknown past its deadline: we are not speaking any more, and the pair it
        answers goes to the record with what sounded of it."""
        row = self.store.view(self.account).get("says", say_id) or {}
        if self.state is MgrState.SPEAKING and row.get("origin") != ending.COVER:   # a cover's end is not the answer's
            self.state = MgrState.IDLE
        records.heard(self, say_id)

    def device(self, endpoint: str, **state) -> None:
        self.devices[endpoint] = Device(endpoint, **state)

    # ── the clock's turn ────────────────────────────────────────────────────────────────────────────────────────

    def sweep(self, now: int | None = None) -> None:
        now = self.clock.now_ms() if now is None else now
        self.hear(S.Tick(now))                          # the ear lives on the sweep's time too, not only on signals
        self.inbox.sweep(now)
        for say_id in self.speaker.overdue(now):        # a line nobody acknowledged ended «unknown»
            self.ack(SayEnded(say_id, "unknown", None, now, None, "unknown"))
        self._sweep_effects(now)                        # a reservation never stays in OPEN for ever
        records.hand_over(self)

    def revive(self, now: int | None = None) -> None:
        """The pulse's turn (`nucleo/pulse`, INI-103-T2): a run silent too long, or a turn left pending, is given back to
        the queue and runs again (`run.revive`). It never closes a request, and never touches what waits for him."""
        run.revive(self, self.clock.now_ms() if now is None else now)

    def _sweep_effects(self, now: int) -> None:
        """`claimed` with no run alive → withdrawn; an unknown settled by its door's receipt; one past
        `effect_unknown_ms` → unresolved, out of OPEN. Except for reads and navigation, he is owed ONE line on whether it went
        through (`Owed.owe`, reason `unknown`, the act named) — never resent, never said not done."""
        live = {r.run_id for r in (self.current, self.waiting) if r is not None}
        receipt = getattr(self.tools, "receipt", None)
        for row in dispatch.sweep(self.gw, self.store.view(self.account), live_runs=live, now_ms=now,
                                  unknown_ms=self.cfg.effect_unknown_ms, receipt=receipt):
            d = row.get("data") or {}
            if self.owed is not None and d.get(ACT_CLASS) not in (GO, READ):
                from conversation.composer.blocks import act_label
                self.owed.owe(self.account, f"conv:unknown:{row['id']}", "unknown",
                              what=act_label(d.get("args") or {}) or str(d.get("tool") or ""))

    async def keep_time(self, every_ms: int = 250) -> None:
        """The sweep on its own timer, for the adapter to run beside the loop: a hung run cannot stop it. With
        the manager free it also starts a pump — never awaited here, so a run it starts cannot stop the timer — and what
        became ready with nobody speaking (a line owed, a batch whose hold expired) does not wait for the next entry."""
        import asyncio
        pumping = None
        while True:
            await self.clock.sleep_until(self.clock.mono_ms() + every_ms)
            self.sweep()
            if self.pumpable and (pumping is None or pumping.done()):
                pumping = asyncio.ensure_future(self.pump())

    # ── run what is ready ───────────────────────────────────────────────────────────────────────────────────────

    async def pump(self) -> int:
        """Run every ready batch, one at a time; returns how many runs ran."""
        runs, self.dirty = 0, False
        while True:
            now = self.clock.now_ms()
            hold.drop_parked(self)
            await hold.publish_waiting(self)            # a reply that waited for his voice to close (R3)
            published = await hold.publish_parked(self)  # a reply whose grace is over goes out before anything is judged
            if now - self._swept_at >= 100:      # the clock's turn is about time: once per 100 ms is every time
                self._swept_at = now
                self.sweep(now)
            hold.drop_parked(self)
            if not published:                    # a reply waiting for its grace: nothing else runs meanwhile
                return runs
            if self.state is not MgrState.IDLE:
                return runs
            if self.pending and self.inbox.pending():   # any entry of his revives a pending turn: they run together
                run.give_back(self, "entry")
            batch = self.inbox.next_batch(self.clock.now_ms())
            if batch is not None or self.inbox.pending():
                self._resume = None                     # an entry with words came first: it is answered instead
            if batch is None:
                if self._resume is not None and not self.speaking_on and hold.open_on(self, None) is None:
                    row, self._resume = self._resume, None
                    self.state = MgrState.SPEAKING
                    if await self.speaker.resume(row) is None and self.state is MgrState.SPEAKING:
                        self.state = MgrState.IDLE
                    return runs
                await self._say_owed()
                return runs
            self._run_task = asyncio.ensure_future(run.run_batch(self, batch))   # its own task: cancelling it is not
            try:                                                                # cancelling the pump
                if await self._run_task == "retry":
                    return runs + 1  # yield to the next beat instead of spinning on a failed store
            finally:
                self._run_task = None
            runs += 1

    async def _say_owed(self) -> None:
        """Free, nobody speaking, no entry waiting: say the next line owed, as it is — no model — and only by voice (it
        is already on the wall). Only `pump` calls it, and only when free: the row OWED of the table, whose other cells
        leave the line in its ledger. With no device that can speak, it goes back to its ledger for its other ways."""
        if self.owed is None or self.speaking_on:
            return
        device = next((d for d in self.devices.values() if d.voice_live and d.speaker_open and not d.blocked), None)
        if device is not None and hold.open_on(self, device.endpoint) is not None:
            return                                      # never over his open voice (R3): the line keeps waiting
        line = self.owed.next(self.account)
        if line is None:
            return
        if device is None:
            self.owed.release(line.key)
            return
        self.state = MgrState.SPEAKING
        try:
            await self.speaker.say(run_id=f"owed:{line.key}", request_id=line.key, text=line.text,
                                   channels=frozenset({"voice"}), endpoint=device.endpoint, notice_key=line.key,
                                   trace=line.task_id or line.key, asks=getattr(line, "asks", ""))
        except (StaleEpoch, asyncio.CancelledError):
            raise
        except Exception as e:  # noqa: BLE001 — a mouth that raises never keeps the line: back to its ledger
            self.state = MgrState.IDLE
            self.owed.release(line.key)
            self.em.emit("conv_mouth", "ended", owner="mouth", cause={"kind": "error", "ref": type(e).__name__},
                         refs={"say": "", "run": f"owed:{line.key}", "req": line.key}, trace=line.task_id or line.key,
                         outcome="unknown", notice_key=line.key)

    def _owed_ended(self, key: str, sounded: bool | str) -> None:
        """The line owed ended: said, its ledger marks it spoken; it never sounded, it goes back for its other ways."""
        if self.owed is None:
            return
        if isinstance(sounded, str):
            retry = getattr(self.owed, "interrupted", None)
            retry(key, sounded) if retry else self.owed.release(key)
        elif sounded:
            self.owed.settle(key)
        else:
            self.owed.release(key)
