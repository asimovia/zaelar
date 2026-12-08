# Criteria 1 · What the mouth says (voice)

One section of the standing rules of the engine. How to read and change a line: `README.md` in this folder.

- **CRIT-V3 · A «yes» is answered with a START, never with a completion.** The outcome is reported when the work
 settles (`op_receipt`), witnessed against the widget's own view; a pool timeout is not an outcome; an op that
 could not start or whose dispatch raised is said as not done, never left behind «Done.». — since 2026-09-30 ·
 nodes 3.35, 2.201.
- **CRIT-V5 · A claim is not a fact.** A delivery claimed over an empty sheet becomes a follow-up; «still on it»
 is said only about live work on THIS request; a result already spoken is not news on the next turn — nor an
 object our PREVIOUS reply (read from the conversation window, never a global) or a card's own sentence already
 named beside the model's words (V2-834 T08/T12). — since 2026-09-19 ·
 nodes 3.35, 2.86.
- **CRIT-V6 · The agent's language, always.** Every spoken line is in the agent's language; an internal system
 note never sets the reply language (none rides a turn since the notes mailbox went, V2-851 F5); a stage direction
 the model writes is not read aloud. — since 2026-09-26 ·
 nodes 2.123, 2.152.
- **CRIT-V7 · The chat wall is the conversation, and the engine is its one writer.** Every line has ONE writer and
 is an action with an id: his spoken line is the ear's (pending where his voice rose, final with the words the inbox
 accepted), his typed line the keyboard's (its `cid`), our line the mouth's (live when its voice starts, showing only
 what sounded), a notice's 🔔 line, an answered question's record line and an errand's box the engine's
 (`wall_notes`); a line's place is where it STARTS, so his line stands above the reply it caused. The screen paints
 only `wall` events; the still-listening nudge is never said into a closed mic (2026-11-17). A line of his that
 showed words is never taken off the wall: when the ear drops it (not addressed, another voice, a lost close) it
 stays final and marked unheard, and only an empty one is deleted (M11, 2026-11-23). — since 2026-09-22,
 one writer since 2026-11-21 (INI-078) · nodes 4.572, 4.580, 4.615, 13.165 · `nucleo/conversation_host/wall.py`,
 `nucleo/conversation_host/wall_notes.py`, `frontend/app/services/wall-bridge.js`.
- **CRIT-V22 · A typed line barges in like a spoken one.** Any line he types while our speech is in course cuts it,
 then his line is answered: the line enters the conversation manager's inbox, and the voice process's `/voice/reply`
 with `cut` interrupts the speech in course on the session loop and then queues the reply, in one request, even when
 the cut itself fails (`voice/remote_session.CUTS_IN_VOICE_PROCESS`); our own voice stops through the same door, `cut`
 and no text (`conversation_host/voice_mouth.stop`). A stop the model orders ends what is playing through each card's
 declared suspension (`widgets/producers.suspend_all`) and, for everything, his errands in course through the row's
 cancel door (`conversation_host/stops.py`); what each app DECLARES running says what a stop ends
 (`state.report.<f>.stop`), validated when the manifest loads (`widgets/state_decl.problem`). — since 2026-11-14
 (rewritten 2026-11-21, INI-078 L1) · nodes 3.232 · `voice/engine/pipeline/child.py`,
 `nucleo/conversation_host/stops.py`.
- **CRIT-V23 · Several entries named and one written is said, and a cut turn's words reach the model.** How many NEW
 entries his words name is a question of the call door (`items_asked`, one trip with `acts_asked`): sure of several,
 with exactly one write holding at most one row in the slots its card declares as rows, landed as the turn's only
 op, the mouth says only part was done, in place of the canned ack; a refused write
 did nothing and is never «part». A turn cut before its first word owes its sentence
 to the next one, and the model is handed what the verdict judged: the owed sentences and this turn's as ONE user
 message. When every op of a turn was refused with a card's `error`, the mouth
 says its plain line: the `error` is the model's and is never said nor composed. A typed
 line the engine has no session for asks for a new room when the page holds one the agent left
 (`voice-arrival.onNoSession`) or its typed door stayed closed, and leaves one trace of its wait. — since 2026-11-16 · nodes 2.1790, 4.556, 4.560.
- **CRIT-V24 · Nothing of ours is said over what sounds.** While music, a video or a document read aloud plays, the manager's owed lines wait for the
 voice behind it: the door it asks for its next owed line (`NoticesOwed.next`) reads what sounds with the stop's own reader (`producers.producing`,
 bounded; a reader that fails or hangs counts as nothing sounding), the line's card is written at once, the hold is told once, and its claim deadline
 still sends it to the written fallback. A reply to his own words is never held, and no cover line is said before an act that starts what he hears.
 Two things may stop it. A reminder or rule of HIS suspends what sounds (`producers.suspend_all`), is said, and brings back through its declared
 `runtime.resume` only what still stands as it paused it (`producers.moves`: his own stop or start since cancels the return; two such lines in a row
 pause once and return once). An urgent message of one of his people — the triage's important AND urgent, a one-to-one chat, one of his contacts,
 once per person inside his card's bound `interrupt_min` (0 = nobody), never the text alone — pauses it, is said, and asks whether he looks now on
 its own row: yes leaves it stopped, no or no answer brings it back, any other words of his end that wait. With nothing sounding the line is said as
 always, with no question. — since 2026-12-01 (INI-042 H5) · nodes 13.251, 13.252 · `nucleo/conversation_host/owed.py`,
 `nucleo/conversation_host/look_now.py`, `widgets/producers.py`, `connectors/messaging/notify.py`.
- **CRIT-V25 · A language the voice provider ships has voices.** The provider's whole built-in catalogue travels as data
 (`voice/engine/speech/inworld_voices.json`), so the picker, the default voice and the alignment check answer for every language it covers, not only
 the ones the product launched in. — since 2026-11-30 · nodes 8.19.
- **CRIT-V8 · The assistant's own name changes by the model's act, never by a regex, and fails CLOSED.** The new name
 is the declared argument of `rename_yourself` (`conversation_host/acts_self._rename` → `nucleo/self/identity.py`):
 the wake word tracks it at once and it is stored as `state.assistant_name`; nothing is read from his words. The
 memory processor files an `assistant.name` atom only for the name he ordered a moment ago (`identity.rename_heard`):
 a search term or a quoted name never renames the assistant. «zaelar» always wakes it, plus that name (or the
 default one before he names it), with its spellings — the same list in the engine gate and the browser ear
 (2026-11-23). — since 2026-11-21 · nodes 13.129.
- **CRIT-V8c · The default name is DATA, and every spelling of it is his word.** An agent nobody named goes by the
 genome's per-language catalogue (`nucleo/genesis.json › persona.name`, `*` for any other language — «Johnny» today),
 read through one door (`genome/persona.py`); the memory never stores that default as a choice (a row an older engine
 stamped with the legacy default reads as unnamed), and the spellings an STT writes for the name (`persona.heard_as`)
 open the wake-word gate — server and browser ear alike — only while it is the name. A name he gives always wins.
 — since 2026-11-17 · nodes 2.1795.
- **CRIT-V8d · Word activation is knowledge and a switch, never a rail.** What it is, under the names people use for
 it («palabra de activación», «word activation», wake word), what it is for and that its button is on the desktop and
 the phone is self-knowledge, answered by `about_self` from its catalogue entry (`wake_word`); his voice switches it
 through the model's `set_attention` act, which writes where the button writes (`self.identity.persist_attention_mode`
 → `config.settings.update`), and the change reaches both shells through `orb:attention`
 (`voice/attention.on_mode_change`), applied by the one SSE reader they share (`frontend/app/services/sse.js`). —
 since 2026-11-17 (rewritten 2026-11-21, INI-078 L1) · nodes 3.237 · `nucleo/conversation_host/acts_self.py`.
- **CRIT-V8e · Only the operator: the voice lock is ON by default and is never what makes him unheard.** With «stick to
 my voice» on (the default, per device) and a voice learned, a turn every verdict of which says another voice is
 dropped at the ear's guard before any model, a «yes» by voice included; no voice learned yet (a first install, a
 reset), the switch off, or NO verdict lets it in — failing closed waits for a classifier measured on labelled
 sessions (today's fingerprint put some of his own orders at a distance of 16). Every close records the lock's reason
 with the verdicts and their distances. The segmenter's start floor follows his voice and the room's noise, so his
 turns carry a verdict. The verdict is a speaker embedding's cosine against a threshold measured on that device from
 three labelled sessions (`voice_lock.calibrate`); with none, it is «unsure» and not sent (2026-11-22).
 — since 2026-11-21 · nodes 4.584, 4.587, 4.150 · `voice/voice_lock.py`, `frontend/app/lib/speaker-id.js`.
- **CRIT-V8b · His own speaker and ⏻ are reachable by voice through their BUTTONS.** «Mute the speaker» (it keeps
 listening), «unmute», «switch yourself off» are one `controls` act (`nucleo/acts/self_controls.py`) reached by the
 the model's `agent_controls` call — never a word table over his sentence, so a remark about the
 speaker does nothing; the act lands only on the screen that heard him (`origin_dev`), which runs its own 🔊 / ⏻ door.
 — since 2026-11-11 · nodes 4.487.
- **CRIT-V8g · His controls by voice name a STATE, run in his order, and a one-way act says the way back.** Mute/unmute
 read the 🔊 first (a state already reached is left alone) and the screen shows what the button holds afterwards; his
 voice's volume (`volume_up` · `volume_down` · `volume_set` 0-100) is the agent's own output on that screen, kept per
 device, never the system volume; `mic_off` and `off` cannot be undone by voice, so their line names the button, is
 said over the model's words and with acks off, and the screen acts once it was heard; several acts in one turn run
 in order, and a stop's one-word remainder that is a declared order («cállate y apágate») keeps its turn.
 — since 2026-11-17 · nodes 4.571.
- **CRIT-V8f · The agent answers about ITSELF from its own catalogue and its live facts, never from its prior.** A
 question about what it is, what it can do, how something of its own is done or its state («¿me ves?», «¿dónde
 vives?») is the model's `about_self(topic)` call — `topic` an id of `nucleo/self/catalog.json`, any language — and
 the answer pass reads that entry in his language (what it is, by voice, on screen, what it does NOT do) and only the
 live facts it names (`nucleo/self/snapshot.py`, one reader per truth; an unread fact is absent, never guessed). The
 camera's state is a flag on the screen's beat, never an image; the live tail says it is on only while it runs.
 Every act, tool, voice-named surface, Settings section, built connector and shipped widget is covered by an entry.
 — since 2026-11-17 · nodes 2.1802, 7.134.
- **CRIT-V21 · The introduction is ONE phase of genesis, run once, and the first turn is a system note.** The first
 turn's text is the i18n `kickoff_prompt`, one line per language: recognised by catalog at
 the gate, never substituted, never kept in the window or the short-term buffer as his words; the greeting's content
 is the introduction block, a system section carrying the name-and-voice offer — and, on an install's first turn,
 the PRESENTATION: points of CONTENT declared once in the genome (`persona.presentation.points`: who it is, its name
 and voice are his to change, word activation, one person, his name), owed to the turn's model as an instruction and
 told in its own words after its answer to what he said; the only fixed text is the language's `introduction.opener`.
 The engine puts the opener in front of the first reply by code; the model is offered only the next
 `max_points_per_reply` points and names, for each it tells, its id and the exact words of its reply that carry it; a
 point counts only if those words SOUNDED (a cut or absent passage counts nothing), a point with `unless` is told when
 his state holds that field, and with all told the introduction is over (`intro_done`) — whether or not that line leaves memory (`ingest: false`,
 V2-950 T4, node 13.133; node 3.236, INI-080). The phase's watcher subscribes at
 boot whatever the language, and reads its condition per turn; the block reads THE TURN — when he just answered something we asked (the answer rule, or a sure `answer` verdict
 even if our reply did not end on the question) it says, CONDITIONALLY, that what he said is known before memory
 writes it, never guessing which goal it was (I1); it closes on his name AND the offer told (`intro_offer_told`,
 written by the close of the very turn whose prompt carried it — bound by trace — when that turn replied, or moot
 once he renamed us; declared residual: a reply that skipped the offer still counts it told), and then the block
 is gone. On ANY turn after a reply of ours
 that ended on a question, the state's closing line says what we asked (`build_flash_system` ← `answer_frame.asked_before`,
 the memory agent's own frame) instead of «the request that follows»: a bare answer reaches the model as an answer,
 and nothing of his line is read. — since 2026-11-12 · nodes 2.1734.
- **CRIT-V10 · The microphone is only parked over an ear that has HEARD.** In a wake-word mode the browser's
 recogniser may close the paid tap only after it has returned a result; its `onstart` proves nothing, and
 runs that keep ending empty within seconds give the licence back (`frontend/app/services/wakeword.js`).
 — since 2026-10-23 · nodes 4.208.
- **CRIT-V15 · Inside the attention window a line is still judged, and only an addressed line keeps it open.** In
 `always` the window admits without waiting (deafness inside a conversation is the worse failure), and the line is
 judged beside the turn by the same judge, which answers two questions — addressed? a clear request?
 (`attention.open_line`). A line judged not addressed renews nothing: its admission is given back and neither the
 reply's chunks nor its falling edge re-anchor (an armed delivery still does). A worker, or an act with a consent
 class or from `sensitive` up, started from a line that was not a clear request asks first — `consent.decide`
 (`licensed`, step 0; `his_yes` and `allow` do not clear it) and the one worker door
 (`dispatch_confirm.unlicensed_gate`, an `offered` question in his language; his yes licenses the line). A wake
 word, a typed line or a judge that failed license nothing new and keep today's path. — since 2026-10-26 ·
 nodes 8.26 · `voice/attention.py`, `nucleo/consent.py`, `nucleo/dispatch/confirm.py`.
- **CRIT-V16 · The STT boosts a place only where one is expected.** Keyterms bias every word of a session, so the
 national list of mis-heard towns is never sent on its own; only his own places (memory, behind
 `ZAELAR_STT_BOOST_FROM_MEMORY`, off by default) are boosted, spelled by that list. Re-measure
 (`gazetteer.expected_terms`) before boosting anything wider. — since 2026-10-26 · nodes 3.13 ·
 `voice/engine/speech/stt/gazetteer.py`.
- **CRIT-V14 · The microphone is conditioned per platform, and the agent-side filter is one setting that fails
 open.** A phone or tablet opens its mic with the full profile (echo cancellation + noise suppression + gain
 control), a desktop Mac with «isolate» (echo cancellation only, so macOS Voice Isolation works without the
 browser's suppression on top); `voiceIsolation` is asked only where `getSupportedConstraints` reports it
 (`frontend/app/services/mic-profile.js`). Agent-side voice isolation is `ZAELAR_VOICE_ISOLATION` = off | nc | bvc,
 default bvc (operator, 2026-10-26: on by default on desktop and phone, `off` is the flag): it attaches `livekit-plugins-noise-cancellation` to the room's audio input only on a LiveKit Cloud
 project; elsewhere (a self-hosted livekit-server refuses it) or with the plugin missing the session runs as with
 off and one warning says why (`voice/engine/pipeline/voice_isolation.py`). A self-hosted server skips it with one info line.
 `tests/voice/bench/voice_isolation_bench.py` measures WER with and without it; a result that raises WER on clean
 speech turns the default back to off. — since 2026-10-26 · nodes 3.138, 4.299.
- **CRIT-V18 · A late line is said in its own turn or not at all.** Nothing speaks for a turn after its reply: a
 tool round is said inside its turn, a door's line
 through the turn's mouth while it is live and out of turn only with its key (`turn/mouth`), and no model runs after
 the main stream. — since 2026-11-01, narrowed 2026-11-05 · nodes 2.1071.
- **CRIT-V19 · What a worker is told is never what he asked.** A relaunch (context handoff, stall restart) keeps his
 own words as the errand's request and goal; the brief written for the next worker rides in
 `context["worker_brief"]`, read by the worker prompt alone (`handoff.with_worker_brief`), so no title, chat box,
 status line or report can render it. It is worker-facing prose, in English like every prompt, never in i18n
 (V2-877 #1, the V2-652 rule on a new road). — since 2026-11-11 · nodes 2.1670 · `nucleo/workers/handoff.py`,
 `nucleo/workers/relay.py`.
