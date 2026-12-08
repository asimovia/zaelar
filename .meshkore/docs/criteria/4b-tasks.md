# Criteria 4b · A task

One section of the standing rules of the engine. How to read and change a line: `README.md` in this folder.

A request the conversation manager identifies as work is a TASK: one row, one Brain Worker resumable by id, one writer
of its ending. The manager keeps the conversation; the row is what both read.

- **CRIT-T1 · The row is the task's state; the worker session is a cache.** Every task is ONE row of `tasks` with
 what it waits for and how it resumes: `session_id` and `cwd` (a harness resumes by id but keeps no working
 directory), `waiting_for` (`user_answer | worker | send_echo | time | event:<topic>`), `waiting_since`, `deadline`,
 `ask_id` + `ask`, `playbook`, and the trace of the turn that opened it. A task that waits is `state=waiting`; a
 restart keeps it waiting, never buries it. A resume never resumes blind: the session is relaunched by its id in its
 stored cwd with a re-brief built from the row (`nucleo/cli/worker_api_resume.rebrief`). «How is it going?» is read
 from the row; the worker does not wake. A worker that dies without finishing leaves its place and is resumed by id
 once. A worker is named by its row from birth: the dispatcher stamps the row id and registers the record before its
 first act, and every line about it is keyed by the row, never by the boot-local number. A later ROUND of a task (a
 relay: a new session, a new session id) is still that task: it wears the row's name, never a second one
 (`dispatch/prepare._row_name`), and works in the row's folder (`workdir.for_task(rec.uid)`, boot-stamped once), so
 it finds the files the first round wrote; two rows never share a folder. The processes panel shows ONE chip per
 row: a session that ends relayed keeps its chip lit and the row's next round inherits it; with two relays in the
 air nothing is adopted and the live board settles it by row. — since 2026-11-05 (a row's rounds 2026-12-03) · nodes
 2.1012, 2.1014, 2.1030, 2.1111, 2.1356, 3.255, 4.741 · `nucleo/circuit/ledger.py`, `nucleo/workers/workdir.py`,
 `frontend/app/core/process-chips.js`,
 `memory/tasks_store.py`.
- **CRIT-T2a · The playbook is the worker's; checkpoint 1 is held by the harness.** The conversation model routes and
 talks: it never picks a playbook. The worker's brief carries the playbook catalogue (each with its end state) and the
 engine's suggestion; at checkpoint 1 the worker names its playbook (`report playbook`) and records a readable goal
 (`report goal`, refused with why when it is prose, a card's mere presence or undeclared). An act that leaves the
 machine — a send, an agent call — is refused until checkpoint 1 is closed; a `message` also needs its end state on
 the row. Reads are never held. There is ONE catalogue: `meeting`/`booking` (a conversation that ends on his agenda)
 are names in it — not offered to a worker sent to do the job on a website — and the name the task gave rides the send
 that can open a follow-through, so the errand born from it inherits its kind; no word table over the objective
 decides it. — since 2026-11-05 (one catalogue: 2026-11-07, V2-859 T562) (rewritten 2026-11-21, INI-078 L1) · nodes
 2.1357, 2.1351, 2.60 · `nucleo/workers/prompts/playbook.py`, `nucleo/workers/exit_gate.py`,
 `nucleo/errands/playbooks.py`.
- **CRIT-T2c · The deliverable sheet declares what an end state reads.** The results sheet — the card every search
 errand delivers into — declares its `items` (read from its view, listed only), so a worker's goal on it is readable;
 a sheet INSTANCE (`results::<sheet>`) declares what its card declares and a rows clause is read on THAT sheet, never
 the base card (`widgets/rows.declared`, `verify.check_clause`); the goal door's refusal names what each card the
 clauses name declares — a fact from the manifests, never an example to copy; and every command a help text names
 is one the worker can run (`python -m nucleo.cli.widget …`, never an alias no module answers to: measured
 2026-11-06, 18 reads of the sheet's grammar held for an approval nobody could give). — since 2026-11-06 ·
 nodes 2.1358 · `widgets/results/manifest.json`, `widgets/rows.py`, `nucleo/circuit/spec_declares.py`,
 `nucleo/circuit/verify.py`, `nucleo/cli/report.py`, `nucleo/cli/widget.py`.
- **CRIT-T2d · The brief shows the shape the end state takes, and names each bridge with its argument.** The
 playbook block carries the grammar's SHAPE (`spec_declares.SHAPE`, one constant the goal door's help reads too;
 placeholders, no value a worker could copy) and what this playbook's deliverable card declares, from its manifest
 (`playbook.DELIVERABLE` → `spec_declares.said_of`), in the session's language; every bridge subcommand the block
 names whose parser requires a positional carries its placeholder (`cli.mem recall "<…>"`, `cli.report plan "<…>"`).
 Measured 2026-11-06: with only the prose «DONE WHEN» beside `report goal`, every first goal of eleven errands was
 prose and refused — a round trip and a late checkpoint 1 each. — since 2026-11-06 · nodes 2.1359 ·
 `nucleo/workers/prompts/playbook.py`, `nucleo/circuit/spec_declares.py`, `i18n/genesis/*/voice.json`.
- **CRIT-T2b · A message is a widget action its manifest gives to a worker: one circuit, no owner of its own.** Two
 paths only (operator, 2026-11-22): the manager's ONE declared call, or the worker. `reply`, `send_to`, `send_draft`
 and `forward` declare `external.send`, so `classify` makes them ESCALATE — work, named to the manager without fields
 (C16); `start_task` alone opens the task, with the request the model words and his words kept as heard. Its worker finds the person by what already
 exists (`find_contact` over `widgets/contactos/who`, `widgets/refs.py`) — only `match: one` is a person to act on;
 several, partial, none or `deduced` (people his memory points at when no row carries his word: a deduction never
 authorizes, INI-084, node 2.1913) is a question naming them, never a pick — and the exit door enforces it in code: `find_contact` notes on the task how it resolved each person, and a send whose recipient the task only deduced is asked, naming her, whatever rule would release it (E1, node 2.1914); one deduced person goes straight to that question, led by whom his word was taken to be, and his yes to it makes the word his on her card when the word is his and named one person — two people are never bound, his pick among them settles only the task (E2/R3, node 2.1917) — and composes the text from his words; the send's confirmation is its step (C4: his rule, his own words
 on the task, else it is asked ONCE, at the exit door, through the one asker — C13, C14), with the person, the channel and the text that will leave (a draft sent by name reads the draft's:
 the card's `confirm_values`); it leaves through the card's own act, and its row ends on the connector's receipt
 (`request/send_receipt`): an order with its own outbox row is read off THAT row, by the `ref` its answer carries
 however many doors wrapped it — the order is named when it is ACCEPTED (the card's read-only answer mints the `ref`
 and the backed route queues it to the owner under that name, in its own field `order_ref` — never the payload's
 `ref`, which is the card's composer's Send; group acts too: `mensajeria/answers._named`,
 `widgets/server_api._route_backed`, `contract.ORDER_REF`) —, and that row is its end state — the act's declared `done_when` only for an act with
 none (2026-11-25: a name he spelled his way kept a sent message unconfirmed). The worker drives it from start to end
 (operator, 2026-11-25): it asks, takes his answer and runs the act; the conversation only hands his words over. A
 message the worker reaches mid-errand is the same act through the same door. — since 2026-11-22 (rewritten; the V2-938 owner `nucleo/send` deleted) · nodes 13.185 ·
 `widgets/actions.py`, `nucleo/conversation_host/acts_widget.py`, `nucleo/cli/worker_api.py`,
 `nucleo/request/send_receipt.py`.
- **CRIT-T2e · Who runs a widget action is read from its manifest: `external.send` ⇒ a task.** `widgets/actions.classify`
 is the one reader: an action that declares `external.send` (outright or by its event type's effect,
 `effects.spec_leaves`) — and therefore a `done_when` — is `ESCALATE`, and the conversation manager's `widget_action`
 never runs it: it answers that it is a task and the model opens it by `start_task`, through the one errand door
 (`acts_tasks._start`, the request it words, his words as heard and `first_act` = the act's NAME, never the call's
 fields, C16), and the prefix never lists its type among the acts held (`prefix.held_acts`); its Brain Worker resolves the people, asks at its exit door
 (C14, by the type's level), acts by the declared action and ends by `verify` over the `done_when` (`settle`). The door asks every lane the act
 leaves by — the worker's and the one its manifest declares (`lane`: an invitation's) — BEFORE any question, and an
 act already taken out — by THIS row (its end state on the row names the act, durable: `exit_risk.taken`) or, for one
 that is not a message, by another task of his (`exit_risk.elsewhere`: still open and following its receipt, or
 ended done and met — a failed or unverifiable one blocks nothing; named by its #n, and this task ends saying where)
 — is never run again: awaited, or done once its `done_when` holds; another act with the same clause,
 or a message before, is not it, a
 message he repeats is a new one — save that the card's queue, the last step every send shares, never takes the
 same words or files to the same chat twice inside its own window (`outbound.queue._same`, `prefs.same_send_s`: the
 second order answers with the first one's ref; what he types himself is his to repeat) —, unreadable means no prior check. The end its exit door writes with the REAL call
 (`send_receipt.record_end_state`), like a playbook's own end, declares itself held (`replaceable: false`) and wins
 (`spec.held_by_its_act`): neither the end inferred at birth nor the worker's declared goal replaces it. An end state may
 also declare a RECEIPT its row needs (`receipt: <slot>` — a build's install): the verdict reads it for ANY row
 (`spec.receipt_owed`, written after the row began), and such a row is judged by that end alone, never as a search
 (`breadth._built`). What a SHIPPED widget declares — `template`, the data it `offers`, the `engine:<module>` its data.py
 imports — is read only off its folder (`widgets/paths.shipped`), never a list of ids; a new widget's row is born with no
 id cut from his words, and its first draft names it; with its question open, his words reach that task by `task_say(#n)`, never a
 second task; only an act that leaves rides as `first_act`. Every
 other action runs at the manager: `FAST`, or `confirm` → his yes on its row (C13). A message is one of these tasks
 (CRIT-T2b). An act that leaves has ONE consent door: it declares no `confirm` and carries no friction of its own (no guess from
 its prose); its exit asks by its event type's level, and the call is still judged by the one
 rule (a missing fact, a radius beyond what he named, his rule for its class: `action_mode_now`, `runner=False`). It
 names a leaving type of the one vocabulary (C11: `calendar.rsvp`, `messaging.autoresponder_on`); one that acts in his
 name over other people asks by it; a `lane` is declared only by an act that leaves. An explicit `escalate`
 that does not leave stays refused to a worker. — since 2026-11-22 (INI-078) · nodes 2.1825 ·
 `widgets/actions.py`, `widgets/effects.py`, `nucleo/conversation_host/acts_widget.py`, `nucleo/conversation_host/prefix.py`,
 `nucleo/cli/worker_policy.py`, `nucleo/request/send_errand.py` (the worker's method for that act).
- **CRIT-T2 · `circuit.settle` is the only writer of an ending.** `done | failed | cancelled` is written for every row
 — worker, inline, list, mirror — by `nucleo/circuit.settle` and nothing else; the move is said ONCE as a `task_state`
 event {task_id, state, writer, trace}
 and the bus topic `task.ended` {task_id, state, trace} (what the row left behind subscribes to it). The worker never closes its task: it asks `verify` through the bridge, which
 returns the circuit's verdict on the declared end state and writes no state. A stream's row is not ended by one
 item's run: it rests. A task ends for three causes only: its `done_when` met (verified), his stop (voice, text or
 the list's cancel button: `POST /api/tasks/{row or session id}/cancel` → the worker told, `settle(cancelled)`,
 one line), or a hard failure with its reason — never its age: no wall-clock budget, no «stop or keep
 going?» (the 15 s sign of life stays). — since 2026-11-05 · nodes 7.91, 2.1013, 2.1096, 2.1350, 2.1354, 2.1355 ·
 `nucleo/circuit/__init__.py::settle`, `nucleo/pulse/workers.py`.
- **CRIT-T3 · A question for him is durable, and what he says about an open process reaches it through ONE door.**
 Whoever asks — a worker through the bridge, a door's consent ASK on an inline act — goes through ONE asker
 (`nucleo/circuit/asker`): the row waits for `user_answer` with an `ask_id`, the act it retains is the row's `ask`
 artefact, and one `ask` event puts the question on screen with a way to answer. A screen answer carries its `ask_id`
 (`POST /api/tasks/{id}/answer`, 409 when that question is not open). Nothing routes his words before the model
 (`conversation_host/routing.HostRoute`): the model reads what is open — the queue's tasks by `#n`, each by what it
 DOES, its state, a running one's last note said as the note of a task NOT finished (V2-950 A2, node 13.167 — never
 its delivery), and a waiting one's question word for word with its declared answers, a question open on something
 else by its key, and our own last question (`conversation_host/open_block.py` over the board
 `switchboard/board.open_processes`) — and his words about a process's MATTER go to it only by the model's
 `task_say(#n)` — one task, several, or every one waiting on a question (`all`: «yes to all», the same act with more
 than one destination) — through the one delivery door (`switchboard/act.deliver`), as he said them and unread: a waiting
 question takes them at its answer door (C13), a parked STEP of a running process (its browser's click gate) is
 approved or refused by a bare yes or no (its declared answers) or its button — any other sentence goes to its worker
 as his next words and the step itself lapses unrun after `NAVEGADOR_CONFIRM_TIMEOUT` (300 s): a longer yes does not
 approve a step today —, a start question keeps what it did not take as part of the errand
 (`_absorbed`), and a running worker takes them as his next words; a remark about the assistant itself is no
 process's (`task_say`'s declared purpose). After handing them over the manager only acknowledges: `task_say`'s receipt
 says `started` and `says: cover`, and an answer whose acts only handed his words on is the cover line alone — said at
 the tool's seam, or as the reply when it did not sound — never the model's words about a task it did not read
 (`conversation/manager/cover.handed`, node 13.171). A task OPENED is handed over the same way (2026-11-25:
 `start_task`'s receipt says `cover` too): an answer that only opened tasks or passed words on is the catalogue's
 acknowledgement, never prose about the task («it is going out», «I'll tell you when it leaves») — its worker tells
 him the rest; with another act or a read in the same answer, the model's reply stands. A question holds only the act it was asked for: a question of
 the worker's own never holds the send its row's question before it held (he asks to hear it → the worker calls the
 act again and the exit door reads it to him and asks). A question the pulse relays by voice is marked `said` on its durable
 entry as it is taken, like every mouth that says one: it sounds once, a restart never repeats it and one nobody
 answered never stands in front of a later one (`pulse/workers._next_relay`, node 2.1353). A stop ends a process — or every open one — through the row's ONE cancel door
 (`dispatch.control.cancel_row`, the screen's button: a running worker is told to stop, a queued one never starts, a
 waiting question is closed), by the model's `stop_task(#n | all)` or its stop of everything
 (`conversation_host/stops.py`), never as words relayed to the worker. A process whose worker has NOT started — the
 admission gate holds it — is listed as `HELD` (`switchboard/held.py`). Every batch the model decides leaves one
 `route` event with what it saw and what it chose (`conversation_host/route.py`). One answer runs its retained act
 once. The worker's process ends after asking and the answer resumes THAT session (CRIT-T1). — since 2026-11-05, the
 switchboard since 2026-11-17 (V2-931) (rewritten 2026-11-21, INI-078 L1, and 2026-11-25) · nodes 2.1030, 2.1110,
 2.1353, 2.1826, 4.359, 13.171 · `nucleo/switchboard/board.py`, `nucleo/conversation_host/acts_tasks.py`.
- **CRIT-T4 · A wait for his answer ends at his rule, said once.** A `user_answer` wait is closed by the pulse at
 `waiting_since` plus his period — a `rules` row, key `answer_wait_days`, default 7 from genesis at scope `global`,
 read over the path of the ACT the question holds (its event type, kept on the question when it is asked): the
 question of a messaging act waits ten minutes (the genome's row at that domain; a row of his there wins) —
 through `circuit.settle(cancelled)`, with ONE line by the out-of-turn mouth (in minutes for a wait shorter than a
 day); a rule he changes applies to the waits already open, and an answer that arrives past the row's deadline runs
 nothing (C13). A question that expired can still be confirmed: his words to that task by its `#n` bring the SAME task
 back (`reopen.on_words`) as what it was — its row read like a resumption, the call its question held in what the
 worker reads, his sentence on the row — and the worker sends on those words (C4). A number names its row for good:
 OPEN lists what ended in the last window, TIMELINE every ended task with its `#n`, and `task_say #n` resolves it
 whenever it ended (`tasks_store.task_by_num`). Until then the question stays on screen (shown again after a restart) and the turn's prompt
 reads it from the row, with since when. The row is the ONLY place a question lives: no gate keeps a registry or a
 clock of its own — the task gate and the card gate read and write what it asks on the row (C6, 2026-11-22). — since
 2026-11-05 · nodes 2.1015 · 2.1830 · `nucleo/circuit/waits.py::expired_waits` (re-exported by the ledger),
 `nucleo/pulse/workers.py`, `nucleo/dispatch/confirm.py::parked`, `nucleo/request/consent_ask.py::open_for_widget`.
- **CRIT-T5 · A worker that read a stranger's text asks before anything leaves.** Taint is PROVENANCE, not permission:
 every untrusted read a worker session does (a web search, a page, a browser page, an inbound message or mail, a
 network agent's answer) marks THAT session (`nucleo/untrusted.py` per session, read through `nucleo/workers/taint.py`,
 shadowed on the row so a resumed session still asks), never his voice. Every exit door a worker reaches — a leaving
 `widget_data` act through the message door, a network errand (`mesh serve`), a browser submit — is the durable ask
 while the session is tainted, unless the rules' mandate covers that act; his yes clears it. The taint reads WHAT
 leaves (V2-852 T08/T14): a provider query the outbound scan found nothing of his in (no redaction) and a click that
 sends no form are not exits that carry him, so a search keeps searching after reading the web. Every act the worker
 policy admits has an executor. — since 2026-11-05 · nodes 2.1091, 2.1092, 2.1093, 2.1094 ·
 `nucleo/workers/exit_gate.py`.
- **CRIT-T6 · ONE mouth, two entries.** In a turn the turn's mouth speaks the verdict (`nucleo/turn/reply`); a door
 that speaks while its turn is live says it through that mouth (`nucleo/turn/mouth`). Out of a turn everything goes
 through `nucleo/pulse/notices.notify`, with the task's `task_id` or a notice `key` — deduped, said by voice when he
 is there, else shown, pushed or owed. A question's identity is its `ask_id` (`ask:<ask_id>`, whatever door words
 it), and an owed question whose ask is no longer open is closed `answered`, never pushed or painted later. No product file calls the speaking primitive (`voice/proactive.notify`) but the
 mouth itself. A task matter goes to its row and that mouth, never as a note into the next turn's prompt. — since
 2026-11-05 · nodes 2.1070, 2.1071, 2.1173, 2.1353.
- **CRIT-T7 · No model runs over a reply already said.** One run per batch of his words, for every channel
 (`conversation/manager/run.py`: compose → the one fast model → tools through the gateway → say → close); its steps
 (reads, then the answer) are bounded by `max_steps`, and what the run's checks refuse (a figure its evidence does not
 back, an empty reply, an order written as words) gets ONE repair round BEFORE anything is published; once a line is
 said nothing re-runs the model over it, and a failed run's line is worded by the host in his language (`Owed.owe`),
 never by the model that failed. — since 2026-11-05 (rewritten 2026-11-21, INI-078 L1) · nodes 13.100, 13.18.
- **CRIT-T8 · A worker gets its method and the headlines, never the whole catalogue.** The brief is composed in the
 session's language as a stable prefix (the shell's rules, the playbook's nine checkpoints with `done_when`, one
 headline per family of the catalogue) followed by what changes per task, under a measured ceiling; a family's full
 set comes on request through the bridge (`python -m nucleo.cli.bridge catalog <family>`). Which playbook
 (`errand | message | document`) is read from facts the engine has — the surface and the mandate — never from
 words. His rules reach the worker as data; the door stays their only authoritative reader. A
 worker's harness never reads the host user's own config. The families are ordered ours → outside → browser: the
 first is our `search` (the search service; what can be PLAYED is the `musica`/`youtube` cards, never the web), and
 the network is asked first only for a capability none of ours covers (V2-860 F3, 2026-11-08). — since 2026-11-05 ·
 nodes 2.1151, 2.1150, 2.1095, 2.1634 · `nucleo/workers/prompts/playbook.py`, `nucleo/workers/prompts/catalog.py`.
- **CRIT-T9 · What a worker does is kept on its task, at the door.** Every act through the bridge — denied, asked, run,
 and the act his yes ran — records its artefact on the task's row and emits ONE `worker_act` event {task_id, session,
 act, door, outcome}; files a worker produces are slots of its row. The worker cannot produce a deliverable that is
 not recorded. — since 2026-11-05 · nodes 2.1096, 2.1097 · `nucleo/workers/task_files.py`.
- **CRIT-T10 · The errand kind is the model's call.** Which kind of errand a request is (`web | code | generic`) is
 the conversation model's own `start_task(kind)`, carried in the errand's context at full confidence
 (`conversation_host/acts_tasks.errand_context`) and read by `kind.kind_of`; without one (a cron relaunch, a resumed
 row) the errand is `generic`. A card rewrite his order did not make sure still parks his question at
 `dispatch._run_session` before any worker starts (CRIT-C4). — since 2026-11-05 (rewritten 2026-11-21, INI-078 L1) ·
 nodes 2.1170 · `nucleo/request/kind.py`.
- **CRIT-T11 · A rule that says «when X arrives, do Y» is a subscription, served by ONE stream worker.** His spoken
 rule is read once into an `on_event` row ({topic, match, do, may, if}) matched IN CODE on the event's declared fields;
 a pre-condition is a declared verdict, never code. A subscribed event goes to the stream's worker — one always-on
 session per stream (`stream-<name>`, a `mode=recurring` row that waits for its topic between items), resumed by id
 per item, one item at a time, with a budget per event, recycled after a bounded number of items, held while the agent
 is stopped, under the mandate the rule grants (CRIT-T5 for the rest). — since 2026-11-05 · nodes 2.1172, 2.1011 ·
 `rules/subscriptions.py`, `nucleo/events/stream.py`.
- **CRIT-T12 · A stream item, and an errand's answer, are worker tasks.** Every stream item takes the worker session
 under what his rules GRANT; an answer on an errand's conversation resumes the errand's own task as a worker task under
 its mandate (`watch._fire_wakes` → `worker_api_resume.resume_soon`). No turn of its own writes to the party: what
 leaves crosses the worker's exit door. — since 2026-11-23 (was: a bounded no-tools turn the engine sent from) ·
 ⚠ sin test (its tests left with the retired roads, ac140839a) · `nucleo/events/stream.py`, `nucleo/errands/watch.py`.

- **CRIT-T13 · A task lives until its own time, ends archived in place, and is reopened by his words a while.** An
 open task of the queue carries `lives_until` (his order's bound, or its owner's): past it, pending or waiting, the
 pulse archives it as expired and says so once; a running one lives on. An ended task keeps its row in its ending
 state with its outcome (never deleted; one memory pill names it). For the recent window (genesis
 `tasks.recent_window_min`, his rule wins) OPEN lists it by `#n`, and his asking for it again (`reopen_task #n`)
 relaunches the SAME task on its row at the head of its lane. Words HANDED to it (`task_say`) relaunch nothing: they
 come back as a find does — how it ended, from the row, `delivered: false` and the relaunch door named as data; among
 several destinations an ended one is `not_taken` (INI-083 N17/N18). — since 2026-11-21 (INI-078 #5; 2026-12-07
 N17/N18) · nodes 13.164, 13.169, 13.170 · `nucleo/queue/__init__.py`, `nucleo/circuit/reopen.py`,
 `nucleo/conversation_host/open_block.py`, `nucleo/conversation_host/acts_tasks.py`.

- **CRIT-T13b · A row nobody carries is an orphan, read by the same sweep.** The pulse's sweep of the queue
 (`queue/sweep`) reads, beside a row's life, its carrier: a running or pending row of a lane a live session carries,
 held by no session, with no owner waiting its turn and no sign of life within `orphan_after_s` (genesis), is said
 once (`queue/orphaned`). Every end the sweep makes goes through `circuit.settle` (never a bare signal), so what the
 row left is cleaned; an orphan is ended only while `tasks.orphans_end` holds — off for its first release (log only),
 then the flag goes — judged by its end state first and said once (`task_orphaned`); a pending one whose end state
 already holds ends `done` with no run (`done` is a jump from `pending`, the operator's yes of 2026-12-03, F1), once. — since 2026-12-03 (V2-941 Q1) ·
 nodes 13.255 · `nucleo/queue/sweep.py`, `nucleo/pulse/workers.py`.

- **CRIT-T13f · A task whose end state does not hold ends unfinished, and «go on» is that row by its number.** Whoever
 closes a row, a `done` while its end state still owes its receipt (an install, a booking) is archived failed with
 verdict `unmet` (`circuit.settle`, the one writer). `unfinished` is an ending declared with its window
 (`workers.ended.REOPEN_GRACE_S`, a day — inside the 48 h its working folder and a widget's draft are kept): OPEN lists
 it by `#n` that long, and his words to it reopen THAT row with what it made. A build or change is about the widget its
 call names by id; a request read alone binds none. — since 2026-12-06 (INI-083 N2) · nodes 13.262 ·
 `nucleo/circuit/__init__.py`, `nucleo/workers/ended.py`, `nucleo/queue/__init__.py`,
 `nucleo/conversation_host/acts_life.py`.

- **CRIT-T13c · His words to a task reach its row, whatever carries it.** They are written on the task's row first,
 always, with their author; a session of it takes them; with nothing carrying it (the sweep's own reading of a
 carrier) his words resume it by id and the new worker reads them — one relauncher: a row in its died-worker pause only
 gets them written; the engine's own note never relaunches a row; the row door is by id, never a phrase. A second
 session for a task already waiting leaves his words on the row and says so (`queue/left`). A redirected follow-up whose
 fast pass fails goes on as its worker. — since 2026-12-03 (V2-941 Q4a) · nodes 13.259 · `nucleo/dispatch/control.py`,
 `nucleo/dispatch/session.py`.

- **CRIT-T13d · An error around a state write is said, and never stops the rest; no end is left untold.** The boot's
 recovery and the rehydration take their rows one at a time, a failure said with its row; a task row that could not be
 written raises the console's alert while its worker still runs; the stopped agent's refusal is one door whose line is
 never dropped for want of a loop, and the reply is told it was not started; an orphan the sweep archives `done` says its done line once. — since 2026-12-03 (V2-941 Q4b) · nodes
 13.260 · `nucleo/queue/boot.py`, `nucleo/dispatch/listener.py`, `nucleo/pulse/workers.py`.

- **CRIT-T13e · His pause of one task is the wait for him; his «go on» resumes it by id.** A pause is reached only by a
 named task (`task_pause`, never a bare stop): its row waits for his answer with no question (that wait's period, line
 and sweep), its live session ends as the host's stop ends one (what it produced kept, nothing of an ending run). «Go
 on» puts it back and resumes it by id. Only a task of a lane a session carries, and never one that waits for something
 else. — since 2026-12-03 (V2-941 Q5) · nodes 13.261 · `nucleo/dispatch/control.py`, `nucleo/workers/session_finish.py`.

- **CRIT-T16 · A task for later is a task row with its act held, approved now, run then — any act.** An act cleared to
 run (no question, or his yes) whose call carries `run_at` is parked, never run now: ONE door writes a `mode=scheduled`
 row with the act on its artefact (every input resolved: the words written, the person named, his yes given) and ONE
 keyed clock derived from it; no widget or connector knows about time. A time it cannot keep (unreadable, past, beyond
 30 days) refuses the act before any question. At its time the row is claimed once and the act crosses the exit door
 under a record built from the row; what the door would run now must be what he approved, else — refused, recounted,
 an hour late, interrupted — it is not run and the row needs him (one notice, no question that expires). The same act at
 the same minute is one task. The clock fires with ⏻ off and, unclaimed, is never a reminder; the row is the registry
 (boot re-derives clocks). The manager never does now an act he wants later: it is a task. — since 2026-11-28 (V2-953
 #6; replaces the messaging queue's own `at`/`in_minutes`) · nodes 2.1894, 4.700 · `nucleo/circuit/later.py`,
 `nucleo/circuit/later_fire.py`.
- **CRIT-T17 · His own tap for later is the same task for later.** A card's own act that carries `run_at` (the
 composer's «Programar», any card) is kept at the widget action door through the one seam, approved by his HAND — the
 only door that writes that approval, and an approval the act's question at its time accepts; no other road can write
 it. The card never sees a time; its data carries its own live tasks for later (`_later`), and the board's one cancel
 ends row and clock. The row is named by what its act declares (to whom, by which channel, its first words); a time
 with an offset is that instant. — since 2026-11-28 (V2-955, on V2-953 #6) · nodes 2.1895, 4.714 ·
 `widgets/server_api._later_by_hand`, `nucleo/circuit/later.py` (`APPROVED`, `of_card`).
- **CRIT-T18 · One task has ONE number.** His errand's row is numbered when it is born (`ledger.born` →
 `tasks_store.numbered_at_birth`, the install's counter, never reused); the queue keeps that number when it adopts the
 row; the turn that starts it says that `#n` (`start_task`'s receipt), OPEN and his column list it, and it reaches the
 task after a restart. A task answers only to its `#n` or its uid (`acts_tasks.numbered`); the errand door's
 per-process id is never said and names nothing. — since 2026-12-07 (INI-083 N10) · nodes 4.744 ·
 `memory/tasks_store.py`, `nucleo/circuit/ledger.py`, `nucleo/conversation_host/acts_tasks.py`.
- **CRIT-T20 · Words to a row that waits on his answer reach it only as an answer.** The manager gives ONE verdict on
 his words to a waiting row (`task_say` `reads`: `answers` · `changes` · `neither`); the delivery door
 (`switchboard.act.deliver`) takes them with `answers` (its answer door decides), with `changes` (its worker redoes
 the act and asks again), or when they ARE one of the question's declared answers (by identity). With `neither`, or no
 verdict (doubt), nothing reaches the row and its question comes back to the model. A question with no declared
 options uses the same verdict. The row's state decides, never his words. — since 2026-12-07 (INI-083 N14) ·
 nodes 4.746 · `nucleo/switchboard/act.py`, `nucleo/conversation_host/declared.json` (`task_say`).
- **CRIT-T19 · A widget build ends by the cut it installed.** Its end state is the playbook's
 (`playbook.declared_end`, with its install receipt), whatever end the model wrote, and the receipt survives every
 cleaning of the end state. The install receipt carries what the door measured of the cut it installed
 (`criteria`, id → status), and that rules the row's end (`spec.by_receipt`), never the widget as it stands (the copy
 it started from, or another row's cut). A row that installed nothing owes its receipt: closed done, it ends
 unfinished. His no to the act that writes ITS receipt (the act's declared `writes`), said after the end was last born, withdraws
 it (`spec.withdrawn`): closed done, failed or cancelled after it, the row ends CANCELLED as his decision, the act he
 refused named (never done, never told unfinished — INI-083 N11-EN, N21); a no to another act of the row,
 or one a reopen left behind, withdraws nothing. HIS stop over a met receipt written in THIS run ends the row done
 (`stopped_after`, by him), told by that receipt and then «you stopped what was left»; an unmet receipt, none, or
 one of an earlier run leaves his stop as it was, and an unmet one is still told by its own sentence (N20). Two limits:
 (a) a receipt of this run with no criteria counts as met under his stop; (b) after a met install, a change asked in
 the same run and stopped before it lands ends `done`, and only the tail names what was not made. The receipt is read at EVERY close, before the state the
 closer brings, in one function (`spec_receipt.end`). An end whose clauses all go keeps its receipt. — since
 2026-12-07 (INI-083 N11, N20, N21) · nodes 4.745 · `nucleo/circuit/spec.py`, `nucleo/circuit/spec_receipt.py`,
 `nucleo/circuit/spec_names.py`, `nucleo/circuit/__init__.py`, `nucleo/workers/spoken_delivery.py`, `nucleo/cli/worker_api_widget.py`, `widgets/install.py`.

- **CRIT-T22 · An ended row that holds a checked draft is its widget's row.** His next words about that widget reopen
 it (`confirm.building` → `start_task` reopens it → `reopen.on_words`, same uid; an order, never a say), never a new row without the draft. No clock of its
 own: the draft's life is the row's end (`worker_api_widget.holds_draft`, the widget door that owns the draft). Who retires it at each end: installed → the install
 door (its receipt, written after the check); his no to the act that writes its receipt → the answer door
 (`spec.withdrawn`); unfinished → it lapses with that end's reopen window (`ended.UNFINISHED_KEPT_S`), its folder with
 the drafts' TTL; any other end → none held. A check past `CHECKED_KEPT_S` is re-checked, never rebuilt; within it,
 the reopened row installs on the SAME kept check (same folder, same revision). — since
 2026-12-07 (INI-083 N12) · nodes 4.748 · `nucleo/dispatch/confirm.py`, `nucleo/cli/worker_api_widget.py`.
- **CRIT-T21 · A receipt rules what its ending says.** Where the row holds the receipt its end declares, written after
 that end was born, the spoken ending is built on it: its end (met, or unmet) gives the outcome sentence and what its
 door wrote to be told (`tell`: met N of M and the declared text of each criterion left — never an id or a hash) gives
 the facts; the worker's report follows as context and loses on a contradiction. Without the model (off, or late) a
 receipt is said by its end in the sentence its DOOR named for that end (`tell.say`, a key of that door's own; the
voice only formats it), never the clipped report; with no criterion measured it says it is installed, never «0 of 0»;
an unmet one whose door named no sentence is said unmet (`circuit.gave_up` and what is left), never the report.
With no receipt of this end, the verdict and the report are
 said as before. Where its door named the sentence (`spoken_delivery.told`), that sentence, with its numbers, is the ONE source
of what the row says it did: the row's result (`circuit.gave_up` in front when no tries are left), its spoken ending as
written (never recomposed by a model that may drop the numbers) and its line in OPEN — so «how did it end?» has them
(pass 4). On a MET end the worker's report travels after that sentence, as context: the sentence whole and first, the
report bounded after it in the spoken ending, and the line in OPEN the sentence alone (`spoken_delivery.result`). No
reader of words decides a contradiction between them: the order is the rule, the receipt is never rewritten, and what
the report says is its playbook's (step REPORT: what the receipt does not say). — since 2026-12-07 (INI-083 N9,
N9-met) · nodes 4.747 · `nucleo/workers/spoken_delivery.py`,
 `widgets/install.py`, `nucleo/cli/worker_api_widget.py`, `nucleo/workers/session_finish.py`, `nucleo/circuit/__init__.py`.
