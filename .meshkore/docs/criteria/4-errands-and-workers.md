# Criteria 4 · Errands and workers

One section of the standing rules of the engine. How to read and change a line: `README.md` in this folder.

- **CRIT-E1 · The TASK is the unit.** One durable row per errand; the worker reports or the pulse demands it; a
 task is born from four sources only, never from a loop having a tick. — since 2026-09-27 · nodes 3.82, 3.83,
 3.84, 2.18.
- **CRIT-E2 · There are no task lists**: several things asked at once are several independent tasks, and no door
 opens a list; an unfinished list found at boot is archived with its steps. — since 2026-11-21 · nodes 13.159,
 13.160.
- **CRIT-E3 · Resources pinned, reasoning open.** A worker's prompt carries formulas, resources and ways of
 solving, never a script; a fix shaped like the scenario is scaffolding (change one word of the request: does it
 stand?); in doubt it is a RESOURCES problem. — since 2026-08-20 · nodes 2.82, 4.32 ·
 `.meshkore/docs/architecture/zaelar-brain-worker-doctrine.md`.
- **CRIT-E4 · The rungs, cheapest first**: a declared widget action, then the network (an agent), then the
 browser, which is the LAST resort; a delivered hunt is not re-hunted; one widget per errand, the browser inside
 its process entry in the processes panel (V2-822). — since 2026-09-21 · nodes 2.43, 4.109.
- **CRIT-E5 · A report is a DOCUMENT**, and a fast listing pass serves the turn or hands off with its sheet inside
 its budget — a turn is never left mute. — since 2026-09-29 · nodes 4.143, 2.43.
- **CRIT-E6 · An errand's answer to a third party is a worker task under its mandate**: the errand's own task resumes
 with the inbound as its re-brief and the mandate on the session; what leaves crosses the worker's exit door, which
 reads the mandate (`exit_gate.under_mandate` → `mandate.covers`); a reply it does not cover asks him (CRIT-C10). No
 turn of its own writes to the party. — since 2026-11-23 (was 2026-09-13: a no-tools turn the engine sent from) ·
 nodes 2.1092 · `nucleo/errands/watch.py`, `nucleo/errands/mandate.py`.
- **CRIT-E7 · A worker's endpoint comes from its spec or the provider chain**, never from the inherited shell; a
 worker never depends on ONE provider. — since 2026-09-19 · nodes 2.82, 4.27.
- **CRIT-E8 · A parked errand is still the errand.** The dedup compares against the errands waiting on his
 yes/no as well as the live ones; a repeat folds into the parked one, the yes carries what he added, and the
 brain repeats the QUESTION, not the work. — since 2026-09-29 · nodes 2.182 ·
 `nucleo/dispatch/confirm.py`.
- **CRIT-E9 · Every request that acts is ONE row, and it ends in a verdict of the one vocabulary**
 (`nucleo/circuit/verdict.py`): its endings are `met` (its end state was attested), `unmet` (attested false after
 its grace, or no tries left — corrected out loud when he ordered it), `unverifiable` (nothing readable could say),
 `undeclared` (the action declares no end state) and `cannot` (nothing could act). Each value declares once whether
 it delivered, its rank, the row state it leaves and its event; a non-ending (`started`, `asked`, `skipped`) never
 settles a row, and every settle emits with the row's trace. A later op never improves a failed row; a worker's
 verdict comes from `circuit.close`; the prompt's recent state reads these rows, facts
 only. An inline row carries its spec, and a live one left by a previous boot is judged once from it (`met`) or
 closed as interrupted, silently. — since 2026-10-28 · nodes 2.194, 2.196, 2.198, 2.829, 3.105, 3.106, 3.113 ·
 `nucleo/circuit/verdict.py`, `nucleo/circuit/` (`settle`, `spec.py`, `ledger.py`), `nucleo/request/model.py`.
- **CRIT-E9b · A relaunch is judged by its commission's end state, and a state true at birth proves nothing.** Every
 relaunch that carries a `task_uid` (provider failover, context handoff, stall restart, rate retry, harness retry)
 passes `ledger.opened` → `spec.born`, which takes the end state and its `tries` from the task ROW — never from a
 field each caller must remember to copy. A NEW commission born on a sheet another commission filled (inherited by
 the continuity decision) whose end state reads that sheet and is already true (`met_at_birth`) is never attested as
 met — `unverifiable`, never «met and verified»; an idempotent order on its own card and `existing` stay met. — since 2026-11-02 · nodes 2.1001 ·
 `nucleo/circuit/continuation.py`, `nucleo/circuit/spec.py::born`, `nucleo/circuit/ledger.py::opened`.
- **CRIT-E9f · «Met» only when the row ends, and the end state is the request's.** A worker row's end state is
 attested ONCE, when its ending is judged (`circuit.close` → `settle`); the pulse never reads it mid-run, so a card
 that fills while the worker works is progress, never a verdict. An errand's end state comes from the request (the
 escalation's readable clauses) or from the worker at checkpoint 1 (`cli.report goal`, which becomes the row's spec
 with its `tries` kept); an unreadable clause is dropped, never rewritten into a card's state; a presence-only spec (a card
 not empty, visible, a bare collection: `spec.presence_only`) is never born as a row's end state, from the
 escalation, the inference or the worker; and the inference is not offered a card's emptiness. An open spec says «not met yet» when what is missing changes, not at every read.
 The ending is judged on what the errand DELIVERED (2026-11-17): a results surface that keeps no row, or a worker that
 reported it kept none, is `unmet` with the reason (`breadth.delivered_nothing`), however true the card's end state
 reads — a search attempt is not a delivery. It is read after the brief's own gap (the judge's next step is what a
 relaunch carries), only for a worker that said it delivered and a sheet somebody DECLARED (`surfaces.guessed`: a
 sheet derived from the kind is where an errand that acts lands too), and an emptiness the breadth judge called
 enough is the answer. —
 since 2026-11-05 · nodes 2.1351, 2.185, 2.1792 · `nucleo/circuit/__init__.py::tick`, `nucleo/circuit/spec.py`,
 `nucleo/circuit/breadth.py`.
- **CRIT-E9c · An act that LEAVES the machine is done only when the world's echo of it lands.** Every action that
 declares `external.send` declares either a `done_when` or a `done_when_unreadable` reason. A send's end state is a
 NEW row of what left (`expect: added` over `mensajeria.sent`, `queued` false): an older message with the same words
 and a row still in the queue are not it. The mouth reads a queued send as `started`, never `met`; an act that leaves
 with no end state to check settles `unverifiable` (never `undeclared`, which says «It is done.»); no echo past the
 grace is said as unconfirmed, never as failed. No connector tells the model a send happened — the echo settles the
 row and the mouth says the verdict — a group's creation included: its success is the echo, never a connector note (2.1794). A send the card REFUSES never left: its row ends `unmet`, the mouth says the
 card's sentence once and no model runs again to correct it (V2-851 F2, door test at `data_ops.dispatch_and_report`).
 **Every order a widget queues to a connector has a receipt, and the receipt is its end state** (V2-919 M3): the
 order opens its outbox row by `ref`, the connector's echo bound to that `ref` settles it `sent` and its failure
 (`msg.send_failed`) `failed` with the reason; «the connector reports it» is a readable receipt, never a
 `done_when_unreadable` reason — and checkpoint 1 is never relaxed for an act with no readable end state.
 — since 2026-11-04 (the receipt rule 2026-11-16, node 2.1784) · nodes 2.1008, 2.1784, 2.1794 · `nucleo/circuit/verify.py`, `nucleo/circuit/baseline.py`,
 `nucleo/circuit/__init__.py::tick`, `widgets/effects.py`.
- **CRIT-E9g · An act that filled none of its slots is refused only where its effect can be seen**: at the widget
 funnel, one that declares `fills` is refused before it runs; any other turns its `ok` into `slots_unfilled` only when
 its card's view did not change — but an act that declares `done_when_unreadable` keeps its handler's answer (a view
 that cannot see the effect cannot deny it), never promoted: its verdict stays the circuit's `unverifiable`.
 — since 2026-11-11 (the unreadable keep 2026-11-26, V2-950 F D3) · nodes 4.474, 4.619, 4.660 · `widgets/empty_act.py`.
- **CRIT-E9v · A field that declares its values takes one of them, never the default in silence.** An action's
 `types` may declare a value set (`{field: [values]}`, no other words for them): case, spaces and hyphens are
 insignificant (`field_types.coerce` writes the declared value), and the contract refuses a value the set does not
 hold, naming the field and its values (`undeclared`, the one rule that also refuses a field an irreversible act does not read, node 4.701), so the caller calls again. An empty value is absent.
 — since 2026-11-27 · nodes 4.671 · `widgets/field_types.py`, `widgets/contract.py::undeclared`.
- **CRIT-E9k · A reference in a key the act does not read is refused, never answered by the act's fallback.** When the
 key that names which row an act works on (`refs.id_field_for_action`) arrives empty and a key the act does not declare
 came with it, the same rule (`undeclared`) refuses before anything runs, naming the field and the keys the act takes,
 so the caller calls again; the focus or a «not found» never answers for a reference spelled under another key. Keys a
 widget's code reads and its manifest does not declare only go down (ratchet).
 — since 2026-12-06 · nodes 4.759, 4.754 · `widgets/contract.py::undeclared`.
- **CRIT-E9d · A send reaches the person his words name, or it asks.** When a call names nobody (`reply {n}`), the card
 answers who it reaches (`recipients_of`, read by `on_his_behalf.who_of`); a person his words do not name, and not
 the conversation open on a visible card, makes the send ask. «He named this recipient» has ONE reading
 (`acts.message.is_his`): the whole name in his words, or a word of his that the directory gives to that person
 alone. A feed (status, broadcast, channel) is never a conversation, at the ingest door and in an older store.
 A worker's act has ONE source of question, its exit door (`exit_gate.leave`): the rule «in his name, to somebody he
 did not name» is one of the door's own (`exit_gate._for_him`, for an act that stays on the machine; whom a mandate
 reaches is the mandate's reading, `mandate.reaches`), read once — 2026-11-25: read beside the door, after it, it
 wrote «an act he did not ask for» over a call the door had already asked about.
 — since 2026-11-04 · nodes 2.1009, 2.612 · `widgets/mensajeria/consent_hooks.py`, `nucleo/on_his_behalf.py`,
 `nucleo/acts/message.py`, `connectors/messaging/ingest.py`.
- **CRIT-E9e · A recipient he never said goes back to his word, and the card asks.** A call whose `contact` his words
 never name (the model's «Odila Varn» for his «odile») carries his word instead (`acts.message.his_recipient`, on
 every data-op), so the card asks which and keeps the answer. Our own «which one?» — the reply names two or more of
 the people his word reaches — is a question, and is kept like the card's (`message.asked_which`, asked at the voice
 turn's end when nothing acted). The question he hears names the closest ones (`say_args`); a draft held for his review
 brings its card (`present.mount`); a send whose echo lands after the turn is said sent (`circuit.SENT`).
 — since 2026-11-04 · nodes 2.1010, 2.1008 · `nucleo/acts/message.py`,
 `nucleo/circuit/__init__.py`.
- **CRIT-E15 · A collection put together for him is an errand, and it ends in the card that holds it.** The
 escalate question reads «put together several items chosen to fit what he describes» as background work and ONE
 named item into a list as inline (measured live, 22/22); a card that holds such collections declares the op that
 appends several items, mapping each to a usable one through its connected providers in priority order, and the
 end state it leaves (the music card's `add_tracks`); an errand whose end state is rows a card of his declares
 opens no empty sheet (`surfaces.own_card`); the worker delivers into the card its end state names, in batches.
 — since 2026-10-24 · nodes 4.263 · `widgets/musica/curated.py`.
- **CRIT-E16 · One errand, one card, and a resumed errand keeps it.** Starting an errand opens no card: its card is its
 deliverable (the sheet; its browser is told in the processes panel, CRIT-E21), opened when the surface is sealed or when the first rows
 land; when he must act in the page (a wall, a login) the errand's sheet is raised — opened then if it had none — and the
 browser's monitor card is only for a tab no errand drives or an errand whose deliverable is not a sheet; a refresh never
 restores an errand's tab beside its card. A resumed or relayed errand reopens the sheet of its DURABLE row (`task_uid`),
 never one named after the new boot, with what it had delivered still in it. — since 2026-10-26 · nodes 4.273, 4.109 ·
 `nucleo/errand_card.py`, `nucleo/sheets.py::row_sheet`.
- **CRIT-E17 · What a source did to one errand is known to the next, with a date, and it expires.** A wall
 (403/CAPTCHA/login), an extract with no named row, a provider's quota and a network agent's timeout, empty answer
 or rows are recorded per SOURCE (host, agent id, `search:<provider>`) by the door that observed them; the newest fact
 wins, a later success resets the repeats, every failure expires on its own clock (a repeat lives up to ×3) and the
 quota at the provider's stated reset. The worker's step 0 carries ONE dated line (≤6 sources) and nothing when nothing
 is current; it orders mesh candidates (a hard failure asked last) and never drops one. — since 2026-10-26 · nodes
 2.804 · `nucleo/workers/source_outcomes.py`, `nucleo/cli/nav.py::_note_source`, `nucleo/mesh_agents.py::_note_answer`.
- **CRIT-E18 · A network agent gets its own time, inside one budget, and only if it is operational.** The skill call
 waits the agent's declared latency ×2, never below 60 s nor above 90 s; one `serve` is bounded by one budget and a
 second candidate gets only what is left; an agent the Oracle or its card states is not online/operational is not
 asked, a learned route to it included, and silence is not a statement; a timeout names the agent and the seconds; zero
 rows with the agent's hint is `ok` with `agent_hint`, never a failure. — since 2026-10-26 · nodes 2.805 ·
 `nucleo/mesh_agents.py::agent_timeout`, `::_ask_in_turn`, `::_is_live`, `::_mark_empty`.
- **CRIT-E19 · What is pending is STATE, and what a widget holds is only shown.** His tasks are the queue's, listed by `#n`
 in OPEN (`conversation_host/open_block.py`); the rows a widget holds for his word are declared by the widget itself
 (`pending_rows`, such as a draft held for his OK), read by ONE reader (`nucleo/pending_work.py`) and listed beside
 OPEN by id (`conversation_host/memory_read._open`) as information: no act of the manager's runs one — acting on
 it is a task like any other (a held draft is sent by `send_draft`, through its worker's exit door; 2026-11-25: the
 manager's own resume act ran a held send with no worker). A browser card's title is the errand's name (`navegador.tasks.set_title`). A task
 that WAITS (for his answer, a worker, an echo, a time, an event) is `state=waiting` on its row with what for, since
 when and its question; a restart keeps it waiting, and only its deadline or his answer moves it. — since 2026-10-26
 (rewritten 2026-11-21, INI-078 L1) · nodes 2.807, 2.1014.
- **CRIT-E20 · An errand's process moves with the worker, in ONE place.** Every recorded line, declared plan and step done tells the processes panel (`sheets.notify_process` → SSE `task process`), never a card; the record carries the worker's own plan and how much of it is done — its words, never steps the engine invents. — since 2026-10-27 (V2-820, moved to the panel by V2-822) · nodes 3.141 · `nucleo/sheets.py`, `nucleo/workers/reports.py`.
- **CRIT-E21 · An errand opens only its deliverable; its progress lives in the processes panel.** When the errand's surface names a card (`surfaces.deliverable_card`: the results sheet for `lista`/`item`, the document for `informe`, the viewer for `imagenes`), a show of any other card that comes from the errand — its worker's `show_widget`, or a search filling the errand's sheet — is refused at the canvas door (`circuit.not_the_deliverable`, read from the Request's surface, never the worker's words) and told as a `step` event instead; the worker is answered with the way through — read it without opening it, deliver into the deliverable; reads and writes are untouched. An errand told by voice or done silently (`voz`/`silenciosa`) opens NO card — only one its own end state (`done_when`) names; a question answered inline is no process at all (its request row is `kind=inline`, off the board, the count and pending work). The results sheet has no process tab: its Results tab carries the loader while the errand works and the errand's page shows on it only when the page needs HIM (a wall, a login, a question); the document card shows «being created» (or «not written» when the errand ended without it) and points to the panel. The running process's entry in the processes panel — the desktop's tab and the phone's menu — paints ONE record (`GET /api/tasks/<id>/process`, `nucleo/process_view.py`, derived from the live registry): collapsed, the plan around its step (✓ ▸ ·); expanded by him, the whole plan, the page and its capture, the harvest and the narration newest first; in both, its LAST line says what it waits on him for (signing in, blocked with no window, the page). «Proceso» said to the results sheet opens that panel through the sheet's own `tab` action. — since 2026-10-27 (every door: 2026-10-28, refactor2710-15) · nodes 3.143, 3.144, 4.310, 4.311, 4.312, 4.143, 2.893 · `nucleo/circuit/__init__.py::not_the_deliverable`, `nucleo/acts/canvas.py::apply`, `nucleo/process_view.py`, `frontend/app/components/ProcessEntry.js`, `widgets/results/widget.js`, `widgets/documento/widget.js`.
- **CRIT-E22 · Where a browser window for him can open is ONE answer, read by everything that offers one, and «nowhere» blocks the process.** `nucleo/browser_window.reach`: a GRAPHICAL SERVER this process can reach (an X/Wayland socket that answers — the env's, else a desktop session's, whose DISPLAY the headed launch is given; a window-server session on macOS; a non-service session on Windows) → the window opens here and the process watches it; none → only through a connected daemon that DECLARES `browser.auth` (registered by its transport, never guessed); neither → a sign-in he must do BLOCKS the process (`needs_input` + `blocked: no_window`, not failed, no question open). The voice catalogue offers `authenticate_web` only where `reach` is non-empty; a wall note names no login (a worker driving the tab owns the wall and the conversation is only informed); the browser agent promises no manual sign-in; a headed launch that fell back to headless is labelled headless and its sign-in is blocked like «nowhere»; he is told that without the daemon it cannot continue once per run, by voice and in the chat. A login wait ends with its task (any ended state clears `awaiting_login`), with its tab, or after `NAVEGADOR_LOGIN_TIMEOUT` (the task fails); every ending but a sign-in closes the window and resumes the other paused tasks, never the one that needed the login. — since 2026-11-02 (V2-835) · nodes 4.314, 4.350, 4.351, 4.352 · `nucleo/browser_window.py`, `widgets/navegador/tasks/announce.py`, `widgets/navegador/owner_login/`.
- **CRIT-E23 · The count of running processes is one number on every screen.** The desktop's bar and the phone's dock mount ONE component (`ProcessCount.js`) reading ONE number (`store.liveProcessCount`: his live commissions from the engine's board, moved by SSE `task` events and re-read from the board when a process starts or ends); hidden at zero; a tap opens the processes view. — since 2026-10-27 (V2-822) · nodes 4.313 · `frontend/app/components/ProcessCount.js`, `frontend/app/core/store.js`.
- **CRIT-E24 · One request, one errand, one sheet.** What he adds to an errand parked on his yes is kept with it (`absorb_refinement`, at the switchboard and at the dispatcher's dedup) and relaunches nothing; a listing that is an open flow's request said again lands in the sheet its errand id names (`sheets.sheet_of_flow`, `open_flows.join`); a new hunt is an errand born before it runs and its sheet is that errand's (`errand.born`, CRIT-E26), which the worker never opens fresh; a launch folded into a parked errand gives it its sheet or closes the duplicate. — since 2026-11-02 (V2-843) · nodes 2.1002 · `nucleo/acts/search_sheet.py`, `nucleo/dispatch/listener.py::_absorb_into`.
- **CRIT-E25 · Who owns a surface is measured before it is enforced.** The turn's own fast pass signs a box no errand owns as the turn's (`turn:<trace>`, arbiter `turn-owned`), never as a task's; every show at the canvas door and every turn write into a sheet is recorded in shadow (`owner` events, read by `/api/observability/shadow?kind=owner`) with its would-be owner (`errand:<uid>` when an errand's row owns it) and the violations per class — non-owner show/write, duplicate open for one joined request, orphan, a discarded turn's launch, a fragment as an errand's goal, the flow door and the dispatcher disagreeing. Nothing is refused on it yet. — since 2026-11-02 (V2-844 F0) · nodes 2.1003 · `nucleo/acts/surface_owner.py`, `nucleo/acts/search_sheet.py`, `nucleo/acts/canvas_arbiter.py`.
- **CRIT-E26 · An errand is born in its turn, with his whole request.** Where a turn decides an errand — a new hunt before its fast pass runs, any escalation at the portal — its durable row is written (`starting`, off the board, by one ordered writer) under the uid that also names its sheet; nothing mints a box under a counter id of its own. Its request is the joined request of a turn that arrived CUT (a sentence his barge-in left unanswered, joined with what he said next — `turn_marks.cut`) when the door's words are only that turn's tail — the literal tail, or words with no content of their own (`errand.whole_request`); never a subset rule, never for one part of a turn that asked for several things. The dispatcher's row for it is that same row; a first-rung delivery closes it, a hand-on that did not become a worker of its own forgets it, the pulse forgets one nobody adopted. — since 2026-11-02 (V2-844 F1a) · nodes 2.1004 · `nucleo/acts/errand.py`, `nucleo/circuit/ledger.py`, `nucleo/acts/search_sheet.py`, `nucleo/acts/search_sheet.py`, `nucleo/dispatch/listener.py`.
- **CRIT-E27 · Whose his words are is decided ONCE, by the conversation model; nothing routes a request a second
 time.** Nothing reads his words before the model (`conversation_host/routing.HostRoute` keeps the batch and takes
 none): with a process open, the model reads it in OPEN and his words reach it only by its `task_say(#n)` (CRIT-T3);
 what the model commissions with `start_task` is NEW — one call per thing he asks — and is born through the one errand
 gateway (`acts.errand.escalate_to_slowbrain`). Behind it the dispatcher's own dedup still asks whether an escalation
 is the errand already running (`nucleo/dispatch/dedup_flow.py`). An EVENT has its own door: an inbound message or
 mail, a due job, a worker that ended or asked is a request whose origin is its source (`nucleo/events`, one topic per
 source, one subscriber — the pulse's pump), and `nucleo/events/route.route` answers one of three, in order — a row
 waiting for it or the claimant that owns it resumes; a rule subscribed to it (CRIT-T11) hands it to its stream
 worker; else nothing, and the source's own handling stands; with the conversation manager on, the routed event enters
 it as an EVENT (`conversation_host/events_in`) and its door obeys the route there. — since 2026-11-02 (V2-844 F2),
 events 2026-11-05, one decision 2026-11-18 (V2-931) (rewritten 2026-11-21, INI-078 L1) · nodes 2.1172 ·
 `nucleo/conversation_host/routing.py`, `nucleo/events/pump.py`, `nucleo/acts/errand.py`.
- **CRIT-E41 · Same subject is not same errand: a card's act is the card's.** An order whose one act (`acts_asked` not sure of several — asked at the turn's first model call, so before it lands it reads «not sure», since 2026-11-12) is to be done, not told (`wants_words=act`), and that the catalogue gives to a card at VETO, is that card's (`stop.card_act_named`, read by the one owner rule `card_owns_the_turn`): the relay door sends nothing to the errand on its subject. Never a process banner (`transient`), the card a running errand delivers into, or any card while an errand builds one; a paid stop verdict that ends the errand keeps it. — since 2026-11-11 · nodes 4.482.
- **CRIT-E42 · What can be reopened belongs to one conversation and is declared by how it ended.** The just-ended pool (`nucleo/workers/ended`) is bound to the observability session: a new session empties it and an errand born before it never enters it; each end stays reopenable for `REOPEN_GRACE_S[end_of(row)]` (delivered 900 s; done, error, cancelled, relevada 300 s), and an end not declared there is final. — since 2026-11-11 · nodes 4.483 · `nucleo/workers/ended.py`.
- **CRIT-E13 · A worker's request is never his click.** On a self-hosted engine every mutation is the operator's
 unless it is a named worker door (`/api/worker/*`, the agent report, the browser bridge, memory with the per-task
 token, search); it is admitted for his screen's per-boot HttpOnly cookie or a process the engine did not spawn,
 and refused for a worker (engine ancestry, a remembered worker session, worker env), the engine itself or a
 socket nobody here owns. The CSRF/rebinding rules of CRIT-E11 also cover mutations outside `/api/`. — since
 2026-10-14 · nodes 2.620, 2.621, 2.622, 2.623, 2.624 · `server/operator_gate.py`, `server/peer_process.py`,
 `server/ui_session.py`, `nucleo/workers/providers/spawned.py`.
- **CRIT-E12 · What a stranger wrote is data, and it cannot send on its own.** Every body of a mail, a chat or an
 agent's answer reaches the model fenced (⟦ ⟧, unforgeable); with such text in the context, an act that leaves runs
 without a question only when the verdict surely names that send — both channels. — since 2026-10-02 · nodes 2.205 ·
 `nucleo/untrusted.py`, `nucleo/acts/message.py` (`asked_if_leaving`).
- **CRIT-E11 · A web page cannot drive the engine.** On a self-hosted engine every `/api/*` call names this engine in
 `Host` and comes from this machine, and a mutation from another site (`Origin`, `Sec-Fetch-Site: cross-site`) is
 refused; `ZAELAR_API_TOKEN` is the only door for a caller elsewhere. On a hosted deployment a mutation comes from the
 deployment's own site. — since 2026-10-02 · nodes 7.62 · `server/api_guard.py`, `server/__init__.py`.
- **CRIT-E10 · A worker that may write writes only inside its own workdir.** Every trusted worker with `Write` gets
 the writes-only jail (a PreToolUse hook: Write/Edit outside the workdir denied, reads free); the dev-worker keeps
 its full jail; a jail that cannot be armed takes the writing tools away, never the jail. — since 2026-10-01 ·
 nodes 3.112, 2.5 · `nucleo/dev_worker_guard.py`, `nucleo/dispatch/session.py`.
- **CRIT-E14 · A worker reaches its own engine behind session admission.** Where every request must carry a
 session, a loopback call to one of the worker doors (`operator_gate.WORKER_DOORS`) is served without one — each
 door verifies the worker itself; off the machine, or to any other route, the session is still required
 (`server/ingress.py::is_own_worker_door`). — since 2026-10-24 · nodes 7.77.
- **CRIT-E28 · An errand that delivers into a card leaves ONE reference box on his chat wall.** Decided at the
 dispatcher's single door by the sealed surface (a card-naming surface draws it; told/silent, a child errand, an
 arriving event or a cluster peer do not), drawn at the START so a half-done errand keeps it, updated in place to its
 ending, and every errand leaves `artifact opened|skipped` on record; a report is kept (library file + the task's
 copy) and the box reopens THAT deliverable through the one reopen door. — since 2026-11-08 · nodes 2.1635, 13.165,
 4.413 · `nucleo/chat_refs.py`, `nucleo/docsheet.py`.
- **CRIT-E29 · The daemon's acting routes answer only this computer.** `grant · revoke · pick · start · pair` on `/api/daemon/*` refuse a caller that is not on this computer, whatever token it presents; `status` off this computer never names a folder (V2-575 P1) — since 2026-11-09 · nodes 7.98 · `server/` daemon proxy.
- **CRIT-E30 · A sign-in window opens on the local daemon only when it declared `browser.auth` (measured) and this engine has no window of its own.** The daemon reports a COUNT of new cookies, never a cookie; with no daemon the reach is byte-identical (V2-575 P2) — since 2026-11-09 · nodes 7.97, 4.414 · `widgets/navegador/owner_login/daemon_link.py`, `daemon/browser/`.
- **CRIT-E31 · A daemon release is verifiable by a third party.** Each build signs its `SHA256SUMS-<suffix>` with a Sigstore keyless signature (the release workflow's OIDC identity) AFTER `release_names.py` rewrites it, verifies the bundle against its own identity before upload, and attests the build provenance of exactly what the sums list; `release_names.py` leaves no older signature behind. `get.sh`/`get.ps1` verify the bundle against `…/daemon-artifacts.yml@refs/tags/` when `cosign` is on PATH and refuse a bad or MISSING signature; without it they check the hash and say so in one line (V2-575 P4) The one-line installers never go on past a check they could not make: the signed update manifest is verified ALWAYS, on macOS and on Windows, and an install that cannot check it (no verifier, no manifest, no signature, no key) stops with nothing installed. — since 2026-11-09 · nodes 7.99, 7.156· `.github/workflows/daemon-artifacts.yml`, `daemon/packaging/`.
- **CRIT-E32 · The 🖥 screen is the daemon's settings, and every field it reads has a «not known» face.** Five cards in order — status · folders (the first granted is the default; Documents is suggested with none) · browser (polled every 2 s only while `browser.state` is `downloading`) · pairing (a one-time code with a running countdown; `relay_not_available` or no `relay` in the status hides it; loopback is «already linked») · tunnel (consent text; the switch per CRIT-E37) — each painted from `/api/daemon/status`, a missing or wrong-typed field drawn «not known», never an exception or a raw key; the install wizard ENDS on this view and does not close itself; the 🖥 icon is green on `relay.connected` or a local daemon that answers (V2-575) — since 2026-11-09 · nodes 4.415, 4.417, 4.418, 4.419, 4.432 · `frontend/app/components/DaemonSetup.js`, `frontend/app/components/daemon/`, `frontend/app/services/daemon.js`.
- **CRIT-E33 · A remote caller never names a directory on his disk.** A relayed `browser.open` loses `profile` before the handler runs (the window opens on the daemon's own profile); an unknown op is an error, a `deadline_ms` is honoured, a result over 20 MB is refused, and `bye revoked` forgets the relay credential (V2-575 P3) — since 2026-11-09 · nodes 7.104 · `daemon/relay/dispatch.py`, `daemon/relay/client.py`.
- **CRIT-E34 · A session leaves only from the daemon's own profile, for one site.** `browser.export_session` returns the registrable domain of `site` and nothing else, at most 2 MB, refuses a window open on any other profile and reads no other browser; the audit names the domain and counts. The engine re-filters to that domain on import (V2-575 P3) — since 2026-11-09 · nodes 7.105, 4.420 · `daemon/relay/session_export.py`, `widgets/navegador/owner_page.py`.
- **CRIT-E35 · From his phone no sign-in window opens anywhere.** `browser_window.reach("phone")` is nowhere whatever the display or the daemon; the sign-in blocks as `phone` and the errand's own question says to open the agent on a computer (V2-575 P3) — since 2026-11-09 · nodes 4.420 · `nucleo/browser_window.py`, `widgets/navegador/owner_login/authenticate.py`.
- **CRIT-E36 · The daemon updates itself only with bytes the publisher signed for, and a failure changes nothing.** It installs only from an `update-manifest.json` whose minisign signature verifies against the committed `daemon/update/PUBLIC_KEY` (or a `next_key` a verified manifest announced) and whose `tag` is the release it was found on; the downloaded asset must match the manifest's size and sha256 (and, with `cosign` present, the signed sums), the staged file is re-hashed before the swap, and on macOS the new bundle's signature must verify (same team on a Developer-ID install). Any failure → `state = failed` with the reason in `/health.update`, the installed program's bytes unchanged; `ready` is reachable only through `downloading`; never backwards (V2-869 §4) — since 2026-11-09 · nodes 7.110 · `daemon/update/`.
- **CRIT-E37 · The release signs what it has an identity for and says what it skipped.** Developer ID + notarization (macOS) and Authenticode (Windows) run after the smoke test and before the sums, each only when ALL its secrets exist, else a «unsigned: identity secrets absent» notice and the ad hoc build as before; the update manifest is written over the published names, agreeing with the signed sums, and minisign-signed when `MINISIGN_SECRET_KEY` exists (unsigned otherwise — and refused by every client); the workflow reads no secret outside the agreed names (V2-869 §5) — since 2026-11-09 · nodes 7.111 · `.github/workflows/daemon-artifacts.yml`, `daemon/packaging/`.
- **CRIT-E38 · The egress tunnel never reaches a private address.** Every destination is resolved ON THE DAEMON and EVERY address it returns must be public (loopback, RFC 1918, link-local, ULA, CGNAT, multicast/reserved, and any v4 embedded in a mapped/NAT64/6to4 v6 refused); one private answer refuses the name; the socket connects to a checked address, never to the name again, and the peer is re-checked; names that only exist inside his network (`localhost`, `.local`, `.lan`, `.internal`, `.home.arpa`) are refused before any lookup; ports 80/443/8080/8443 only; a per-site token bucket; an audit line per host and hour with counts and bytes, never a URL (V2-836) — since 2026-11-09 · nodes 7.121 · `daemon/security/egress_guard.py`, `daemon/egress/connect.py`, `daemon/egress/ledger.py`.
- **CRIT-E39 · The egress tunnel needs HIS switch, on his computer.** `config.egress.enabled` is off by default and on only with a recorded consent (a file edited to `enabled: true` reads off); it is switched from the tray or the screen of an engine on the same computer over loopback — never by a relay command; `egress.offer` is refused `egress_disabled` while off; `hello` carries `egress` only while on; switching off closes the tunnel and every stream at once and the switch is re-read for every new stream. An engine away from his computer shows the state and says where it is switched (V2-836) — since 2026-11-09 · nodes 7.122, 7.125, 4.432 · `daemon/config.py`, `daemon/egress/tunnel.py`, `daemon/http/routes.py`, `server/daemon_api.py`, `frontend/app/components/daemon/cards.js`.
- **CRIT-E40 · Without his tunnel the engine's traffic is byte-identical to before.** The engine's Chromium (navigator and search) launches with `--proxy-server` and its direct fetch with a proxy ONLY while a tunnel is up; with none the launch args and the fetch are the old ones. The tunnel exists only on an engine with an instance id, `ZAELAR_TUNNEL_ORIGIN` and a relay; its dial is admitted by its own token (`<instance>.<secret>`, ≤ 10 min, verified in constant time by the instance that minted it, 4401 otherwise), replayed by prefix on a shared hostname, with no cookie; a WebSocket there is admitted only on its allowlist (V2-836) — since 2026-11-09 · nodes 4.431, 7.123, 7.124 · `nucleo/daemon_egress/`, `server/daemon_tunnel.py`, `server/ingress.py`, `widgets/navegador/owner_page.py`, `search/browser.py`.
