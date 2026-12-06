# Criteria 5 · Memory and rules

One section of the standing rules of the engine. How to read and change a line: `README.md` in this folder.

- **CRIT-T14 · A shutdown is not a cancellation.** Only HIS cancel (or a wait's deadline) ends a task `cancelled`.
 The host stopping — the idle stop, a SIGTERM, a platform stop — is a declared stop reason (`nucleo/workers/ended.py`
 `SHUTDOWN`, read by `ended.his_cancel`), never a string compared in two places: a worker it stops leaves its place
 the way a crash does — its row waits on the worker with a deadline and no attempt spent, resumed by id by the pulse —
 and what it produced stays in its row's folder. The boot never buries a row that waits on its worker; reopening it
 says it was interrupted, never «nothing was kept». — since 2026-11-11 (V2-877 #2) · nodes 2.1689 ·
 `nucleo/workers/session_finish.py`, `nucleo/dispatch/control.py::stop_all_async`.
- **CRIT-T15 · One question is one ask; a confirmed errand is never asked twice.** His yes to an errand's start is a
 fact of its ROW (`dispatch.confirm.CONFIRMED_SLOT`, written by the start gate a confirmed launch crosses, read by both
 start gates), so a relay of the same row is never asked again. The same slot holds what else the start passed —
 his sure order, our offer he took, the kind and consent class it started with — and ONE relauncher
 (`workers/relay.relaunch`) carries the row on for every cause (context, provider, rate limit, silence, end state
 unmet), as every resume by id does (`worker_api_resume.context_for`). An answer of his no act has used yet
 stays on the row: every relaunch tells the new session it stands (`worker_api_resume.standing_answer`), and only the
 act it allows spends it (a payment: its grant, `ask_trace.spend`) — never a relaunch, never another payment. A relaunch
 never opens another row: an
 unfinished web session goes on on its own row (no request takes a session by its words), an errand the asleep chain
 cannot run waits on its row for the quota (`waiting · quota`) and the pulse resumes it by id, and at boot only
 pending rows of the queue are resumed, by id (`queue/boot`). The row keeps ONE count of its relaunches (`attempts`)
 against ONE cap (`circuit.retries`, 3 by default), whatever the cause; moving to the next provider spends none.
 Every ask has its own id; a re-ask is a new open
 question. The bind door and the answer door read one refusal (`worker_api_answer.refusal`): an answer that would be
 refused is never reported bound, and a spent question is said once in his language. The notice that said a question
 settles when it is answered. — since 2026-11-11 (V2-877 #2) · nodes 2.1688 · `nucleo/dispatch/confirm.py`,
 `nucleo/dispatch/session.py`, `nucleo/cli/worker_api_answer.py`, `nucleo/pulse/notices.py::bind_ask`.
- **CRIT-M7 · Every standing rule and preference is ONE row of the `rules` table**, scoped (`global` ·
 `<domain>[/<channel>[/<act>]]` · `widget:<id>[/<action>]` · `item:<id>`, read from declared classes, channels and
 manifests) and read by a cascade over the request's path: the more specific row runs last and wins, at one level
 his row beats the default, an `except` scope is not covered, a row past its `until` is absent. Genesis defaults are
 rows built at read time. `consent.decide` reads the gate; the rails (a missing fact, a doubt, the radius) are code
 no row reaches. The style knobs (`voice`), a widget's preferences (`widget:<id>`) and the autoresponder (scoped to
 its platform) are rows too; each older store is imported once. Every row has an id: «what rules do I have?», «forget
 the email rule» and ⚙ Settings → Rules list, edit, switch off and delete BY ID (a default is overridden, never
 deleted); he never sees an id, a key or a scope — his own words, places named from declared data in his language. — since 2026-10-26 · nodes 2.809, 2.810, 2.811, 2.812 · `rules/`,
 `nucleo/consent.py`, `nucleo/style_policy.py`, `widgets/youtube/prefs.py`.
- **CRIT-M2 · Genesis is per domain** (`style`, `consent`, `library`, `errands`, `playbooks`); what he says over
 `style` and `consent` is a row of the rules table (CRIT-M7), the others keep their override file; a factory reset forgets the spoken rules and keeps credentials, settings and connectors; it never
 deletes under a live server. — since 2026-09-29 · nodes 2.173, 8.4, 3.94.
- **CRIT-M3 · A late recall DEGRADES durable memory, never deletes it**; the memory row says whose fact it
 shows. — since 2026-09-24 · nodes 3.79, 3.33.
- **CRIT-M4 · What the operator said survives a failing turn**, and a spoken correction reaches the pill it
 corrects — and never across people: a pill stamped with one contact is never superseded by a pill stamped
 with another; the refusal stays as data on the survivor and is emitted (INI-084; an unstamped side and a
 reassignment are open). — since 2026-09-03 · nodes 1.3.
- **CRIT-M5 · The whole prompt of every turn is on disk**, joined by trace; capture is never switched off. — since
 2026-09-20 · nodes 13.108.
- **CRIT-M6 · The memory state is written only when it changes.** The live-session projection's change key is
 computed with the clock frozen, so no clock-derived field (`age_s`, `unreported_s`…) can rewrite the state — and
 emit a `memory`/`state` event — on a tick where nothing happened (`dispatch.sync_state`). — since 2026-10-24 ·
 nodes 7.78.
- **CRIT-M8 · Memory keeps what HE said, and only that.** The distiller reads a pasted text whole (head and tail)
 and knows its channel (spoken or typed) and the assistant's own name; an identity claim rejected as «not about the
 operator» writes no trusted row (quarantined, like any rejected identity); «I already told you X» is not a fact;
 each row records its real channel; the words before a wake word count only when the paid STT could not hear them,
 so our own voice is never his. — since 2026-10-26 · nodes 1.3, 4.209 · `nucleo/memory_agent/processor/distill.py`,
 `nucleo/memory_agent/`, `voice/engine/pipeline/agent_events.py`.
- **CRIT-M9 · Inbound messages are their own lane, and recall says where each line came from.** A `msg` row is
 never promoted, never in the passive blocks, never ranked with his own facts (`query(lane="own")` is the
 default; `messages` and `all` are asked for); recall returns id, date, level, kind, source and session, and his
 own past conversation has one reader (`memory.conversation`, `mem_cli history`). — since 2026-10-26 · nodes 1.2,
 1.10 · `memory/retriever/`, `memory/history.py`, `server/memory_routes.py`.
- **CRIT-M10 · The memory viewer never paints more than the device can draw.** The overview shows totals (COUNTs,
 by type and by day) and charts; the «Cards» tab shows the NEWEST memories per layer, capped on the server and each
 text cut; the graph is aggregated on the server and bounded by the device's node budget — past it, only its top
 level (the concepts) is sent. No row list of a store, and nothing about the machine, ever reaches it; its canvas
 is fitted to its own panel. — since 2026-10-26, cards and top level 2026-10-27 · nodes 1.11, 1.12 ·
 `memory/viewer.py`, `server/memory_viewer_api.py`, `frontend/app/components/memory/`.
- **CRIT-M11 · A file added to the chat is a REFERENCE, streamed to disk and read once with bounded work.** The
 kind is decided by its bytes (image, PDF, text); size, files per message and the disk's free-space headroom are
 refused before a byte is written, from ONE declared table (`config/attachments.default.json`, measured); the
 body streams to disk, files are read one at a time, and the turn sees what he just attached as state — the
 reading made at upload, an image read by a model that receives it — and nothing when there is none. — since
 2026-10-26 · nodes 1.13, 2.814, 4.296 · `files/attachments.py`, `server/memory_routes.py`,
 `frontend/app/services/chat-files.js`.

- **CRIT-M12 · The person he means is ONE ranking, by sound, filtered by the act.** `directory.resolve` gives every
 contact the strongest reason it matches (a word he gave that person · the exact name, number or address · every
 word · a word inside a compound name · the same SOUND, any language in Latin letters — K/C/Q, B/V, a silent H —
 a short form inside a name — «Toni» of «Antonio» — and only when nothing else matched, a near spelling); a name in
 quotes is matched literally. The CLOSEST LEVEL any match is on decides first (`directory.nearest`, 2026-11-21): his
 favorite (or alias, relation), else a message either way within 7 days, else within 40 (`contacts.windows_days`),
 else the rest — when he last exchanged a message is read from the messaging archive, the one log every channel
 reaches; one person there is the answer, several there the question among them only. Inside a level the native scale
 the card's manifest declares ranks (favorites → family → friends → colleagues); an UNCLASSIFIED contact (no phone, no address, no channel, derived and never stored)
 is never a send target. The act filters first (a WhatsApp send keeps who is reachable there, a mail who has an
 address). The best is used alone only when it leads the next by `clear_margin` (a rule row of the contacts card);
 else ONE question naming at most `CANDIDATES_MAX`, closest first, and the word he then used is kept on that person
 (`directory.asked`/`answered`). A person named by who they are to him is looked up by the declared relation, never
 by a label in a name; the default channel is his choice, else the busiest, else a question. The send door (`contactos/who.find`) and the card's search read a name the same way. — since 2026-11-05 ·
 nodes 4.353, 4.354, 4.355, 4.356, 4.617, 2.1501 · `widgets/directory.py`, `widgets/contactos/`,
 `widgets/messages/outbound/targets.py`.
- **CRIT-M12c · One person is ONE row, whatever source each row came from.** A phone (any the row holds, as its
 last nine digits), an address or a platform account PROVES a person; a name never does (`contactos/identity.py`).
 Two rows sharing one are folded — on every import, on the store's migration (the look back) and after each
 refresh — unless one source keeps two differently named rows on that line (a landline, a switchboard). Nothing is
 thrown away: the name not shown stays as a name the person is known by, with its source, and finds her; the folded
 row is kept whole, its id keeps answering, and `split_contact` restores it for good. ONE law for every source
 (2026-11-21, `imports._refresh`/`forget`): the source rules what it brings — its fields replace ours,
 edited here or not, and its name replaces one a source gave, never one he set here (titular, 2026-11-22) (his edits leave for Google only with its outbound switch on, off by default), its numbers and addresses join ours, its ★ only
 stars; whom it touches is decided by its own id, then PHONE > address > account; a person it removes goes, edited
 or ★ alike, unless what is left proves her better than anything it brought — then only its part goes (node 5.27). What a platform
 changes arrives by itself: pushed when the connector can tell (a `refresh` never adds anybody), read on every
 pass of a linked source. Linking a source IS the ask (2026-11-21): ONE door, `sources.import_linked`, reads every
 linked source — on the link (the Google consent, a messaging account first seen connected with its book never
 read), and at a start for every source whose book was never read here (a reset, a source linked while off), agent running or not; then the inbound
 half runs on its cadence with no switch, and the one control left is the OUTBOUND switch per writable connector, off by default (`sync_contacts {out}`).
 A person it brings that a row proves is a channel of that row. One address book's two entries on one line are one person only when they start with
 the same given name or one is a one-word stem of the other; a shared surname proves nothing. A said NAME is
 scored word by word (`contactos/who.py`: sound, stem, one slip, any order, an address that sounds like it) with
 no model; a word nobody carries makes the answer `partial` — names to ask among, never a match — for the doors
 (`directory.resolve`) and the send worker (`find_contact`) alike (node 4.586). The ORDER the sources arrive in
 changes nothing: every import and every start end in one look back, which also joins the two rows of two
 sources that only a full name joins; a group's member nobody else knows and an account named by a number are
 kept mapped and out of sight until a source lists them as his or names them; one word several people carry
 answers a question with every carrier, never the ranking's leader alone (node 4.592). When nothing proves it, he says it once (`merge_contacts`). The
 conversation he has OPEN is the first reading of a name it carries at the send door; a word he gave somebody else
 is asked, the one in front first. The look back also runs — and is WRITTEN — at every start of the engine, as the
 card's declared start step (`"background": {"on_start": true}`, `widgets/start_steps.py`): idempotent, off the
 loop. — since 2026-11-18 (V2-934) · nodes 4.581, 4.582, 4.583, 2.1811 ·
 `widgets/contactos/identity.py`, `fusion.py`, `person_actions.py`, `widgets/messages/outbound/in_front.py`,
 `connectors/whatsapp/`.
- **CRIT-M12d · The messaging past is copied inside declared bounds; live is never bounded.** Every message that
 arrives or leaves is archived. The FIRST import of an account is bounded by days AND conversations AND messages
 per conversation AND a total, newest first (`config/messaging.default.json`, read by
 `connectors/messaging/history.policy`); what a phone hands over at pairing is trimmed to the day bound. A
 conversation somebody names and the archive cannot answer about is asked of its platform ON DEMAND — that one, a
 bounded stretch per ask, by id or by the name used (`archive.want`) — and the search says it asked. A file over
 the per-file cap is never downloaded by itself; downloaded media leaves oldest first over its disk budget (the
 smaller of an absolute bound and a share of the disk), whatever the day window. Who is a contact is not bounded
 by any of this: a message from an account no row holds marks its source owed a read. — since 2026-11-18
 (V2-936) · nodes 4.588 · `.meshkore/docs/modules/zaelar-messaging-history.md`.
- **CRIT-M12b · His contacts are structured memory, and one person is one person.** Each record the contacts card
 manages is one entry of memory, declared by the card as its `record` (CRIT-M12e; its line `widgets/contactos/record.py`,
 slot `contact:<id>`, no phone or address in it); a NAME is the resolver's, a DESCRIPTION («the girl from the guitar course») is
 `contacts.who`, which returns contact ids with their evidence. A fact that names one person of his book writes her
 relation and learned name once, through the card's own door. REM links records of one person that share an
 identifier and whose names agree (`memory/rem/contacts.py` → `link_contact`, never a delete); the rest are proposals
 for him. Groups are rows with an id (natives + his own), a person or company may link agents, and a word of a
 person is never a card's alias (`widgets/aliases.py`). — since 2026-11-05 · nodes 2.1500, 2.1530, 2.1531, 2.1532,
 2.1533, 2.1551, 4.390 · `nucleo/memory_agent/contacts.py`, `memory/rem/contacts.py`, `widgets/contactos/groups.py`.
- **CRIT-M12e · A piece's records reach memory by declaring them.** A collection that declares `record` (its kind, the
 fields of its line or a hook inside its own folder, a hidden field) has one entry per row, slot `<kind>:<id>` — the
 slot is its identity, never a row id — written by the one sync (`nucleo/memory_agent/records.py`): the piece's save
 only marks it pending (O(1)); a read of its lane writes what is pending first (directly, never queued: that read
 finds them), and REM and the engine's start drain it. The marks are per process: a reader in another process reads
 the entries as the engine last left them. A collection that could not be READ invalidates nothing (`widgets/rows.held`: «unread» is not «emptied»). Memory reads the kind from its registry (`memory/record_kinds.py`,
 kept in the database): no vector, its own lane `record:<kind>`, never his recall, HIM nor a worker's dossier. No
 number or address reaches a line, whatever piece wrote it; a kind with `:`, declared twice or already used by other
 rows is refused; the sync names no widget. — since 2026-12-06 (INI-084 PR-A) · nodes 2.1916 ·
 `nucleo/memory_agent/records.py`, `memory/record_kinds.py`.
- **CRIT-M12f · His health line holds his facts only.** The line of critical facts every prompt carries reads HIS
 lane: a message he received, a dialogue row or a piece's record entry (a contact's note «allergic to…») is someone
 else's fact and never enters it. The writer's health guard never stamps a record entry, and the engine's start clears
 the stamp from entries written before. — since 2026-12-06 (INI-084 T1) · nodes 2.1918 · `memory/_prompt/reads.py`,
 `memory/writer/__init__.py`, `memory/api/forgetting.py`.
- **CRIT-M16 · The day is in the prompt's live tail, and recall reaches the conversation.** Every turn's live tail
 carries the day's EPISODES outside the live chain as a schema — when, what he opened with, the first reply, how it
 ended — under a fixed budget that drops the oldest first; a first-turn kickoff is the engine's words, never an
 episode. The live window and the day are cut by ONE silence: the window holds only the turns that chain to now, so
 a session after hours of silence starts with an empty window and the earlier session in the day. A reference to
 the conversation fires the recall; the recall reads the `conv` buffer beside the durable pills, his own words
 first, by relevance, without the live chain, his repeated attempts or more than two turns of one episode, and
 answers with the literal turns even when no pill matched; an order that needed the recalled fact is carried out.
 «I have no access to what was said earlier» is never the answer while the buffer holds it. — since 2026-11-09 ·
 nodes 2.1641, 2.1642, 2.1646, 2.1647 · `memory/_prompt/reads.py`,
 `memory/_prompt/compose.py`, `memory/history.py`.

- **CRIT-G1 · Only structured genes cross between agents.** A heritable gene is alias · route · nothing_serves · threshold (`genome/genes.py`) and passes the privacy filter (`genome/privacy.py`: a gene naming a known contact, an email, a phone, a URL, a number or a date is dropped); prose is never learned; a refused genesis reads as the last good generation; a new generation absorbs only what it ships identical and keeps what is his (V2-859 T563–T566) — since 2026-11-09 · nodes 2.1650, 2.1651, 2.1652, 2.1653 · `genome/`.
