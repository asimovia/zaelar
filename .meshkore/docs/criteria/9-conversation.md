# Criteria 9 · The conversation and turn manager (`conversation/`, isolated — F0)

One section of the standing rules of the engine. How to read and change a line: `README.md` in this folder.

These hold for the package; the engine does not run it yet (V2-941 F1 wires it).

- **CRIT-CT1 · One arbiter closes an intervention**: the provider's end of turn with every word final and the
 watermark past the voice's fall, or the cap after the fall (or after the provider's end); an eager hint never closes
 one, a stalled stream makes it `incomplete`, never actionable on its own. A stream beats when the provider's messages
 ARRIVE, never by the audio time they cover; while his voice is up the voice process's gap is the stall, with it
 fallen no message for `stall_ms` (= the voice process's `PROVIDER_STALL_MS`). A local act (a write; an act that
 leaves is held anyway) may rest on the whole entries of its batch and skip an incomplete one he went on from; when
 his newest entry is the incomplete one, it is refused `unsealed` A provider stream that ended keeps its late words: each stream hands its messages under its own epoch, and one
 that arrives after the next stream began is the ended stream's — its words only, never its end — so a sentence the
 released mic cut is one entry with one gap, never the same words accepted twice — since 2026-11-19 (stall by arrival and the skip:
 2026-11-22) · nodes 13.3, 13.4, 13.27, 13.253 · `conversation/ear/arbiter.py`, `conversation/gateway/authority.whole`.
- **CRIT-CT2 · A closed intervention reopens only within `reopen_window_ms` of its close, never once sealed or once
 its request is final**; later voice is a new intervention (amending the previous one when we have not spoken since).
 — since 2026-11-19 · nodes 13.5, 13.27 · `conversation/gateway/seal.py`.
- **CRIT-CT3 · Every accepted envelope ends accounted and every request closes exactly once within its liveness**;
 what must be told is said even when the model is down (one retry, then the language's last-resort line, worded by
 the adapter). — since 2026-11-19 · nodes 13.6, 13.9, 13.22.
- **CRIT-CT4 · Nothing leaves without the person's authority or a mandate**: a read passes, a write rests on a batch
 that is all the person's (its whole entries, its trigger the first whole one) or on a confirmed handle, a delegation or a grant; an effect is reserved, sealed and
 recorded before the provider is called and an unknown outcome is reconciled by looking, never resent; an act held
 while the person speaks waits for that voice. — since 2026-11-19 · nodes 13.32, 13.33, 13.23 ·
 `conversation/gateway/`.
- **CRIT-CT5 · What the person heard is what a device acknowledged**: a line with no acknowledgement is «heard:
 unknown» to the model, never heard. — since 2026-11-19 · nodes 13.16.
- **CRIT-CT6 · Never silence**: every request of his is answered, told the language's «I lost that» in place, or owed
 it; a step with no order is asked for it once, a run never ends with his request open, and half a thought whose
 rest never came gets «go on, I'm listening» once. — since 2026-11-20 · nodes 13.88, 13.103, 13.110.
- **CRIT-CT7 · A figure is checked against evidence still valid**: a read of this conversation, his own words, or what
 the engine put in TIMELINE and HIM from its stores — never a line of ours; a derived figure cites every evidence its
 operands are in and its result is the operation's, rounded, never read in another scale. By default the check is a
 shadow (operator, 2026-11-24): the reply goes out as written and an unsourced figure is annotated
 (`conv_run/claims_unsourced`, its source `ours` or `none`); it holds the reply only with the `claims_block` preference on (genesis `conversation.prefs`). — since
 2026-11-20, the shadow since 2026-11-24 · nodes 13.42, 13.106, 13.108, 13.189.
- **CRIT-CT8 · In front of the ear**: the guards judge at every close; our own echo is decided by timing and by its
 words being ours, and never cuts our line; his stop is a control and never a line for the model (the old path's
 voice cut by a typed line went with the unplug, 2026-11-21). — since 2026-11-20 · nodes 13.91.
- **CRIT-CT9 · A run reads and acts within its budget**: past `max_reads` or `read_wall_ms` every read is refused with
 the reason to answer with what it has; on the run's last step (`max_steps`) every call is refused the same way
 (`STEPS_DONE`: say what you did and what is still to do), so a run that spends its steps ends with the model's answer
 of what it did and what remains; one that still calls past it ends in the language's own line (`mute_lines`) when
 nothing landed, else in the line of what landed (below), and opens no task (operator, 2026-11-22); the catalogue is never cut. A run that ends with nothing to say after an act
 WENT OUT never says «say it again»: the host words what landed from declared data only (`Words.acted`: the card, a
 `remove`-class action said removed, only `met` said done, «it can be undone» only when every confirmed receipt carries
 `undo`); `mute_lines` is for a run where nothing landed. A line that WAITED (its grace, his voice) re-reads the facts
 it asserts as done right before it is said (`Tools.attest`, never its words): as they were → said; changed by a later
 order of his → not said; reading otherwise now → redone from the facts as they read now, in the language of his words
 (no words for it → not said); a fact still `started` is never re-read. A line said OUT of turn that asserts an act's
 end state (`detail.asserts`) is re-read by ONE check right before it reaches him (`notice_ask.moot` →
 `circuit.still_owed`): «not done» not said once met, made good, relieved by his later order or already told by the app;
 «done» not said once unmet; unreadable → said as before.
 — since 2026-11-20, the steps since 2026-11-21 (INI-078), what landed since 2026-11-26 (V2-950 F D1), the re-read since
 2026-11-27 (V2-950 A4, A5) · nodes 13.107, 13.145, 13.200, 13.201, 2.1884.
- **CRIT-CT10 · A voice answer with work to do is covered by ONE line**: chosen by the host's one function
 (`cover.cover_line`: Jev over the language pack's catalog, a tool narrowing it to the classes that fit, the picker of
 the tool's class without a sure choice), asked as the run starts and said by voice once per REQUEST, only where
 there is work — at the first tool with no word of the answer before it, never on a late first token alone; never on a
 typed question, never the line his yes is read against. — since 2026-11-21 (V2-943) · nodes 13.171, 13.172.
- **CRIT-CT11 · A line owed rides the answer in course**: the lines owed by voice that nobody took are in the state
 (ARRIVED, a key only with its line whole); the model's answer published with them in view settles them, the host's
 own lines carry nothing, and the free moment still says them as they are. — since 2026-11-21 (V2-943) · nodes 13.171.
- **CRIT-CT12 · His new sentence never waits for a slow port**: a run of HIS words superseded or held for his resumed
 voice is cancelled where it waits (the model, a read, the memory) and its batch joins his new words; never while an
 effect is in flight (`effect_open`), never an event's run, never our voice. — since 2026-11-21 (V2-943) · nodes 13.173.
- **CRIT-CT16 · A thought said in pieces is one turn**: a batch does not run while his voice goes on WITH WORDS from
 the close of its last piece (within `nonterminal_start_ms`; ceiling `monologue_max_ms`) — the next piece joins it; a
 voice with no word, or one that rose later, holds it only `resume_hold_max_ms`. An act that WENT OUT (landed, or
 unknown) seals its run: never restarted, his new words are the next batch; sealed, it neither answers nor acts again
 past words of his it has not read. While a reply waits for his voice, his next words go to the model, never to a
 shortcut. «Not his» counts from his last words, and the tail of a closed voice is no evidence. A stop that stopped
 nothing, ordered again, closes in silence. A reply that waits never goes out between a batch leaving the inbox and
 its run taking its first step. — since 2026-11-26 · nodes 13.195.
- **CRIT-CT17 · What he asked to hear is not talked over**: an action a manifest declares as starting a production
 (`runtime.produce`), carried out and not read back unmet, says `sound` on its receipt; the reply of a run whose last
 act said so is written, never spoken. — since 2026-11-26 · nodes 13.196.
- **CRIT-CT13 · The prompt's stable layers are sent byte for byte**: the prompt is read in layers, from what never
 changes to what changes every turn (PREFIX · HIM · CONVERSATION · TAIL · INPUT, `PromptParts.layers`, the one order
 every client builds from); HIM is sent from the manager's snapshot and rewritten only when what memory reads of him
 changed, with its reason; a stable layer says a clock time, never an age; each run says once what its prompt held
 (`conv_run/composed`). — since 2026-11-24 (prompt composer F2) · nodes 13.188.
- **CRIT-CT14 · Today is one layer that folds by marks**: TIMELINE replaces the window of the last turns — what is
 folded as one system message, then the turns and, between them, what ended (a task as history, never its #n; an act
 on his data by its declared `data.write`), each with its clock time; it only grows at its end and folds only for a
 cause said on `composed` (`fold` past `timeline_high` or `timeline_max_turns`, `session` after `session_gap_ms`,
 `reopened` — a task only); a task's line never becomes an episode and leaves the fold only after every episode, a
 line whose sound is not settled never folds, and nothing folds when what ended could not be read. What the engine
 put in TIMELINE and HIM from its own stores (a task's line with its time and result, the spans, his turns' clock
 times) is evidence for a figure of the reply, cited as `TIMELINE` / `HIM`; a reply of ours never is. — since 2026-11-24 (prompt composer
 F3) · nodes 13.189.
- **CRIT-CT15 · A recall reads through ONE door, by where and when**: `memory.api.recall` (the manager's `recall`
 and the workers' route) — his memory, his tasks, the literal dialogue, his messages, never fused; the dialogue lives
 whole for `dialogue_days`, one row per turn, found by meaning in its own lane, each line saying who said it — only
 his words are evidence; a window filters for real but a fact with a slot is read as it was then (`as_of`), and with
 no window only today's value comes back. — since 2026-11-24 (prompt composer F4) · nodes 13.191.
- **CRIT-CT18 · An act is said by its receipt's verdict, and `unverifiable` is never «done»**: the prefix says an act
 done only on `done: met`; `started` is begun, its end not seen, never redone in the same answer; `unverifiable` is an
 outcome that could not be confirmed — said so, never as done (the workers' word in `circuit/verdict.py`); `unmet`
 says what is missing. The mouth out of turn says a notice's acts by the SAME sentence (`circuit.verdict.SAID`) and its
row's receipt (`verdict.of_row`: live → started; a notice of no row carries none), never a list of verbs. — since 2026-11-26
(V2-950 F, D2), out of turn since 2026-12-05 (INI-083) · nodes 13.84, 2.1911.
- **CRIT-CT19 · A refused act's question is said as it is only when it is the card's own sentence.** A card that refuses asking for what it lacks
 (`verdict: asked`) ends the run on its question, never reworded by the model — but only its own sentence in his language (`refusal_line.speakable`,
 marked `says: door` on the receipt, the mark kept by the host for a question). A reason the door wrote for the model (its `error`) is the model's to
 tell, never said raw. — since 2026-12-01 (INI-042 H6) · nodes 13.151, 13.145 · `conversation/manager/act.py`,
 `nucleo/conversation_host/acts_widget.py`.
- **CRIT-CT20 · A reply that promises work it neither did nor started is never his answer.** The model reads its own text (`later` on `reply`): such a
 reply is refused once with the reason and a second one ends the run as a failure. An act of this answer that landed `started` or `met` keeps the
 promise. The reading is the model's own; nothing else checks a promise. — since 2026-11-22, a landed `met` since 2026-12-01 · nodes 13.186 ·
 `conversation/manager/order.py`.

- **CRIT-CT21 · An order his voice held is never lost.** An act refused because he is speaking ends its run at the
 checkpoint (no reply, the hold never read as a result); its batch goes back to the inbox with its requests open and
 marked with the order's key — his first whole entry — and runs again with his new words as one batch, what it already
 did read from the gateway's book by that trigger (a repeat is the same effect row). The order is ONE row of the
 queue's `manager` lane (held · start · its end when its last request closes, in `ending.close` only); the model's
 OPEN never lists it, his cancel of the row drops its waiting entries, a running row never closed ends by its life.
 Without the host's port it is still done. — since 2026-12-03 (V2-941 Q2) · nodes 13.256, 13.257 ·
 `conversation/manager/hold.py`, `nucleo/conversation_host/tasks.py`.

- **CRIT-CT22 · An automatic end says what landed and what did not; a stop names what it let go.** The liveness, a
 failure or a reply with no words left never answer «I lost that» or nothing over acts that went out: what went out is
 read from the book by the batch's trigger and the one owed line is worded from those receipts, with the rest said as
 not done. A stop is silence, but what it let go — what landed and that the rest was let go, or the order he dropped —
 is named once on the screen, never by voice; a plain stop with nothing landed names nothing. — since 2026-12-03
 (V2-941 Q3) · nodes 13.258 · `conversation/manager/failed.py`, `nucleo/conversation_host/owed.py`.
