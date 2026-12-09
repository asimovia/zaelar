# The conversation and turn manager (`conversation/`, V2-941)

One package that decides, for one account, when the person finished speaking, what reaches the model, which run is
current, what may act in the world, what our voice says and what the person actually heard — with every step written
to a store before it counts and every step said as an event. Built and tested **isolated** in F0; F1 wired it behind
adapters (`zaelar-conversation-adapter.md` is the speech half of that contract); since INI-078 F2 it is the ONLY path.

## The switch and the host

`nucleo/conversation_host/` is the engine side. There is no mode and no old path to fall back to: every session —
voice, a typed line, the text channel, a step of his list — goes by the manager. It still runs only when it may (it
fails closed): its language chosen and its configuration passing — no variable decides whether the agent works
(`ZAELAR_HOLD_OUTBOUND` was retired on 2026-11-23: unset, the manager refused every session). Short of that the session answers NOTHING and the
reason is put on his screen (`switch.silent`, an alert). Nothing of the engine imports the host at its top: every import
of it is inside a function. One `Conversation` runs per account, in its own thread.

What is not mechanism comes from data: the publication graces are genome thresholds (genesis
`conversation.thresholds`, each inside its declared bounds, refused out of them or out of their order), and whether a
typed line with the voice live is answered by voice too is his rule (`reply_voice_to_text`, a factory row he can
override), read at each reply through the `Prefs` port; that row and its knob are every account's.
`GET /api/debug/conversation/<session>` reads the proof of a session: the runs the manager started, and what would mean
another owner of the turn, which must stay at 0.

Every line enters by one funnel (`entry.py`). A typed line — the voice holder's data channel,
`/api/chat` from another screen, the text channel — is handed to the account's conversation in its thread, and not to
the old typed lane: the inbox is its only order, so there is no second wait behind a voice. The text channel answers
in its own shape with the request's ids. The guards every entry shares live there once: a `LOG:` line is a note, a
stopped engine takes nothing — checked off the caller's loop, since reading the engine's state can wait on the shared
database lock; for the same reason the account's conversation opens on a thread of its own, and lines handed while it
opens wait in order. And a net: a line that still asks for a LiveKit turn opens none — it is counted, said as an alert,
and handed to the funnel; a turn LiveKit asks of the body is answered with its end, nothing said. A step of his list is
his request through the same typed door (`batch/runner.by_the_manager`).

The live passes run on a disposable engine with the switch on (`tests/conversation/e2e/sandbox.py`): the text suite
T1–T12 in both languages (`e2e/text_suite.py`, its cases frozen in `fixtures/suite/text.v1.json`), the bench of the
model's own `complete` reading (`benchmarks/complete_bench.py`), the frozen corpus and the simulated person. The text
channel's answer carries what each pass judges: the request's close, the reads its run made with their arguments, the
reads refused, and its trace. They run by request, never in the gate; what they compute is tested deterministically. Between two cases the sandbox resets (`conversation_host/sandbox.py`; only with the environment AND the file the
launcher writes in its workspace, refused on a real engine; the conversation closes before the memory's queue drains): the conversation's rows go and its lease is fenced at its epoch, so the next manager mints ids of its own
and no id names two conversations of one engine; what the cases wrote to memory, and the notices they left, are
forgotten from the mark the first reset takes (the seed stays). A flow read by an id is its newest rows, in order, from `since` on.

A run answers a BATCH, so one answer closes every request in it: `conv_close` comes once per request, each with its
`req`, and the run's `ended` says how many it closed (`requests`) — a reader counts requests, never closes per
intervention. An entry with no words is never an item for the model; a batch with nothing said fails with its line.

A typed line waits for nothing (`collect_ms`, a genome threshold, is 0: his gaps between lines are seconds), and a
burst is handled by a newer line superseding the run — which costs a model's first answer per piece. Debt, a client
change: a «typing» signal from the screen (the text's equivalent of his voice's onset) would let a batch wait for the
line he is still writing. A reply is sized by its channel: the prefix declares each channel's length as data (genesis
`conversation.reply_budget`) and the host gives each a generous ceiling (`conversation.max_tokens`).

What his voice says reaches the manager as facts of the ear (`voice/engine/pipeline/ear_feed.py`: words, the
provider's end with its confidence, the watermark, the edges of his voice), on a lane of the voice process's line to
the body that loses nothing: carried until the body answers, and past its ceiling a hole DECLARED, never silent — what
the ear was hearing then ends incomplete and is asked for again.

What the engine owes him lives in ONE ledger, `notices`. While a session of the manager holds the voice, `notify`
paints a line and CLAIMS it for that voice (`nucleo/pulse/notice_claim.py`) — no push, no «shown» — so the retry and
the drain to the next screen, which read `owed`, never touch it. The manager takes each claimed line once and says it
as it is when it is free and nobody speaks: said, it is `spoken`; not, it goes back to `owed` and its other ways run.
A claim past its deadline goes back by itself on the retry pulse; every move compares the state. A run that fails
owes the language's own «I lost that» line through the same ledger.

Nothing of ours is said over what sounds. The door the manager asks for its next owed line (`NoticesOwed.next`,
`nucleo/conversation_host/owed.py`) reads what is producing — music, a video, a document read aloud — with the reader
the stop already uses (`widgets/producers.producing`, bounded; a reader that fails counts as nothing sounding). A line
that finds something sounding waits for the VOICE only: its card is written at once, the hold is told once, and its
claim deadline still sends it to the written fallback. A reply to his own words is never held. Two kinds of line may
stop what sounds: a reminder or rule of his (`detail.interrupts`) suspends it (`producers.suspend_all`), is said, and
puts back through each producer's declared `runtime.resume` only what still stands as it paused it (`producers.moves`
counts his own stops and starts; two such lines in a row pause once and return once); and an urgent message of one of
his people (`connectors/messaging/notify.may_interrupt`: important AND urgent, a one-to-one chat, one of his contacts,
once per person inside his card's `interrupt_min`) pauses it, is said, and asks whether he looks now on a row of its
own (`look_now.py`, opened through the notice door): yes leaves it stopped, no or twenty seconds with no answer brings
it back.

The model is the voice's model from the routing table, called through the engine's fast client (`model.py`); its
two orders, `reply(text, claims, complete, later, offers)` and `no_reply(reason, complete)`, are tools of its own beside
the catalogue. `later` and `offers` are the model's reading of its OWN text: a reply that promises work this answer
neither did nor started is refused once and never closes as his answer (an act that landed `started` or `met` keeps the
promise), and an offer of work is handed back to be made by its call. Nothing else checks a promise. Its prefix (`prefix.py`) only declares: who is who (the assistant by its name, never the person's; the person by his,
if known), the language of each reply (that of the person's entries it answers), what each read is for, the acts that
exist and are held in this phase (the event vocabulary's names, refused if called), and the fields of its orders —
one line each, byte-identical between turns, under 600 tokens. Every answer is an order: the provider is told a tool
call is required, and text with no order is never said. An entry reaches the model with its id, channel and time; a
figure that still matches nothing after the one repair gets the language's own line, never silence. Each close says
where its time went (queue, model, tools, grace, publish), and each port is slow by its own budget. The turns before
the last long silence (`session_gap_ms`) reach the model marked as an earlier session, with their age: a question
asked again another day is answered again, never taken for one already answered. Two rounds of text with no order,
or a run that reads to its cap, end in the language's own «I lost that» line — never in silence. Its `model_done` says
which model and provider answered, after a relay too.

A figure of data in a reply is CHECKED against its evidence (D9) — and, since 2026-11-24 (the operator's decision), the
check is a SHADOW by default: the reply goes out as the model wrote it, and each figure that matches no evidence is
annotated on `conv_run/claims_unsourced` (which, why, and its source: `ours` when a reply of ours said it, else
`none`, with the text's figures it declared no claim for). The blocking path below — the repair round, the honest
line, the silent close — runs only with the `claims_block` preference on (genesis `conversation.prefs`, a factory row
of the rules table like `reply_voice_to_text`: a value, read at each reply).

In shadow, an INVENTED IDENTIFIER is still acted on (the operator's decision, 2026-11-25; preference
`cut_unsourced_identifiers`, on from the factory): a phone, an account, a code the model did not declare —
`figures.identifiers`: at least 7 digits in groups joined as a phone is written (a space, a point, a dash, a
parenthesis), not a number written as one («3.223.000») nor a date — that no source holds (text evidence keeps its
identifiers; with its prefix or without it, one holding the other is the same: «+34 611…» is his «611…»). One round
tells the model which figure has no source and to read it, say it will look it up, or declare it derived if it
computed it, the reads open (`figures_round`); still none, only the sentence that carries it leaves — cut by the
marks the ear reads as a sentence's end (`figures.sentences`, through `Words.sentences`) — the language's
`figure_looked_up` line goes in its place and the rest goes out (`figures_cut`, with how many sentences it took); a
reply that was only that sentence is the line. Never silence, never the whole reply replaced. The same for a figure
the model DECLARED as a datum read whose value — said as a person says it (`_value_in`) — is in no source is built
and OFF (`cut_unsourced_declared`): it depends on what the model chooses to declare («what is 17 times 3?» declared
51 without `derived`), and how many of those are inventions was not measured. A year, a height, a count it did not
declare — general knowledge — go out untouched, annotated. Evidence is what a read of this conversation
returned while still valid (one session, `evidence_ttl_ms`, counted `evidence_earlier_run` when it is not this run's),
his own entries, read as text (counted `evidence_his_words`), and what the engine put in the prompt from its own
stores — TIMELINE's lines of what ended, its clock times and what he said there (`evidence_timeline`), and HIM
(`evidence_him`) — never a line of ours, nor what an episode quotes of our replies. Against STRUCTURED evidence the
whole claim matches; against a TEXT evidence its value is among the figures of that text, which the host's adapter
reads by walking characters, both ways numbers are written, and a duration in every unit it names («1 h 20 min» is
also 80 minutes; the unit names are the language packs' `duration_units`). A figure is matched as a person says it:
itself, rounded to fewer significant digits within 5 %, or in a scale («123.8 million», two significant digits at
least). A known limit: against a text the entity, the period and the metric are not compared. A DERIVED figure cites
EVERY evidence its operands are in, names its operation (count, sum, difference, mean, ratio, percent, product) and its
operands — each a figure of what it cites, used once — and its value is what the operation gives, rounded to two
significant digits at least and never read in a scale; a value the reply already had refused cannot come back as
derived. A figure that fails its repair gets the language's honest line; when that line was our last answer, its
second wording (`unverified_fact_alt`) — never «say it again» for a clear question. The figures of a reply that carry
no claim are counted on its `command` event: a measure, never a gate.

A switched session reads (`tools_read.py`): the world through the search service (with the model's proposal
and no judge — the turn's classifier is never asked), a widget, his memory (no reinforcement), the agent itself, and
the catalogue, his state by topic. And it carries out LOCAL acts (`acts.py`, F2 step 1): open, close, minimize, full screen and arrange a
widget, and the side panel's tabs — declared data (`declared.json`, `acts`) carried to the doors that already do them,
`nucleo/acts/canvas.apply` with the reservation as provenance (`turn:<effect>`) and the `panel` event; the widget an
act names is resolved against the catalogue of manifests, so a new widget needs no code. Acting INSIDE a widget is one
generic act, `widget_action(widget, action, payload)`: the action must be one the manifest declares (the widget in
front and `read_widget` give them with their fields), and WHO runs it is read from that manifest
(`widgets/actions.classify`, CRIT-T2e): by default an action is WORK, and only one declared `"direct": true` (one call
that ends in itself, never an act that leaves; `widgets/actions.direct`) runs here, through the data-op door every tap
takes (`data_ops.dispatch_and_report`, on the engine's loop) — a `confirm` act asks his yes on its row through the one
asker first — and an act whose output lives in its card brings the card. Its receipt says whether the widget is still
`on_screen`, so a following «close it» closes the widget. Work (a message, a group act, an invitation, a search
outside) is named to the model without fields, marked `(task)`, and is a TASK opened through the one errand door with
the act as its `first_act` and his words, never a payload: its worker asks at its exit door, acts and verifies its
`done_when`. Music and video
are widgets like any other: playing is their cards' own declared actions.
His errands are acts too (`acts_tasks.py`): start one by the one errand gateway, resume the pending ones TASKS lists by
id, reopen a finished one, stop one by the one cancel door, cancel a scheduled job, open the browser for him to sign
in. Before the model is called, his words pass the host's `Route` (`routing.py`), which keeps the batch and decides nothing:
only a verbatim shortcut acts there, as the declared call the model would make; an open process gets his words only by
the model's `task_say(#n)`. A message is a worker's task like any act that leaves (`widget_action` or `start_task`,
named without fields and opened with his words): nothing leaves before his yes to the exit door's one question, and
that yes is decided at the question's answer door alone — the model hands his words over and acknowledges, no more; a
yes longer than the declared answer decides only when his words start with it AND the model's `is: yes` on `task_say`
agrees (`consent_ask.vouched_yes`: a veto, never a yes-maker). Words that are not his yes to a one-step act of ours
(an inline consent row no worker stands behind) close its question as not confirmed and hand the act back in the
receipt (`not_done`), so the same run acts on what he said (`consent_ask.unconfirmed`); a row with a reader of its own
— an errand's start, a worker's, an act that leaves — keeps its question. An errand whose class asks before it starts
is asked in the run that orders it: `start_task` parks it on its row and returns the question as that run's line
(`says: door`), his yes relaunches it once and is said as under way. A bare yes or no of his while a task waits on a
question starts nothing (`no_task`): it is an answer, handed over with `task_say`. An act a card refuses asking for what it lacks ends the
run on the card's own question, said as it is — only its own sentence (`says: door` on the receipt); a reason written
for the model is the model's to tell. What leaves goes by a declared lane (`connectors/exit.LANES`: his hand on a card, a task's
worker's act, an errand's mandate, a calendar invitation); an order by no declared lane is held. His words of every answered batch are filed by the
memory agent (`record.py`, typed or voice as they came; a batch closed silent is never filed), and a note he leaves for
support is an act of its own (`note_for_support`): his words kept on the timeline, nothing else done; the same
complaint worded again updates its one report, named by the row id its receipt and TIMELINE showed (`amends`), never a second one. The agent
itself is changed by its own doors (`acts_self.py`): its name, how it listens, the rules and the style he dictates
(shaped once into the one rules table) and its own controls — and the live conversation's prefix is built again, so
STYLE, whose one source is the language pack's `speech_style` and the turn's shape as genesis and his rows set it,
reads as it stands. A widget's life — built or changed (an errand of kind code, asked at the dispatch door), deleted or
restored (his yes on its row), a name it opens by — and pictures shown go through theirs (`acts_life.py`). His network
too (`acts_network.py`): a cluster joined after his yes on the Clusters tab's row, a collaboration's goal, his friends' agents by name
(connect, share) — a message into a cluster or to a friend's agent is a leaving type (`cluster.send`, `a2a.message`):
the manager carries no tool for it and its type is held at the gateway; what the network holds
is the `network` topic of `read_state`. A listings hunt is a worker's task, whose first resource is the search
service's listing route. The first-run presentation (`nucleo/self/presentation.py`, points declared
in the genome) rides every run as a PRESENT block while points are owed — an instruction, never text to read — and a
reply that sounded whole settles the ids it named in `told`. A process of his in course or waiting on him is not routed before the model: it sees it in TASKS and answers it with
`task_say`, by the one delivery door (R-3). An errand the model starts carries what it decided — its kind, its consent class, the surface he will look
at and the declared action it starts with, `start_task`'s arguments whose choices are read from the modules that own
them — with his words; a widget it orders built is his sure order (C4). Before the model only the Route's first stage acts, the Shortcut (`conversation_host/shortcut.py`, node 13.134):
his WHOLE utterance, when it is verbatim a row of `i18n/genesis/<code>/shortcut.json`, is the SAME declared call the
model would make — only when its manifest makes it FAST with its fills present, its widget is on screen and his rule
does not hold it — and the manager runs it through its gateway and doors (origin `shortcut`); anything else is the
model's. No executor and no table of acts of its own (the old action map's, removed in C5, closed the card of a
running timer instead of stopping it): «close everything» is `close_widget` with `widget: "all"` — the one bulk
close and its receipt as the door's line — and a close with live work behind it is refused naming the work
(`acts.py`; «close all» keeps it too). A pill of his memory is forgotten (soft, undoable) or corrected (through the
memory's one writer, the old pill superseded) by its id, which `recall` gives the model — no word of his is matched
(`acts_memory.py`). Each tool's class is derived
from what it declares, never listed; a door that fails is a result the model sees. The state comes from the engine's
own readers, each bounded within `state_tokens`, writing nothing. Every run carries what is open first (the tasks,
a message draft), the next days beside NOW, the widget in front (at full screen, in front on a phone, else the newest
opened) with its actions, their fields and what it holds, the facts memory knows of him, and a short index of the
widgets (id and mission from each manifest). The rest is READ when the model names it: another widget by
`read_widget` (resolved by its declared names and aliases, with its actions), and the topics `declared.json` declares
(`state_topics`: the connectors, what was done, the browser, every open widget) by `read_state`; the notices owed are not in it — the manager says them itself. Each answered batch owes one pair to the engine's conversation record (`kind='conv'`), at
least once, so «what did I tell you» finds a switched session too. And when his voice was lost — no word, a guard,
incomplete — and he types within a minute, that text's prompt says so, how long ago and why.

## Reading, answering, and never silence

A run reads at most `max_reads` times and for at most `read_wall_ms` in all (genome thresholds); past either budget
every read it asks for is refused with the reason to answer with what it has, and it is told once — the catalogue
itself is never cut. A provider deadline with nothing from the model sends the same step once to the stand-in
(`ports.RELAY`); a disposable engine can hold the titular and shorten the deadline to drive it live. A step with no
order — text instead, or an order the client could not read — is asked for its order once per run; a second with none
says «I lost that». A run never ends with a request of his open (`unended`). A `no_reply` to a typed line, or after
reads, is asked once for the reply. Half a thought whose rest never came within its grace gets the language's
`listening` line once, never twice in a row. «I lost that» said in place closes `recovered`. NOW is his local time
with its zone's name and offset (the `Clock` port's `zone`).

A voice answer with work to do is never silent while it works: as the run starts, the manager asks the host for ONE
cover line (`Words.cover`, in a thread, beside the model) — the host's `cover.cover_line` has Jev choose from the
language pack's catalog (short, act, look, search, recall, long, wait) the line that fits his words, narrowed by the
class of the tool the model called (`declared.json` → `cover`), else the pack's picker for that class. It is said by
voice, once per request, only where there is work: before the first tool of a step with no word of the answer before
it — a late first token alone is no work; a choice later than `cover_pick_ms`, a typed question, or an act that starts
what he hears (a producer's declared `runtime.produce`) says nothing.
Its `says` row has `origin: cover`: it answers nothing, so it is never the line his next words or his yes are read
against, and its end is not the answer's. One answer IS the cover alone: when every act of a run only handed his
words on (its receipt `says: cover` — `task_say`), the model's reply is not said — the cover that sounded at the
seam stands, or the same line goes out as the reply when it did not sound (`cover.handed`, a silent close `handed`). The lines owed by voice that nobody took yet are in the state as ARRIVED
(`Owed.arrived`, their keys in the block's ref): the model's answer published with them in view settles them (`Owed.settle`);
a free moment still says them as they are.

## An order his voice held is never lost (V2-941 Q2)

An act the gateway refuses because he is speaking (`PERSON_SPEAKING`: his voice opened with words mid-run, or a run
that acted finds words of his it has not read) ends the run at its checkpoint, and its reply is never written — the
model never reads the hold as a result. Its batch goes back to the inbox with its requests OPEN, each marked with the
order's key (`hold.ORDER`, `Book.attach`): his first whole entry (`authority.trigger`), so the same order is the same
key and its effects keep their ids. The inbox already holds a batch while his voice is open; when it runs again it
carries the old order and his new words as one batch, and what the order already did comes back as steps read from
the BOOK (`Gateway.done_for`: the effects of its trigger, indexed in the same write that reserves each one) — never
from a run's memory, so a restart reads the same, and an act the model repeats is the same effect row, a repeat. Its
words are the model's, never a door's shortcut.

For him the order is ONE row of the queue's `manager` lane, through the `Tasks` port (`Tasks.order`: `held` when born or
held again, `start` when its batch runs, its end when the LAST request it marks closes — `ending.close`, the one place:
answered → done, silent → cancelled, failed → failed). The lane has no gate: its carrier is the inbox. The model's OPEN
never lists it (the run has it in its input). His cancel of the row drops the order's waiting entries and closes its
requests (`hold.cancel_order`, reached by `task.ended`); a running row the conversation never closed (a crash) ends by
its `lives_until` (the conversation's liveness plus the monologue's ceiling). Without the port the order still waits
and is done: the row is his view, never its life. Only an order with an ACT held becomes a row; a run superseded before
it asked for any act is requeued as before, with no row. A batch made only of an order's requests held again (the
monologue's ceiling ran it while he still speaks) is told the hold as it was (`outbox.WHY`), never sent back in a loop.

## An automatic end says what landed and what did not (V2-941 Q3)

An end nobody ordered — the liveness closing a run that acted (`failed.lost`) or a request with no run in course
(`run._owe_stalled`: the order it is marked with, or the reply that waited for his voice), a failed run, a reply that
waited whose facts moved and has no words now (`UNWORDED`) — never says «I lost that» over acts that landed, nor nothing.
What went out is read from the BOOK by the batch's trigger (`failed.in_book`, `by_key`: accepted, or sent with no answer),
and the ONE line he is owed is worded by the host from those receipts with what they do not cover said as not done
(`Words.acted`, `rest: not_done`), through the one ledger of what is owed (`Owed.owe` with its `acts`); with nothing
landed it is «I lost that», as before. A stop stays silence, but what it let go is named on the SCREEN, never by voice
(`failed.let_go`, `rest: let_go`): a stop the model ordered, a run cancelled at its checkpoint, his stop before a held
order ran again — what landed and that the rest was let go, or, with nothing landed, the order he dropped
(`order_let_go`). A plain stop with nothing landed and no order names nothing.

## In front of the ear

The host's guards are asked by the ear at every close with words (`Ear.guard`): a closed microphone; our own line
heard back — his voice rose while one of our last lines sounded or right after it AND his words are, in order, words
of that line (`voice/echo_text.py`), never after a question of ours ended; a turn every segment of which the browser
judged another voice, with «stick to my voice» on and a voice enrolled (`voice_lock`); and a turn the attention mode
says was not said to us, judged in the body with the body's attention fed from the ear lane (his voice's edges, our playback, our
reply re-anchoring the window as it starts). A cold turn let in notes why the conversation began (`attention_opening`); nothing reads that note today (its reader
`why_listening` has no caller). A voice entry the model then closes
with no reply gives back the window its admission renewed (never a typed one, nor one whose voice cut ours). What they
throw away is a discard with its reason; what was set aside as
ambient comes back in front of the entry that called the agent by name — only what he said within `reclaim_tail_ms`
before it, in the same breath. In the voice process our own echo never cuts our line: the local cut rule cuts on his
words only when they are not ours (compared with what was SENT to say, a word cut short included). With no word, it
cuts only when his device declared echo cancellation (the browser's own `echoCancellation`, carried with his
microphone's switch): off or unknown, a rise alone cannot tell our echo from his voice — **a stop then needs words the
provider writes, or the button**. The agent's name and its spellings are key terms of the speech provider.

**A stop is an order the model chooses** (plan v3.2 §3): no word of his is read for it on this path. Beside reply and
no_reply the model has `stop_voice`, `stop_media`, `stop_run` and `stop_all`, valid as its first order before any read
it asked for (a no_reply the manager pushed back on does not spend it). Our voice stops at once and the line it cut is
never resumed; the host closes the attention window, stops what plays (each card's declared suspension) and, for
`stop_all` only, stops what runs without sounding by the stop its widget declares (`state.report.<field>.stop`, read
by `state_render.stops_now`: a running countdown is paused; FRONT names it on the state line, `phase=running (stop:
pause)`) and cancels his errands in course — and says how many things it ended. A stop that cut no line of ours and ended
nothing goes back to the model (`nothing_to_stop`), which acts on what he named: never the `stopped` line over
something still running (node 13.181); ordered again in the same run, it closes in silence — he asked for silence. A close never hides what runs without sounding either: `close_widget` of a
running countdown is `live_work`. A stop and a question are answered; a stop alone is silence (a typed
one gets the pack's `stopped` line). A batch that cut our voice and then fails says so on the screen only, never by
voice, owed or not. His voice rising over ours still cuts it at once, by the voice process's own rule; a button's stop
is still a control.

**Debt:** a figure written in words («trescientas libras») is not a figure; that would be the language packs' number
words, as the duration units are. An errand cancelled by `stop_all` cannot be resumed: he asks again (the manager
reads only, and `pending_work` offers no cancelled row).

## Why a package of its own

The turn used to be decided in several places at once (the speech plugin's endpointing, the voice pipeline, the turn
gate, the mouth), each with its own clock and its own idea of «the turn». The package keeps one of each: one arbiter
closes an intervention, one inbox orders everything that arrives, one ledger holds every request and the reservation
of every effect, one gateway is the only door out, one manager runs one batch at a time. It imports nothing of the engine (node 13.1):
stdlib only, no regex, no word tables (the person's words are never read by code here — only by the model).

## The pieces

| Piece | Path | What it owns |
|---|---|---|
| Ear | `ear/` | Speech signals → interventions. An intervention CLOSES only on the provider's end of turn + full coverage + the watermark past the voice's fall, or at a cap; an eager hint never closes it. Once ended it never changes: voice that follows is another intervention that amends it. If the voice is still up when the provider ends (another voice in the pause, a background), it closes on its coverage and the next one is born there; one born that way that falls at once with no word is discarded. A stream that stops beating is `incomplete`, and so is one longer than `intervention_max_ms` (`too_long`). The ear does not tell speakers apart. |
| Inbox | `inbox/` | The person's entries — a voice utterance (whole, or incomplete with what was heard), a text, a control — accepted durably and deduplicated by producer id, ordered by onset across devices and channels, collected into batches; every one ends accounted (told · silent · expired · applied · failed). An EVENT of the world (a message, a cron, a cluster, a worker) enters too, already routed by the host's router, with its source's authority, never his: it opens a request of its own, never joins nor goes ahead of his words (with his entry queued or his voice open it waits), and runs alone — no model — by the host's `Events` door, which carries its route out; it closes answered, silent, or failed owing him nothing. The pump routes every event by the one router (`nucleo/events/route.py`); with the manager on it hands it over (`conversation_host/events_in.py`), and the door obeys the route by the pump's one body (`pump.obey`) on the engine's loop; off, or when the conversation cannot open, the pump obeys it. A peer's turn on a cluster has its own composer (`connectors/meshkore/compose.py`: its system as language data, one relayed call, only the errand its permission grants) and enters the same way, its work started there and its reply handed back to the bridge (`events_in.run_as_event`). What the engine owes the person is not an entry: it is a line in its own ledger (`Owed`), said as it is, by voice, when the manager is free. |
| Ledger | `ledger/` | Two items with ONE transition table: the person's request, and the reservation of an effect. The host's tasks, questions, what it owes and its mandates have their own rows and writers: referred to by id, never copied. |
| Composer | `composer/` | A pure function from the store to the prompt: a cacheable prefix, the state, the last turns (cut to what was heard), the input. What the model reads, in what order and how it stays cached (awareness, focus, recall): `zaelar-prompt-composer.md`. |
| Gateway | `gateway/` | The only door out, by the class the host derives from the tool's declared act (`ToolSpec.act`): a read passes; a local act is RESERVED — it rests on the person's entries, seals and reserves one row per operation in one transaction, is written ahead before the call, never sent twice, and an unknown outcome is reconciled by looking, never resent; an act that leaves is refused (held) until its owner's door is wired; every act is refused while he speaks. |
| Mouth | `mouth/` | Two verbs, say and stop. What was heard comes back with its source — the voice process's estimate, a text shown on a screen, or unknown; a line nobody acknowledges ended «unknown». Cutting our voice when the person talks over it is the voice process's local rule. The conversation the model reads is the person's entries and our lines, cut to what was heard. |
| Manager | `manager/` | Linear: three states (free, running, speaking), the policy table (eight inputs × four columns, eleven operations), one run at a time (in a task of its own), checkpoints where a stop, a new sentence or a resumed voice takes effect — and a run of his words superseded or held for his resumed voice is cancelled where it WAITS (the model, a read, the memory: all idempotent), its batch back to join his new words (`cut_waiting`), never while an effect is in flight (`effect_open`: an act submitted, his words at a door, a publication sealed, a stop handed over) nor an event's run. An act that WENT OUT — landed, or its outcome unknown (`dispatch.went`) — SEALS the run (`claimed`): it is never restarted for his new words, which follow it as the next batch (a restart ran the act again); sealed, it acts no more and says no line while his voice is open or words of his it has not read wait (`hold.floor_his`): its reply waits, and the next batch answers with it in view —, and a deadline with its exit on every wait — swept by the clock's turn. Half a thought is not answered: after a voice closes with no sentence mark (the provider says so, as a boolean) the batch waits a moment before it may run (`nonterminal_start_ms`); after one with a mark the run starts at once. A ready reply goes out `complete_grace_ms` (1 s) after the close of the batch's last voice entry, whatever the marks or the model read of his thought (INI-080 change 1); if his voice comes back on any device that contributed, within the grace, the reply is never said and both travel together. A batch does not start while his voice goes on WITH WORDS from the close of its last piece (it rose within `nonterminal_start_ms` of it, or the piece was cut by its length): the next piece joins it, up to the monologue's ceiling — a thought said in pieces is one turn, however long each piece (`Inbox._chained`); a voice with no word, or one that rose later, holds it only the short bound. While a reply waits for his voice, a verbatim shortcut does not act: the model answers his next words, reading both. A `no_reply` the model reads as incomplete (`complete: false`: something is missing) closes silent only after `incomplete_grace_ms`, waiting for his rest; the field never holds a reply. A silent close that waited looks for his voice right before closing, as a reply does before sealing. The graces only bound each other in one order — complete ≤ incomplete ≤ the hold for his voice — and `Config.misordered()` names the pairs out of it, for the host to refuse. A voice that cut our line and brought no word resumes that line once, from the last word heard. A reply that waits for his voice dies when he says something new: its text is never said nor shown to the model, and the run of the new words reads both parts together and answers once (an acted run's words ride into it as one line of history, its act never redone); a rise with no word holds the say but cuts no run, only his first word does. |

Ports (`ports.py`) are the seams to the outside: `Clock`, `Telemetry`, `Model`, `Tools`, `Memory`, `Mouth`, `Owed`, `Tasks`,
`Store`, `Words` (the host's fixed lines, and the cover line: `cover`), and the host's door before the model (`Route`, whose `shortcut` hands the manager a verbatim phrase's declared call) and for an event (`Events`). `Owed.arrived` lists the lines owed without taking them; `SayOrder.origin` tells the host's mouth where a line came from (a `cover` answers nothing). An act's receipt may say `sound` (`ports.SOUND`: what it started is something he hears): the reply of a run whose last act said so is written, never spoken. A control by id with no handler here (without `Tasks`, cancelling a task too) is refused when it is accepted.
A run reads a WINDOW, never the account's history: the open items by state, the newest entries, lines and
interventions, the newest evidence — each one indexed query on `zaelar.db` (measured flat: p95 0.2 ms with 6000
exchanges, 0.6 ms with 60 000). An idle conversation opens no write transaction: its timer looks by reading, and
writes only when something changes. Every write of `conv_meta` (the lease) goes through the exclusive transaction.
From SQL a row's fields are read with `json_extract(row, '$.field')`.

Two stores keep the same contract: the package's in memory (its tests) and the host's on `zaelar.db` (`nucleo/conversation_host/store.py`, rows `conv_rows` + `conv_meta` of schema v12, through `memory.api.conv`). The host runs the conversation in a thread of its own, with its own event loop: entries are handed over to it, its timer and an hourly prune run there, and it is the only writer of those rows. A transaction is exclusive on the shared connection: inside it no other store can be reached. The prune drops what is final and old, never a row in course. A transaction inside another
is refused at once; a reader that sweeps reads by state (what is in course), so nothing is archived to keep a table
small. A new owner of the account recovers what a dead one left — a dequeued batch back to the queue, an effect left
`submitting` as `submission_unknown`, and a voice it was hearing ended incomplete (`restart`), so its run asks again.

## The invariants

I1 an effect rests on a sealed intervention · I2 every final word belongs to one intervention · I3 a sealed
intervention — or one whose request is final — never changes · I4 a discard says its text and reason · I5 one writer
per account, fenced by an epoch · I6 every accepted envelope ends accounted · I7 the model always sees the core tools
and nothing runs it did not ask for · I8 a read, or a local act through its one reservation on the person's entries, is all that reaches the tools ·
I9 every request closes exactly once, within its liveness — counted from the close of the last entry of his that travels in its batch: waiting for him to finish a thought said in pieces is not stalling.

## How it is tested

Domain 13 of `tests/run_testmap.py`: one node per contract (13.1–13.34), each seen red with its mechanism disarmed.
The three wide checks: **P3** (13.22, 2,000 seeded random conversations in the gate; 13.26, 100,000 on request) judges
I1–I9 on what each case left, with crashes, hangs, lost acks, forged producers and races thrown in; **P2** (13.20)
replays recorded sessions as tokens and scores the boundaries whose evidence is firm; **P8** (13.23) kills the process
at every transition of a sentence and of the reservation, and restarts on the same store.

## Observability

A turn's `flow end` is the conversation's (`cat: conversation`, never the `flow` kind's default), with the real steps
its run made — its reads, its acts and its answer, never the run's own repair steps — and the tasks it opened (the
declared `task_acts`). A run's acts run in its turn's trace, so an errand it starts carries the order's flow. An event's
run opens a trace of its own with its origin; it is a flow only when it did something, and one with nothing to do is
counted apart (`discarded`), like an ear's discard (`turns.py`).

A run's `command` events name what it did beside its order: `cover` (the line said while it worked, with the tool it
covered), `cover_skipped` (chosen too late), `arrived_said` (lines owed its answer carried) and
`cut_waiting` (cancelled where it waited, superseded or held).

Seven kinds, `conv_ear`, `conv_inbox`, `conv_run`, `conv_ledger`, `conv_effect`, `conv_mouth`, `conv_close`
(`telemetry.py` is the only source of labels), in the observer's `conversation` family. Every event carries its
cause, owner, epoch and refs, and every event is in a flow: a turn's trace is its request's root intervention, a run's events carry the trace it started with (a request answered in another's batch closes in that run's flow), a line owed carries its key, a stop the line it cuts, a control by id what it references. The test observatory's brain screen paints
a conv flow with its own stations (`CONV_STATIONS`), and `python -m conversation.replay <signals> --events <file>`
produces a flow for it to read.

## Not done yet

The package runs for his text and his voice (the only path). It READS, STOPS and carries out the canvas and panel
acts, a widget's `direct` actions (music and video included), his tasks (every act that leaves is one, a message
included), the agent itself and a widget's life, and his network.
