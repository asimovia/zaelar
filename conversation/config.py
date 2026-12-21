"""Every threshold of the conversation manager, with its reason beside it. Frozen; no environment read here.

A threshold is a rule with readers, not a tuning: the adapter that builds the manager may pass a per-operator
`Config` (the rules table), and P4/F1 set the values marked «measured in F0/P4» against the frozen decision rules.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Config:
    # ── the ear ──
    #: the longest the ear waits after the voice falls for the provider's end of turn, with full coverage. Above the
    #: provider's timeout path (1.56–1.71 s after the last word, adapter doc A5), under 2.5 s.
    close_cap_ms: int = 2500
    #: more patience after we asked for something that is said slowly (a number, a date, a spelling) — keyed by the
    #: hint the turn declared, never by the words said; and while the device revives its capture (`capture`, from the
    #: instant it said so, and `capture_back` more once it is back, for his words to come through: the voice process's
    #: `CAPTURE_PAUSE_MS` and `CAPTURE_BACK_MS`, kept equal by a test).
    patience_ms: dict = field(default_factory=lambda: {"number": 1200, "date": 1000, "spelled": 1500, "capture": 6000,
                                                       "capture_back": 2000})
    #: no message ARRIVED for this long, his voice fallen: stalled (adapter doc A6). Healthy ~240 ms; on a 20 %-loss line
    #: within it all but once in 70 s — the voice process's `PROVIDER_STALL_MS`, kept equal by a test.
    stall_ms: int = 2000
    #: a voice with NO word, fallen, was HEARD EMPTY once the provider has processed this much audio past its fall and
    #: reported nothing in it — a breath, the tail of his voice, the room (measured: one turn in four waited 2.7–4.5 s
    #: for the cap behind such a voice). The ear says so (`heard_empty`); it discards there only with `empty_discard`,
    #: off until the event has been measured against what those voices turned out to be (a replayed dialogue split)
    empty_margin_ms: int = 400
    empty_discard: bool = False
    #: the same person speaking again on a device that contributed to the batch, within this window of the last entry
    #: there, while its run has not published, stops that run and makes its batch wait for that voice (the
    #: continuation travels with it). The hold's bound below rules inside it: past `resume_hold_max_ms` from the batch's
    #: last close no voice holds anything, whatever this window says. P4 sets both.
    resume_window_ms: int = 20_000
    #: a batch waits for such a resumed voice at most this long from the close of its last entry, and words do not
    #: reset it — the same sense and value as `cross_channel_hold_ms`: nobody waits behind a voice longer. Past it the
    #: batch runs as it is and the open voice stays its own intervention (a TV that never stops cannot hold it forever).
    #: It rules a voice with NO word yet, and one that rose after he had stopped. A voice that goes on WITH WORDS from
    #: the close of the batch's last piece is him still saying his thought: it chains the batch (`Inbox._chained`), up
    #: to `monologue_max_ms`.
    resume_hold_max_ms: int = 8000
    #: R3 (plan v3.2 §4): neither bound above lets a line out by voice over his voice — a ready reply waits, parked,
    #: while an intervention of his is open on its device; it goes to the wall as text, never the voice, past
    #: `monologue_max_ms`.
    monologue_max_ms: int = 180_000
    #: a voice born at a close with the voice still up, that falls before this with no word, was the tail of the
    #: voice that closed: discarded at once, not at the cap (the provider's end lands a few ms before the fall).
    min_voice_ms: int = 250
    lost_voice_ms: int = 1000        # his voice this long, cut by a stall or a hole with no word heard: lost, and told
    #: what the host's guards set aside as not said to us is given back to a turn that names the agent only when it
    #: was said this long before it, in the same breath (a threshold): never a whole earlier question of his
    reclaim_tail_ms: int = 3000
    #: an intervention is at most this long, from its onset, never reset by words: past it what was heard is delivered
    #: incomplete (`too_long`) and, with the voice still up, the next one starts.
    intervention_max_ms: int = 30_000
    #: half a thought is not answered (v3.1 §1.6 ter, measured on 66 sessions: after an end WITHOUT a sentence mark he
    #: goes on 93 % of the time, 86 % within 1.5 s; after one WITH a mark, 60 %): a batch with a voice entry closed with
    #: no mark is not eligible before this from its close — the mark decides when the run STARTS, never when it speaks.
    nonterminal_start_ms: int = 1500
    #: a READY reply goes out this long after the close of the batch's last voice entry, whatever the model or the
    #: marks read of his thought: words of his that come before it end it, and the next run answers all of it. A text
    #: has no grace. Only a `no_reply` the model read as incomplete — waiting for his rest, not a reply — waits
    #: `incomplete_grace_ms` before it closes silent (or says it is listening). Thresholds the host sets.
    complete_grace_ms: int = 1000
    incomplete_grace_ms: int = 6000
    #: a barge-in that ended with no word (no voice, a noise) resumes the line it cut, once, from the last word
    #: heard — if it ends within this of the cut and no entry with words came in between.
    resume_cut_within_ms: int = 4000
    # ── the inbox ──
    #: typed messages sent within this window travel in one batch (the 0.35 s debounce: batching belongs to the inbox, not the ear).
    collect_ms: int = 0              # two texts closer than this are one batch; 0: each its own (B7i, measured)
    #: a text waits at most this long behind an open voice intervention that began earlier (today's 8 s cap).
    cross_channel_hold_ms: int = 8000
    #: a control is handled by id at once; one accepted and still unaccounted after this (its handler never ran or
    #: raised) is closed by the sweep with a visible outcome (I6).
    control_bound_ms: int = 5000
    # ── the manager ──
    #: how far past its own transport timeout a model request in flight is technically hung: the pulse cuts it there as
    #: that request's error (`run.cut_hung`). Nothing is tried again later.
    liveness_ms: int = 30_000
    #: a port call slower than its budget is an event (`conv_run/port_slow`; the loop-stall lesson of G1): each port its
    #: own — a store transaction is slow at 50 ms, a model's first event at 2 s — and `port_budget_ms` for any other.
    port_budget_ms: int = 500
    model_budget_ms: int = 2000
    tools_budget_ms: int = 3000
    memory_budget_ms: int = 300
    store_budget_ms: int = 50
    mouth_budget_ms: int = 500
    #: deadlines of the ports (wall clock): a tool, the mouth's order, a memory read. Past them the call is abandoned
    #: and the run recovers visibly (I9).
    #: The transport timeout of each model request (`guard.model_timeout_ms`): a base for the connection and the first
    #: token, plus what it sends at `model_in_tokens_per_s` and what THAT request may write — its channel's ceiling,
    #: `model_out_tokens_voice` or `_text` (the host sets them from its declared `conversation.max_tokens`) — at
    #: `model_out_tokens_per_s`, × 1.5, never past `model_timeout_max_ms`. With ~20k tokens sent: voice (700) ≈ 23 s,
    #: text (1400) 30 s (the cap). Past it the request is an ERROR: the stand-in takes the same step once, and if it
    #: errs too he is told once it could not be done and the turn ends.
    model_base_ms: int = 2_000
    model_in_tokens_per_s: int = 10_000
    model_out_tokens_voice: int = 700
    model_out_tokens_text: int = 1_400
    model_out_tokens_per_s: int = 60
    model_timeout_max_ms: int = 30_000
    tool_ms: int = 15_000
    mouth_ms: int = 3_000
    memory_ms: int = 1_500
    #: the line said while a voice answer works (`run._cover`), at the seam of its first tool: the host's choice waits at
    #: most `cover_pick_ms` — late, nothing is said.
    cover_pick_ms: int = 300
    #: a line we said with no `SayEnded` after this (plus ~80 ms a character) ended «unknown»: acks get lost, and the
    #: manager never waits on one forever.
    say_end_ms: int = 20_000
    #: a run may call the model at most this many times (tool results fed back between calls).
    #: A searched turn takes 2–3 (a read, maybe another, the order) and the repairs one each; its last step is offered
    #: no call and says what it did and what is still to do; a run that calls past it is told once (`op_failed`), never silence.
    max_steps: int = 6
    #: verify-after-act (V2-968): a reply over an act of its run whose end state was not seen reads it again for at
    #: most this long; still not seen, the host says the act as ordered (`order._by_receipt`) — never as done.
    confirm_wait_ms: int = 3_000
    #: a run reads at most this many times, and for at most this long in all: then the next step is offered no read
    #: and answers with what it has, saying what is missing — a timely honest answer over a slow spiral. Thresholds.
    max_reads: int = 2
    read_wall_ms: int = 12_000
    #: §1.10 bis: a DERIVED figure (counted or averaged from what a read of this run returned) may be said, citing
    #: that evidence — the door closes with this at False; and a reply with derived figures spends its one repair
    #: round to say what they rest on only with the second at True (off: no round is spent on it).
    derived_claims_open: bool = True
    derived_claims_repair: bool = False
    #: U44: a text that follows a voice of his that was lost (discarded, or ended incomplete) within this window
    #: carries the fact in its prompt — how long ago and why.
    voice_lost_window_ms: int = 60_000
    #: an act whose submission stayed unknown this long leaves OPEN as `unresolved` and he is owed one line that we do
    #: not know whether it went through (`manager/loop._sweep_effects`); its door's receipt may still settle it.
    effect_unknown_ms: int = 10 * 60_000
    #: evidence a tool returned stays valid for a numeric claim of a LATER run this long.
    evidence_ttl_ms: int = 30 * 60_000      # one session (`session_gap_ms`): a read answers the follow-ups after it
    #: the model used for the conversation; the adapter passes the live id from the model table.
    model_id: str = ""
    # ── the composer ──
    #: the host's STATE blocks share at most this many tokens (the widgets' catalogue and what is on screen, the
    #: connectors, the tasks…): each block is cut by the host, never the prompt's other parts.
    state_tokens: int = 1600
    #: the HIM layer (who he is) holds at most this many tokens, apart from the state's
    him_tokens: int = 500
    #: OPEN holds at most this many items, newest first; the rest are counted.
    open_budget: int = 8
    #: a silence longer than this ends a session: at the next batch the session before it folds whole in TIMELINE —
    #: history, never what is being answered now.
    session_gap_ms: int = 30 * 60_000
    # ── TIMELINE: today, folded behind and literal ahead (`composer/timeline.py`) ──
    #: how far back it reaches, rolling: «yesterday» is always in it; its token marks below bound it, not the clock
    timeline_hours: int = 48
    #: past this many tokens the oldest literal turns fold, until the layer is under the low mark
    timeline_high: int = 6000
    timeline_low: int = 3000
    #: what is folded keeps at most this share of the low mark; the oldest episode leaves first
    folded_share_pct: int = 67
    #: past this many literal turns the oldest fold too (well under `timeline_rows`, so none reaches its edge)
    timeline_max_turns: int = 120
    #: an episode line covers turns with no silence longer than this, and at most this many of his
    episode_gap_ms: int = 12 * 60_000
    episode_max_turns: int = 10
    #: the most rows of each table (his entries, our lines) a run reads to build today: a bounded read
    timeline_rows: int = 400
    #: our acts drawn in TIMELINE from their receipts (`composer/acts.py`): the newest this many since the fold point,
    #: read from at most `act_rows` of the book's newest items
    effects_max: int = 12
    act_rows: int = 200
    # ── recall (F4): the host's, declared here so the genome bounds them ──
    #: how long the literal dialogue lives, in days (one row per turn, whole, found by meaning in its own lane)
    dialogue_days: int = 90
    #: a `recall` read waits this long for its query's embedding; past it, the lexical channel answers alone
    recall_embed_ms: int = 1500
    # ── FOCUS (F5): what his memory holds about what he just said, read by the engine, in the tail ──
    #: the most it may ADD to a run once the run's other reads are done (0: nothing — it takes what it has then, and a
    #: whole read that comes later goes into the next turn)
    focus_ms: int = 0
    #: a line goes in only when its relevance to his words (similarity or lexical share, never recency) is this high
    focus_floor_pct: int = 40
    #: and the block holds at most this many tokens, apart from the state's
    focus_tokens: int = 300
    # ── the gateway ──
    #: the values the host's acts say their effect was read back as (`done` on a receipt, F-A): the host's vocabulary,
    #: handed over as data; a receipt's `done` outside it is no verdict and never reaches the receipt event. None: none.
    verdicts: tuple = ()
    #: the tools no cover line is said BEFORE (the host's data): an answer to our own question is never covered ahead
    #: of what it decides («Got it…» before a «no»); what it did is the reply (V2-950 P4)
    cover_never_before: tuple = ()

    def misordered(self) -> list[str]:
        """The graces only bound each other in this order (a ready reply never waits longer than a silent close that
        waits for his rest, and the hold for his voice outlasts them both): complete ≤ incomplete ≤ resume_hold_max.
        The pairs out of order, by name — the host refuses a configuration that has any."""
        chain = ("complete_grace_ms", "incomplete_grace_ms", "resume_hold_max_ms")
        return [f"{a} > {b}" for a, b in zip(chain, chain[1:]) if getattr(self, a) > getattr(self, b)] + (
            ["timeline_low > timeline_high"] if self.timeline_low > self.timeline_high else []) + (
            ["timeline_max_turns > timeline_rows"] if self.timeline_max_turns > self.timeline_rows else [])
