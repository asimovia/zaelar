# Criteria 2 · Consent — act or ask

One section of the standing rules of the engine. How to read and change a line: `README.md` in this folder.

- **CRIT-C1 · One consent rule.** A missing datum → ask for the DATUM; a doubt between two → ask which; a radius
 → ask (a selector that names a CONTAINER — a list, a group, a playlist — is a sweep, never «one thing»: its act
 declares `fans_out` and the card may count its rows, node 4.645); otherwise act. Genesis asks at `critical`; a spoken rule moves it in both channels, understood ONCE when
 written by one structured call (`rules/shape.py`: «pregúntame siempre antes» → `ask_at` sensitive, «no me pidas
 confirmación para los correos» → a gate at that channel's scope); every field is validated against declared data,
 removal is by id, and with no answer nothing is guessed into a gate. A question only clarifies WHAT he wants,
 never asks permission: when the verdict is sure of the order and its action at `consent.intent_act_at` (genesis
 0.6 since V2-886 D2, the operator's figure), the engine acts even if the model asked — below it the question
 stands. A verdict that disagrees with the model's call below the veto is a recorded doubt and the call runs
 (`verdicts.against_the_model`), never a «which one?». A question asking for a datum or a
 choice is DIALOGUE: it waits on its row like any other but is said in the conversation and never drawn as a card;
 only a question of consent (an act waiting for his yes) is a card (`asker.kind_of`, V2-886 D1). A clarify ends with
 its conversation: answered, it goes on; when his next turn surely answers none of the waiting questions (`none` at
 VETO) a clarify our last reply put closes, by its id (`circuit.asked_last`); unanswered past `clarify_wait_minutes`
 (30) the pulse closes it — each close cancels its row and says so in ONE `ask_closed` event, no line, never re-asked
 (`request/clarify_end.py`). — since 2026-10-26 · nodes 4.188, 4.185, 2.811, 2.1693 · `nucleo/consent.py`, `rules/shape.py`.
- **CRIT-C2 · A «yes» answers ONE proposal** and spends only that proposal's authority; an order that starts with
 «ok» is not a yes to a different pending action; every pending confirmation can be answered in words. A line
 that follows a question of OURS is his reply whether the verdict reads it as `answer` or `order` — the label only
 excludes (his own question, a comment, a complaint), it never licenses; one definition
 (`prior_line.answers_our_question`), read by the fragment guard and the stop. — since 2026-10-28 · nodes 2.156, 2.125.
- **CRIT-C3 · The agenda goes DIRECT.** Deleting or adding an item never asks; a bounded trash and `restore` put
 the row back in its slot (an appointment: `restore_meeting`, also for one skipped day or a series cut short); sweeps (clear or delete a list, clear all or a range) still ask. A row's content is
 never an order («add a task: buy bread» buys nothing): no word table reads it, an errand's class is the model's
 verdict. — since 2026-09-21 · nodes 4.206, 4.188, 2.238 · `widgets/agenda/data.py`.
- **CRIT-C3b · Two appointments of one title on one day are two rows.** Every verb that finds a row narrows by
 `currentTime` (its hour NOW), carried from an `item` that names its hour; still two at different hours with no
 conversation on one → the act asks with the hours, never the first in the list; a move that changes nothing refuses
 `no_change`; a moved row's line says where it was. A sure `corrects_last` onto ANOTHER row of the card's last act
 runs the card's own undo first (`undo_of`), once. — since 2026-11-12 · nodes 2.1725 · `widgets/agenda/edit.py`,
 `widgets/agenda/sweep.py`, `widgets/ref_day.py`.
- **CRIT-C3d · An edit that finds no appointment asks which.** Move, update, cancel and remind over a selector that matches no row — and every task edit or removal the manifest declares (`done`, `drop`, `snooze`, `not_now`, `update_task`, `delete_task`, V2-950 B1), with the list's rows — refuse with the «ask him which» mark (`widgets.contract.ASKS_WHICH`) and that day's appointments (else the next ones) as `candidates` (`edit.not_found`): no other act of that answer runs, never a retry with a looser selector onto another row. — since 2026-11-27 (V2-950 T3) · nodes 4.662 · `widgets/agenda/edit.py`, `widgets/agenda/actions.py`, `widgets/agenda/notice_actions.py`.
- **CRIT-C3c · A correction onto the other row is ONE unit, whatever the model emitted.** The card's last act being
 corrected is recorded at the door and one door question asks which kind of correction it is (`correction_kind`:
 another item · a different change · undo only, asked only on that turn); once the turn's acts landed the card's END
 STATE says what is still owed (`correction_owed`: the move back, the same move on the other row). A sure «another
 item» runs it through the same door; a card that cannot name the other row, or a verdict not sure enough to act,
 says only part was done — never a completion nobody attested. A move already put back is never undone again. —
 since 2026-11-12 · nodes 2.1727 · `widgets/agenda/edit.py`.
- **CRIT-C4 · Building or rewriting a card of his asks first**, at the one door a worker is lit
 (`dispatch._run_session`, `kind == code`) — only when the order is in DOUBT. The conversation manager's build act
 carries his SURE order as a fact of the errand (`kind.SURE`, `conversation_host/acts_tasks.py`) and that errand starts
 with no question (`kind.sure_order`) — and that fact is set ONLY when a bounded reader of HIS words of this turn
 (`request/asked`: the table's fast model, no conversation, no tools, the act's fixed description and the host's fields,
 never the model's text) reads them as asking for it; anything else, or no answer, asks ONE question, worded for him
 (`kind.asked`). The same reader gates `start_task`: work he did not ask for is ONE offer on its row
 (`confirm.remember_offer`), asked once, and his yes starts it (nodes 13.212, 13.250). The reader sees the END of his words (their last 600 characters), and a question about the ABILITY — whether the assistant can, with nothing concrete to do now — reads `unclear`: one offer, never a start; a polite order stays an order. Words of his that ARE a bare declared yes or no while a task waits on a question are an answer, never an order: `start_task` starts nothing (`no_task`) and they go to the task they answer (`task_say`); with no question waiting they are read as any other words (node 2.1899). A brief composed in parallel that arrives after he added to the task says that what he told the task since outranks it (`dispatch/prepare.LATE_BRIEF`). The cluster
 dev-worker is exempt. A start gate's question is on its row BEFORE it is said (`confirm.park`): his answer has
 somewhere to go from the instant the gate decides to ask. ONE act, ONE question: a send asks once, at its exit door,
 never also at its start (CRIT-C14). Whether it asks at all: the confirmation is a step the worker drives, in one order: HIS rule for that type and channel (`exit_risk.his_rule`: `allow` runs it, `never` refuses, `ask` asks — a row he wrote, never the factory's); then, below the level that asks even with a clear order, a sentence of HIS on this task the call cites (`confirmed_by`), which the door lets through only when the engine recorded those whole words as his on that row (the order, what he added, what he answered: `exit_risk.his_own_words`, no model; the sentence is kept on the door's event) — at or above it (money: `consent.always_asks`) no sentence confirms, only his yes to the question that held THAT act; else ONE question (operator, 2026-11-25:
 «send it without asking me» is the worker's to read, bounded by provenance — never a judge of the engine's). A send the engine took to its receipt is never judged unmet nor relaunched by its session's close
 (`send_receipt.owns_the_verdict`, `circuit._close`). The local ear's wake backstop never answers words the paid ear
 already delivered as a turn (`agent_events.heard_by_the_paid_ear`). — since 2026-09-23, narrowed 2026-11-17 and
 2026-11-18 (rewritten 2026-11-21, INI-078 L1; the yes said before its question retired 2026-11-25) · nodes 2.76,
 2.1170, 2.1826, 13.212.
- **CRIT-C4q · ONE live confirmation question per act, and one line when he answers it — any act that asks.** A
 question's identity is its act and its terms (`ask_trace.terms_of`); the row keeps one question at a time, so a new
 one over it SUPERSEDES the one before (`asker.ask` → `ask_trace.superseded`): said on the timeline, its card
 replaced on screen, its id refused by the answer door — no yes can reach a question whose terms changed. The SAME
 question asked again (same words, act and terms) while its row waits is the open one: `asker.ask` returns that id
 and every caller asks and binds by it (2026-11-24). His yes or no to a consent question never just vanishes: the
 answer door leaves ONE record line said to him, the language pack's own with no model («You confirmed with a yes» /
 «You said no», `ask_trace.resolved`), in the conversation and in the task's story (`process_view.add_line`), which
 the wall paints as a `record` row — the receipt's highlighted surface and accent edge, neither bubble, in both themes
 and on both shells (`shared-surfaces.css`, node 4.577) — and keeps in its place. A clarification is dialogue and leaves none. — since 2026-11-18
 (V2-931) · nodes 2.1808 · `nucleo/circuit/ask_trace.py`, `nucleo/circuit/asker.py`, `nucleo/cli/worker_api_answer.py`,
 `frontend/app/services/sse.js`.
- **CRIT-C4w · What the engine tells him is a FACT worded by a model, never a fixed sentence.** The engine decides the
 fact («the message is ready», «sent and confirmed», «could not be sent: why», «stopped»); `nucleo/wording.word` hands
 it to a small warm model with the voice's rules — one short sentence, different every time, about WHAT HE ASKED FOR
 in his terms, never «tasks», «processes» or «flows», nothing the fact does not state — and the language's own line as
 an example. The plain line is said only when no sentence comes back inside the line's budget: never silence. A line
 is worded off the loop that carries the voice. — since 2026-11-18 (V2-933) (rewritten 2026-11-21, INI-078 L1) · nodes
 2.1806 · `nucleo/wording.py`, `nucleo/request/send_receipt.py`.
- **CRIT-C4x · While something he asked for is being worked on and nobody is talking, he is told it goes on — and it
 is his to silence.** The pulse says one short worded line (`nucleo/pulse/still_on_it.py`: that it goes on, and the
 step the errand reported) after 30 s of silence since the last thing said in the conversation (his turn, ours, a
 filler, a notice — never bare voice activity), each line doubling the next wait up to 5 min, and after its first
 line only when the step the errand reports has changed; only while an errand RUNS (not waiting on him, not queued, not paused), with a live voice session and
 nobody speaking. It is a courtesy, never a debt: a line that could not be said is dropped
 (`notices.notify(ephemeral=True)`: not pushed, not owed, state `dropped`). The genesis style knob
 `still_working_lines` is a `voice` row of the rules table: a rule of his («no need to tell me you are still on it»)
 turns it off, and removing the rule turns it on again. An errand that has NOT started (held at the gate) is never
 told as «still on it» and nothing is spoken for it (operator, 2026-11-25): its row on his screen says it waits; and
 the turn's own facts say «NO HA EMPEZADO», never «stuck», so a turn cannot promise to relaunch what it cannot start. — since 2026-11-18 (V2-935) · nodes 2.1813 ·
 `nucleo/pulse/still_on_it.py`, `nucleo/style_policy.py::still_working_lines`.
- **CRIT-C4c · Every appointment he writes carries its notice**: a timed one ~2 h before, an all-day one at 09:00 that
 day; an asked `remind` wins; items synced from Google stay silent. — since 2026-10-10 · nodes 2.250.
- **CRIT-C4g · A loose reminder asks for what it lacks, and is «set» only from its row.** `add_reminder` declares WHAT it says and WHEN it rings as
 required: the card asks for the missing one (or both in one question, the pack's lines) and never fills a placeholder — a «what» that is only the
 notice's own name in any language (`agenda.notice_names`) is no what. «Set» is said only when the agenda's own row is read back (`done_when` over the
 card's `systemTasks`), never from the scheduler's ok. — since 2026-12-01 (INI-042 H6) · nodes 4.724 · `widgets/agenda/notice.py`,
 `widgets/agenda/spec_call.py`.
- **CRIT-C4d · A notice is a ROW and reaches him exactly once.** Every reminder, finished job and pending approval goes
 through `nucleo/pulse/notices.py`: voice when he is at a screen, Web Push to his devices when not, `owed` (retried, then
 shown on the next screen) when nothing could take it — the same `dedupe_key` never twice. A DEFAULT appointment
 notice that Google Calendar alarms itself is `covered` (read at fire time); an asked one goes up to Google as its
 own popup and is `covered` only once Google's read brings that minute back (V2-953), else ours. ⏻ silences
 the voice, never the push. Two appointments with the same words at the same instant share ONE scheduled notice (the scheduler's keyed door, `create(key=…)`, V2-953)
 (`agenda.reminders._schedule_reminder` answers with the pending twin), kept while any row still carries it. A notice
 AT the moment of the thing it announces is valid; only one after it is refused. — since 2026-10-25, twins
 2026-11-12, the bound 2026-11-26 · nodes 2.800, 2.801, 2.802, 4.271, 3.205, 4.646 · `nucleo/pulse/notices.py`,
 `nucleo/pulse/webpush.py`, `nucleo/pulse/wake.py`, `widgets/agenda/notice.py`.
- **CRIT-C4e · A named weekday that is today is TODAY** while the hour he said is still ahead (or he said none);
 otherwise the next one. One rule, `widgets/agenda/when.coming_offset`, read by the widget's date resolver with the
 act's own hour (add and move); the prompt's day list starts today, marked. A «next»/«que viene» weekday keeps its
 strict rule in the said-day guard. — since 2026-11-11 (V2-886 0c) · nodes 2.1694 · `widgets/agenda/when.py`.
- **CRIT-C4f · An action's end state is rendered over what the card STORES**, never over the call's raw words: a card's
 data module may declare `spec_call(action, payload) → (action, payload)` — the act whose end state the call owes and
 its values normalised as the row keeps them — and `nucleo/circuit/spec.render` reads it (`circuit/card_call.py`). — since 2026-11-11
 (V2-886 fila 5) · nodes 2.1695 · `nucleo/circuit/spec.py`, `widgets/agenda/spec_call.py`. Where the app declares
 `state`, a clause names `report.<field>` and is read from what its surface REPORTS on the screen it lives on, never
 from the order (`nucleo/circuit/reported.py`): a field the surface has not acked WAITS (the op's ending leaves it, and
 the mouth names it as asked — «On it: «title»», a bare ack «asked» — never «Done», `reply_receipts.unconfirmed`); nothing acked within `PENDING_S`, or no surface at all, settles `unverifiable` with the reason
 `no_ack` — asked, never done nor failed, no spoken correction; an acked contrary report is unmet only at
 `INLINE_GRACE_S`, and not corrected again when the app's own late tell said it. — since 2026-11-13 (V2-884 1b, A6) ·
 nodes 4.411, 4.520. A contrary reading of a report the surface made BEFORE the act was born is no verdict on it
 either: inside the grace it waits as asked (`reported.unheard`), and the mouth says the short asked line, never
 «it isn't on the widget, so it's not done». — since 2026-11-18 (V2-934) · nodes 2.1810.
- **CRIT-C4b · A worker never deletes a card.** Deleting is a confirmed act (a question on its row, the UI's Yes/No);
 a build is the task its row was born as, whatever its request mentions. — since
 2026-10-09 · nodes 2.620.
- **CRIT-C5 · An act that LEAVES runs only when the verdict backs it and its recipient is certain.** A send, a
 forward or a meeting invitation (`external.send`) runs when the verdict does not name another action; unbacked, it
 is DROPPED with a note to the model — never turned into a question, because the next «ok» would answer it. Its
 recipient is never a doubt: one he did not name (this turn or his last 15 min) is asked «¿se lo mando a X?», a
 spelling-only near contact is named back, never written to, and the engine never turns a draft into a send to
 somebody he did not name. When it was asked, the yes is HIS words (a plain yes, or the judge's YES), never the
 model's `confirmed=true` over a sentence about something else. A WORKER's send is never dropped or run on a reading of whose
 words named the person: it is asked, once, at its exit (CRIT-T2b),. — since 2026-09-29 ·
 The question names the person as he knows her (`directory.shown_as`) and the card carries its row's title
 (`asker.title_of`) — never a raw id, never «a process» (V2-886 D5). —
 nodes 2.730, 2.1691 · `nucleo/acts/message.py` (`asked_if_leaving`), `widgets/messages/outbound/`,
 `nucleo/request/consent_ask.py::declared_answer`.
- **CRIT-C6 · An action does not manufacture permission for its own side effects**; an act that
 needs his yes is asked by the worker that drives it, on its row, and his answer resumes that worker (the browser no
 longer asks by itself, 2026-12-03). — since 2026-09-18 · nodes 4.21.
- **CRIT-C7 · A transactional op never enters the task list** (deleting an item, sending a message); the list is
 for work that takes time and that he may come back to; its row ends only through `circuit.settle`. — since
 2026-09-21 · nodes 3.82, 2.1013, 7.91.
- **CRIT-C9 · A send held for his word is a ROW, and it is asked once, in one place.** A message he wants to review
 first is a draft of the mail card (a NEW one to a person: `draft` with `contact`, keyed by who it goes to); a send
 for later is a scheduled row (`send_draft` with `at`/`in_minutes`, shown on the card, `cancel_send` until it leaves).
 The send itself is a task (CRIT-T2b): his yes over one person and a text is asked once, at its exit door, never
 also on the card. A channel refines a send's class (`messaging.send_new@email`), so his rule for one channel governs
 that channel only, and his yes never clears his own «ask» rule for that class (`nucleo/consent.decide`). The
 confirmed act owes its declared end state (`send_draft.done_when`: a sent row for that recipient), so «confirmed» and
 «done» are judged apart. — since 2026-10-26 (rewritten 2026-11-21, INI-078 L1) · nodes 2.806, 2.807 ·
 `widgets/messages/held.py`, `nucleo/consent.decide`.
- **CRIT-C10 · Every act that reaches the real world reads ONE door, and his rules override its defaults.** A widget's
 act through `frontend.action_verdict`; a cluster message, an errand's reply and a worker's click through
 `consent.decide_act(class, channel)` — `messaging.send_new@<channel>`, `web.commit`, `payment.authorize`, defaults
 in genesis (each as it was before). A spoken rule that names a channel by the connector catalog's own vocabulary
 moves that channel only («no me pidas confirmación para mandar correos» → `@email: allow`); one that names none
 moves `ask_at`. An act that leaves and runs FAST by its manifest still stops on his `ask`/`never`. An errand
 replies only inside its mandate (`may: message`, its channels) — outside it the reply is a held draft row, inside it
 his channel rule still stops it. A held cluster send is one pending row; voice, chat and the Clusters tab resolve it
 through the same reader. A browser act asks nothing by itself (CRIT-C8b); the agenda's invitation is decided once, at the
 door. — since 2026-10-26 · nodes 2.808, 2.806 · `nucleo/consent.py::decide_act`, `nucleo/errands/mandate.py`,
 `connectors/meshkore/send_gate.py`, `widgets/navegador/click_gate.py::may_act`. A worker's
 `mesh serve` (the request to an agent that serves it) is a query to a provider, not a message: outbound scan, his
 `errand.mesh_serve` rule (never refuses, ask asks), then the taint on what leaves (asked after untrusted reads when
 the scan redacted something of his, unless a mandate names `mesh`); every outcome is a `consequence` event on door `mesh.serve` (V2-852 T14 · nodes 2.1400 ·
 `nucleo/workers/exit_gate.py::mesh`).
- **CRIT-C8 · A search is never gated as a charge.** No word table reads his request for money: an errand's class is
 the model's verdict (CRIT-C14) and the pay click is where money stops. The core guard reads whole words only. —
 since 2026-09-30 · nodes 3.29 · `nucleo/protected_core.py`.
- **CRIT-C8b · A browser act that commits him is stopped by what it IS, never by a word table and never by its
 worker's word alone.** Before EVERY act that can activate something (a click, a key, a choice, typing into an element — typing clicks it) the
 browser returns the FACTS of
 what it is about — the element, its form and where it sends, the page — and the decision model reads them among the
 vocabulary's declared types and «a step of the browsing» (`nucleo/jev.decide`); only a proven step runs as a step, an
 unsure reading is the stricter commit; a plain link, a form the page DECLARES sent by GET (its method, or with none its address — one with neither is
 sent by the page's script and is read), a control that only HOLDS a value (a place to write in, a choice
 in a list, a box to tick — until its Enter) and a key with nothing focused are steps by the page's structure and are
 not read: what is read is the act that activates. The tab is the task's: a session that continues a row (his answer, a
 relay) goes on in the row's tab. The worker may declare the act up front
 (`--commits web.commit | payment.authorize`). The one consent rule decides a commit with his rules; when it asks below the money level, a
 sentence of his on the task's row that the call cites is his yes, else the act goes back to the worker at once,
 who asks him one question and is resumed with his answer. When nobody could read the act (the decision model off or
 slow, the page unreadable) the door fails closed: it is a commit, whatever its driver calls it. What each act is (`consent.web_acts`), the policy of each type and the level that asks even
 with a clear order are the genesis's; a type at or above that level (money, `consent.always_asks`) is allowed only by his GRANT: the worker
 asks ONE question that names the act's type (`bridge ask --for payment.authorize`), the door that owns the type fixes
 its `ref` (the site the tab is on, `click_gate.asked_for`) — the worker never types it — and his declared yes to THAT
 question, kept on its answer row (`ask_trace.grant`), allows that {type, ref} once (`ask_trace.spend`); a yes to
 another question, to the start or to another site allows nothing, and a second payment asks again. Known limit: the
 AMOUNT is not bound to the grant. The browser never waits for him and never speaks to him. — since 2026-12-03 · nodes 4.21 ·
 `widgets/navegador/click_gate.py`.
- **CRIT-C11 · One vocabulary of events.** What arrives and what leaves is an event type `<family>.<act>` declared ONCE
 (`nucleo/events/vocabulary.py`), its channel and subject on the instance. The topics a rule subscribes to, the scopes a
 rule may name, the grants a mandate holds, the level a leaving class asks at when the caller measured none and the
 effect a manifest action carries by its class are READ off that table — a class the code names and the table does
 not declare is nobody's event (the ratchet fails by name). Every `decide_act` is one `consent` event on the timeline
 with the type, the verdict, the level and where it came from. `consequence.DOORS` stays the turn's own table of
 dry-run funnels. — since 2026-11-06 · nodes 2.1610, 2.1611 · `nucleo/events/vocabulary.py`, `nucleo/consent.py`,
 `rules/vocabulary.py`, `rules/subscriptions.py`, `widgets/effects.py`.
- **CRIT-C12 · His exception for ONE person is a rule, not a note.** The cascade has a `subject:<contact id>` rung
 between the act and the item (`subject:<id>` any act with her; `subject:<id>/<domain>/<channel|*>/<act>` one act): the
 shaper is handed the people his sentence names with their ids and writes «X without asking, except to Y» as two rows;
 a door passes the subject only when the recipient means exactly ONE person (the directory's one ranking, or the
 conversation's contact), and the `consent` event names it. A per-person note the model did not shape is said as
 kept-not-applied with how to say it so it applies, never «I can't». — since 2026-11-06 · nodes 2.1612 ·
 `rules/scope.py`, `rules/vocabulary.py`, `rules/shape.py`, `nucleo/acts/act_policy.py`, `nucleo/errands/mandate.py`.
- **CRIT-C13 · An irreversible act of a card waits for his yes ON ITS ROW.** A `confirm:true` data-op (or the one
 rule's ASK_CONSENT) is a durable question of the request's inline row through the one asker
 (`consent_ask.ask_consent`): its two answers are DECLARED candidates in the language (`answer_yes`/`answer_no`), the
 screen's two buttons. **Whoever drives the act reads the answer to its question** (operator, 2026-11-25). An
 inline row is a one-step act of the manager's and its question was asked by the manager's own mouth: the manager
 drives it: his words reach its row by `task_say`, as he said them — the call's `is` is a veto, never a pick (C13b) — and
 the turn waits for what ran and says it, from the answer door's ONE recorded decision (yes: the act's receipt and
 the `done` the act attests — its receipt's, else its row's verdict; still running or handed on, under way, and its
 receipt is owed once when it ends; never «done» deduced from ok; the same row asking again, its new question; nothing
 left to go, it already was so; no: nothing done; words that are not his yes to a one-step act of ours: nothing done and the act handed back, CRIT-C13b; no decision: the question again), never a cover (node 2.1885). A row a worker drives is the worker's: no reader of his yes exists. What reaches the row is
 his batch as he said it, never the model's `text`, through the one delivery door (`switchboard/act.deliver` →
 `worker_api.answer_soon`), and the ANSWER DOOR alone decides what the question held (`worker_api_answer.decision`,
 `refusal`): the screen's pick, or a reply that IS one of the two declared answers — while that question is the LAST
 one he was told (`circuit/asked_last.last`: its card or its spoken notice carries its `ask_id`; nothing known after a
 restart refuses nothing) and inside the deadline of its row's wait (`expired`: what a question held never runs late).
 Any other words decide nothing and reach nothing: the question stays as it was and comes back to the model with its
 two answers (`undecided`) — on a worker's row as on an inline one. Only the manager's verdict that his words CHANGE the
 held act (`task_say`'s `reads: changes`, a field of the act, never a reading of words) takes them to the worker that drives
 it, which redoes the act with them and asks again; another subject stays with the manager and the row is untouched
 (since 2026-12-05: words the door could not take had reached the worker as an answer). The card's button answers the same
 `ask_id`, and the yes re-runs the retained act through
 its own door once (`inline_ask.take`); his no cancels the row. A card's delete/restore, a cluster connect or held
 send and a parked errand's start ask the same way (`consent_ask.ACTS`, `dispatch.confirm._ask`); a question no row
 could hold is not asked (C6: no registry; ONE entry builds every consent question, `consent_ask.ask_consent`, node 2.1880).
 His EXACT answer — one of the two declared, whole — to the open consent question he was told last answers it before
 any model, by the host's route door (P6, node 2.1883) — ours or a worker's held act alike, by the one reader of a
 question's kind (`asker.kind_of`); a worker's own question is its dialogue, and his no is said as not done, in its own line (`said_no`, the language of his words), never as an answer that was lost,
 never covered (P6-ext, node 2.1887); anything longer is the model's, and decides only when vouched (C13b). His exact yes to a held act is said as that act under way (`acted_running`, INI-083 N3), never as done: the act's receipt or refusal says how it ended, and a question already delivered in this turn is never said a second time: a refused `task_say` gets it back as `already_asked`. The
 question is said by its GATE, as asked on its row and with its label, and the run ends: the model words nothing about
 an act that waits; our offer of work is an act too (`start_task` with `ask`), his yes starting it `offered` (P2, node
 2.1881) — its question the one the model words, the accepted exception (no manifest declares an offer). Every question card carries a ✕: closing it is his
 no — the row ends through his cancel door, once, never re-asked (V2-886 D7, `POST
 /api/tasks/<row>/asks/<ask_id>/dismiss`); a card sits under the turn that opened its row (the row's trace), never
 pinned at the foot of the chat (D6, node 4.359). — since 2026-11-06 (rewritten 2026-11-21, INI-078 L1; the model's
 pick and the reading of his yes retired 2026-11-25) · nodes 2.1613, 2.1616, 2.1624, 2.1692, 2.1826 ·
 `nucleo/request/consent_ask.py`, `nucleo/request/inline_ask.py`, `nucleo/cli/worker_api_answer.py`,
 `widgets/confirm_answer.py`.
- **CRIT-C13b · The model's yes is never his.** Only his words, as he said them, reach the question. A reply that IS one of its two declared answers
 (`consent_ask.declared_answer` over the row's two answers, no word table) is decided by the answer door. A LONGER yes decides only when three things hold
 (`consent_ask.vouched_yes`): his words START with the question's declared yes, the model's `is: yes` on `task_say` says they are a plain yes to that
 question, and no other QUESTION of ours came since — on ANY question DECLARED yes/no (a consent one, or one that declares the requirement it
 decides, INI-083 N16) — and the manager does not read a change in them (`reads: changes` leaves it undecided).
 `is` (`yes` | `other`, never `no`) is a veto, never a yes-maker: with `other`, or with no `is`,
 nothing runs and the mouth never says it went ahead (CRIT-CT18). What happens to the question depends on who stands behind its row. A one-step act of OURS
 (an inline consent row holding a card's own act, or a card's delete, restore or cluster act) has no worker to read his words, so anything that is not
 his proven yes is delivered as not confirmed (`consent_ask.unconfirmed` → `act.deliver(proven="no")`): the row ends `cancelled`, the receipt carries
 the act as `not_done` and no question, and the same turn acts on his words — structural, whatever `is` says; among several rows it is `not_taken`.
 An errand's start, a matter, a notice, a worker's row and an act that leaves keep their own readers: there the question is handed back by its gate,
 and free text at the screen's answer door stays undecided. A bare answer after a line of ours is not
 vouched: it may answer that line. Each yes taken this way is one event (`vouched_taken`). Accepted cost: a «yes, but…» the model reads as a plain yes
 runs the act. — since 2026-12-03 (INI-042 H2, E1; `is` as a yes-maker retired 2026-11-27, V2-950 P4) · nodes 2.1827, 2.1826, 2.1885, 2.1898 ·
 `nucleo/switchboard/act.py::deliver`, `nucleo/request/consent_ask.py`, `nucleo/conversation_host/acts_tasks.py`.
- **CRIT-C13c · A yes answers only the last question he was told — and heard before he spoke.** A bare declared answer decides a row's question only while it is the LAST line we delivered and his words BEGAN after it ended (`circuit.asked_last.last`): only the mouth notes a line, when it is delivered — a question created on a row, or reused, tells him nothing until its gate says it; ANY line of ours delivered after it displaces it — nothing reads whether a line asks (a mark misses an offer and fails open); words of his already on their way when it sounded are not its answer (the ear's onset, `asked_last.began`), whatever the turn (V2-950 P3: the same-turn rule went, the causality stays); accepted cost: the question is asked again; after a restart nothing is known and no question is the last one — it fails closed: his yes runs nothing, the question is handed back and said by its gate, and the screen's pick still names its question. — since 2026-11-27 (V2-950 C1, P3) · nodes 2.1828, 2.1826 · `nucleo/circuit/asked_last.py`, `nucleo/conversation_host/mouth.py::_ours`, `nucleo/conversation_host/turns.py::listen`.
- **CRIT-C13d · The same act asked again is one question.** An irreversible act of a card whose consent question already waits — same card, same action, the same fields its manifest DECLARES, compared without case (a loose key the model adds is not another act) — opens no second row: it reuses that question and notes it said in this turn (`acts_widget._ask` over `consent_ask.open_for_widget(wid, action, payload)`); another selector value is another question. C13c holds: a yes after a line of ours of another turn runs nothing, and a question said (reused or handed back) in the very turn now answering is not the last one — his words of that batch came before it, so a yes the model chains in the same batch runs nothing; the next turn's yes runs it once. — since 2026-11-27 (V2-950 C2) · nodes 2.1829 · `nucleo/conversation_host/acts_widget.py::_ask`, `nucleo/request/consent_ask.py::open_for_widget`.
- **CRIT-C13e · What he authorises is what runs.** The widget's own count of what an act takes (`radius`, read by
 `confirm_gate.count`) is the ONE count: 0 → no question, the act already is so (`done: met`); otherwise the question
 says it (`{n}`) and the row keeps it, a worker's row too; at his yes, read ONCE, both executors count it again through
 one `consent_ask.recount` before anything runs — changed, nothing runs and the same row asks again with the new count
 (`outcome: asked_again`); gone to 0, `outcome: already`. The count guarantees HOW MANY, not WHICH. — since 2026-11-27
 (V2-950 P5) · nodes 2.1886 · `widgets/confirm_gate.py::count`, `nucleo/request/consent_ask.py::recount`.
- **CRIT-C13f · The question names its facts.** Every door asks an act's ONE question (`confirm_gate.own_question`),
 built from what the act declares — its selector (`ref`), its `slots` (to whom — the whole name, the channel always —
 and with which text, cut at `SPOKEN_TEXT` and said to go on), how much (`{n}`) and when — in its own sentence
 (`confirm_q`, ES and EN; a send with no verb of its own says the one send line). A fact the call carries that cannot be
 named is no question: «which?» with the candidates, and no row; no description is read aloud in its place. The row
 keeps the item its question named (the card's `bound`), so his yes acts on THAT one. — since 2026-11-27 (V2-950 P5b) ·
 nodes 2.1888 · `widgets/confirm_gate.py::own_question`, `::facts`, `::bound`.
- **CRIT-C13g · One live question per destination.** An act's destination is its card plus the value of the selector
 its manifest declares, on the bound payload (`consent_ask.destination`). Another act on a destination whose question
 is open and said is asked on that row: the one before is superseded and its act never runs; a yes with its id is
 refused. Another selector value is another question; an act that declares no selector has no destination. — since
 2026-11-28 (V2-950 P7a) · nodes 2.1889 · `nucleo/request/consent_ask.py::ask_consent`, `::destination`.
- **CRIT-C14 · Consent is decided at the EXIT, never at an errand's birth from its words.** An errand's class is the
 model's own argument (`start_task(class)`, carried at full confidence by `acts_tasks.errand_context`; read by
 `errand.class_of` at the licence, else «none» — the money vocabulary no longer fills it), said once as a `task`
 event; only a CRITICAL class (money leaving, one of his accounts) read SURE (≥ `jev.VETO`) asks before it starts
 (`errand.asks_first`), and it is asked IN THE TURN THAT ORDERS IT: the start door decides before launching, parks the
 errand on its row (`confirm.remember_offer(offered=False)`) and its question — chosen by the class — is that turn's
 line, said by the gate; his yes relaunches it confirmed, once, and is said as the fixed «under way», his no starts
 nothing (node 2.1899). A critical class read
 unsure starts, and its exit asks (V2-873, node 2.884; every critical event keeps a door that emits it, node 2.1663).
 A send is asked ONCE, at its exit (`messaging.send_new@<channel>`, with his channel and person rules) — never also at
 birth. — since 2026-11-06 (rewritten 2026-11-21, INI-078 L1; the start's question in its turn 2026-12-04) · nodes 2.1614, 2.1899 · `nucleo/acts/errand.py`,
 `nucleo/danger.py`, `nucleo/dispatch/session.py`, `nucleo/dispatch/confirm.py`, `nucleo/conversation_host/acts_tasks.py`.
- **CRIT-C21 · Leaving a messaging group is ONE declared act: found first, asked once, verified by its receipt.**
 `mensajeria:leave_group` (event type `messaging.leave_group`, sensitive; genesis `ask`) leaves each named group and
 removes its chat from his list — it cannot be undone. It leaves, so it is a TASK (CRIT-T2e): its worker finds,
 asks once at its exit door and verifies; creating a group (`messaging.create_group`) and changing who is in one
 (`messaging.group_members`) touch other people and ask the same way (sensitive; genesis `ask`). Every name is
 resolved against HIS group chats before anything is asked or queued (an exact name before a partial one; one name missing or ambiguous refuses the whole
 call with the candidates, `would_refuse` first); the exit door asks ONE question for all of them, naming them as
 FOUND (the card fills the blank: a data module's `confirm_values(action, payload)`, read by `exit_risk`); his yes
 runs the retained act at once; one order per platform goes to its connector (`msg.group_leave`), which answers the
 chats that are gone (`connector.chats_gone`) and ONE failure naming the ones that stayed; the order's outbox row
 says sent only when every chat is gone, and only then is it told as done. `dismiss` only hides a row here and says
 so. An end state reads a call that names several plain values (`spec._fill`: told as one, as the row keeps them).
 — since 2026-11-18 (V2-935) · nodes 2.1814, 2.1815, 4.590 · `widgets/mensajeria/actions/leave.py`,
 `connectors/messaging/group_leave.py`, `connectors/whatsapp/service/leave.py`, `nucleo/workers/exit_risk.py`.
- **CRIT-C22 · A message WE sent is taken back by ONE declared act: found by the card, asked once, verified by its receipt.**
 `mensajeria:unsend` (event type `messaging.unsend`, sensitive; genesis `ask`) deletes for everyone a message that
 left from here — it cannot be undone, and it leaves, so it is a TASK (CRIT-T2e). The call names the chat (`contact`;
 the open one with none) and the card finds the message (`actions/fetch.unsent`): the LAST one we sent there, or the
 last one carrying his `text`, known to its connector by a real id — never a message of hers, never one whose id did
 not come back. `would_refuse` says a missing message or an unsupported channel before any question; the exit door
 asks ONE question with the words and the chat it found (`confirm_values`). The order goes to its connector on
 `msg.trash` with its own outbox row (`kind: unsend`): WhatsApp revokes the message's key through the bridge
 (`/delete`) and answers `connector.chats_gone` naming the MESSAGE — it leaves the conversation, the chat stays, the
 row settles `sent` —, or `msg.send_failed` with WhatsApp's own reason (it allows it only for a while after the
 send). Any other channel is a declared refusal that names it. `dismiss` only hides a row and `trash` deletes a mail.
 — since 2026-11-25 · nodes 5.79 · `widgets/mensajeria/actions/fetch.py`, `connectors/whatsapp/service/leave.py`,
 `connectors/messaging/group_leave.py`, `widgets/mensajeria/owner/apply.py`.
- **CRIT-C16 · A task is opened only by the model's call, never by his words — and never started in two places.** The
 model decides once, at the first step: conversation, ONE declared action that ends inside its own call (FAST or
 CONFIRM), or `start_task` with his words. A task starts when it calls `start_task` (or `plan_task`), one call per thing
 he asks; no door reads his sentence to open one, and nothing folds a new task into an open one. The manager never
 begins the work, and by default an action is WORK: only one its manifest declares `"direct": true` — ONE call
 that ends in itself (a view, play or pause, an item added, changed or deleted; never an act that leaves) — is the
 manager's (`widgets/actions.direct`); a search outside, a list built from results, a download, a message are work
 (operator, 2026-11-22: when in doubt, the worker). A manifest that declares `direct` on none of its actions (a
 widget of his written before the key, a fork) is read by the old rule — what does not leave runs at the manager — and
 said in the log, until `python -m widgets.mark_direct --write` marks it; the verbatim shortcut reads the same
 `actions.direct`. Work is named to it without fields, marked `(task)` (`brief._offered_action_names`, the one reader); called anyway, `widget_action` starts nothing and
 names the one door (`this_is_a_task` → `start_task`): a task is born only where the model decides his words are a
 NEW one and words its request (2026-11-25: the widget door opened a second task for a message whose task was open). `start_task`'s `widget`/`action` are a NAME hint, never values; its worker
 locates, asks once, acts and ends. A run at its step cap opens no task: its last step says what it did and what is still
 to do (CT9). — since 2026-11-22 (rewritten, operator) · nodes 13.161,
 13.185 · `nucleo/conversation_host/acts_tasks.py`, `nucleo/conversation_host/acts_widget.py`, `widgets/brief.py`,
 `conversation/manager/stop.py`.
- **CRIT-C19 · His «no» to the act a task asked about ends that act's goal; it is never retried.** The answer is
 recorded on the row (`worker_api_answer._declined`, artefact `declined`) and the circuit reads it as the task's
 decision: the ending is `skipped`, and the harness never relaunches a worker to do what he refused (an unmet goal
 «the message appears as sent» after his no is not a shortfall). — since 2026-11-06 · nodes 2.1625 ·
 `nucleo/cli/worker_api_answer.py`, `nucleo/circuit/__init__.py`.
- **CRIT-C20 · The answer to a waiting question is yes, no or NEITHER.** His line while a parked errand or a held click
 waits is read by its two declared answers: the answer words decide only a reply made of them, and a yes/no word
 inside a longer sentence is neither (a question that waits on a ROW is the switchboard's, CRIT-T3). A
 yes/no word that answered nothing is said: «X is still waiting for your yes or no» (`errand_still_waiting`) — never
 a lost turn. — since 2026-11-10 (V2-873) · nodes 2.1624, 2.1685 · `nucleo/request/consent_ask.py`.
- **CRIT-C15 · Every act of a worker that leaves crosses ONE declared exit door.** The bridge acts that leave are
 declared once (`exit_gate.EXITS`: the door each crosses and how its event type is read — the card's own class refined
 by its hook, or a fixed type); the bridge and the retained act his yes runs ask `exit_gate.leave(rec, action, payload)`
 and nothing by action name; an undeclared act crosses no door. Every exit records one `task` event with the event
 type, the person it reaches (the subject), the channel and its verdict. Inside the door of a card's send there is
 one rule (CRIT-T2b): the card's own refusal, then one confirmation. — since 2026-11-06 · nodes 2.1615 ·
 `nucleo/workers/exit_gate.py`, `nucleo/cli/worker_api.py`, `nucleo/cli/worker_api_answer.py`.
