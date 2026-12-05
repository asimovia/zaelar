# Criteria 6 · Resilience

One section of the standing rules of the engine. How to read and change a line: `README.md` in this folder.

- **CRIT-M13 · His chats are people, linked by phone or email, found by every name.** The WhatsApp import reads the
 chat book (a linked device is told almost none of the phone's address book): a named one-to-one chat is a person,
 with its chat and when they last talked; a group, a feed or a number-only name is not. A `@lid` chat carries the
 phone its session mapping knows, so it joins the contact he already has by that phone, never by name; the name the
 chat shows rides on the channel (`directory.names`) and finds the person in the resolver, the people block, the
 contact record and the recipient check. A question about a first name many share answers «which one», closest
 three. — since 2026-11-04 · nodes 4.358, 2.1010 · `connectors/whatsapp/service/directory.py`,
 `connectors/whatsapp/bridge/bridge.js`, `widgets/directory.py`, `widgets/contactos/`.
- **CRIT-M14 · A podcast or a list plays ITSELF, never its namesake.** «Play X» asks the search service's media door (`search.media`) to compare his words with the NAME of every kind the connected catalogue answers (podcast, list, album, song — a song keeps a tie) and plays the whole they name by its uri where it can sound, else its OWN songs read by that uri (`music.play_whole`, the same rule a tap on the card takes); a podcast's episodes are never substituted — where only the provider's app can sound it and none is open, the answer is `needs_app` and nothing plays; a uri is never traded for a search of its name; a whole that could not sound is worded from what was found and why (`music_outcome`: its name, `needs_app` → open the app), never from the card's «now playing». — since 2026-11-07, rule of one door 2026-11-08 (V2-860 T2.1-T2.4, T4.1) · nodes 5.71, 3.177 · `search/media.py`, `connectors/music/__init__.py`, `widgets/musica/browse.py`.
- **CRIT-M15 · Two players, and a request names its candidates.** A start sounds on ONE of two players whatever the screen that asked: the connected provider's own app with that screen (the Spotify of THIS computer or phone), else our page player — never a device elsewhere (`music._choose`). The kind he names (song, list, album, podcast) rides `play_music.kind` to the media door, which prefers the best fit of that kind. A request said to the agent (play + words) opens the music card on its search, blank, and leaves there the numbered candidates with their owners and the one started; the open card's digest names them, «not this one» is answered from that list, and `play_result{item: number | name | owner}` picks one through the shared resolver (`widgets/result_refs.py`, the video card's too) — two rows carrying his words are asked, never guessed. A bare «open the music» leaves the card as it was. — since 2026-11-08 (V2-861) · nodes 5.72 · `connectors/music/__init__.py`, `search/media.py`, `widgets/musica/browse.py`. The same holds on every card that shows results he picks from: the results sheet's `choose` (by number or words, its real title kept), the file explorer (numbered rows, `open_file`/`open_folder` by number or name) and the gallery (a search's photos numbered in the digest) — node 5.73.
- **CRIT-R1 · A bug of ours is not a provider outage.** The exception decides (an HTTP status is theirs, a bare
 Python error is ours); the SAME request relays to the stand-in inside the connect loop; the panel names titular
 and stand-in, amber while the substitute serves. — since 2026-09-23 · nodes 2.77, 2.54, 4.27.
- **CRIT-R2 · The voice brain is a non-reasoner, model per invocation, and the provider order is
 CONFIGURATION** (`config/v2.json`, managed by the UI) — never a rule in a document. — since 2026-08-19 · nodes
 2.54.
- **CRIT-R3 · Embeddings have no failover model** (a stand-in answers in another vector space); the fall is made
 visible. — since 2026-09-23 · nodes 10.52.
- **CRIT-R4 · No language, no agent**: until the picker locks a language the agent is stopped; after ANY reset it
 comes up listening. — since 2026-09-24 · nodes 4.217, 8.4.
- **CRIT-R5 · The voice has a stand-in**: the models table's `tts.failover` is built beside the titular; a titular
 that cannot be built (no key) is replaced at boot, and LiveKit's `FallbackAdapter` switches on a synthesis that
 fails for good (a 402); the meter bills the provider that spoke. The ear has the same (`stt.failover`). Every
 switch alert names the titular's last ERROR (a socket of ours closed on silence must not pass for an outage); each
 STT/TTS metric is labelled and billed to the plugin that PRODUCED it; every provider the table can switch to has
 its own rate; an unused relay holds no audio back (its emitter is flushed per push); the voice process names who
 produced a metric before it crosses to the body; a voice marked down is probed with each stream's whole text, so a
 blip never keeps the stand-in for good; a provider that HANGS is bounded on its own clock (`relay_bound` in
 `config/resources.default.json`, shadow until the fleet's TTFB is measured). — since 2026-09-30, both
 families and the attribution since 2026-11-13 · nodes 2.202, 3.189, 3.231 · `voice/engine/speech/tts/__init__.py`,
 `voice/engine/speech/stt/__init__.py`, `voice/engine/speech/relay.py`, `voice/engine/speech/relay_bound.py`,
 `voice/engine/pipeline/metrics_tap.py`, `voice/engine/pipeline/child_session.py`.
- **CRIT-R6 · With `ZAELAR_USER_ID` set, no torrent client runs** unless `ZAELAR_TORRENT_IN_CLOUD=1` is also
 set; without it, the operator's switch decides. — since 2026-09-30 · nodes 5.61 · `connectors/torrent/service.py`.
- **CRIT-R7 · What leaves the machine is scrubbed.** The feedback evidence never carries `system` events (the
 forensic turn holds the whole prompt) and every string goes through one scrubber (vault detector + token
 shapes; a scrubber failure withholds, never passes). — since 2026-10-01 ·
 nodes 7.61 · `observability/scrub.py`, `server/feedback_api.py`, `voice/observer.py`.
- **CRIT-R34 · The server log wears the same mask as the stored events.** While his `obfuscate` switch is on, every
 loguru record passes `pii.tag` through ONE patcher installed at boot (`observability/log_mask.py`): an email, a phone,
 a known name leave as tags; off, the line is untouched; the masker never raises and never recurses. A phone, a date
 and a time are each read by their own shape (`observability/pii.py`): a date or a time is never a phone and a time or
 a small count is kept; a number said in groups (six digits or more, no ceiling) is a phone and a lone four-digit number is tagged — a
 year cannot be told from a PIN. — since 2026-11-11, shapes 2026-11-12 ·
 nodes 7.131, 2.1733 · `observability/log_mask.py`, `server/__main__.py`.
- **CRIT-R8 · Paid work asks the usage lease BEFORE it starts.** If a usage lease is configured and exhausted, a
 paid call is refused (`OutOfEnergy`, never a provider failure: no relay, no light), the fuse stops the agent, and
 the UI shows the exhausted state with a link to `ZAELAR_ACCOUNT_URL` when set; with no lease configured, every
 call is admitted. A boot probe never pays. — since 2026-10-22 · nodes 8.21, 4.247 · `nucleo/energy/lease.py::check`.
- **CRIT-R9 · A device that cannot capture or play is red on the orb, and said.** Each of the microphone and the
 speaker has ONE derived health (`store.micHealth` / `store.spkHealth`); a problem (no permission, dead or
 source-muted track, capture error, playback blocked or paused, remote track ended, output lost, the agent
 speaking with no received energy) paints its icon red with the reason in the title, is reported once as a
 `client` event, and clears by itself; a deliberate mute is never red except for a revoked permission.
 — since 2026-10-24 · nodes 3.119 · `frontend/app/services/device-health.js`.
- **CRIT-R10 · A spent lease is not an empty account.** Running the usage lease out — by amount or by clock — asks
 for another at once (bounded backoff) before any stop; only an answer carrying `ok: false` is a verdict (a 5xx,
 a timeout or a body without `ok` is a failed renewal). A stop carries its cause: `energy_denied` (the endpoint
 said no) is the only one told as an empty account with a top-up; `lease_unrenewed` says the agent could not
 confirm its Energy. The cause persists across a restart, boot asks for a fresh lease before any stop decision,
 and the notice never says «empty» next to a battery showing Energy. — since 2026-10-26 · nodes 8.25, 4.247 ·
 `nucleo/energy/lease.py::_renew_or_blow`, `frontend/app/core/account-link.js::noticeKind`.
- **CRIT-R11 · A worker we froze is not a silent provider.** The stall watchdog counts only time the worker's process
 RAN: while its backend is `paused` (the ⏻, the resource envelope, the self watchdog's shed — whoever froze it) the
 clock waits; released, silence counts again; an unreadable state keeps the clock. — since 2026-11-01 · nodes 3.164.
- **CRIT-R12 · Every event says what ran it.** At the stream's one gate (`stamp_identity`, which `bus.sse.publish`
 applies to every event, hand-built dicts included) each event gets `ver` = running build + commit — the commit
 baked into an image as the `ZAELAR_COMMIT` build arg, else the repository's HEAD — and `inst` = host, pid, boot
 second (+ region/image when the environment gives them), read once per process; nothing publishes on `observer`
 around the gate. — since 2026-11-02 · nodes 7.82 · `voice/observer.py::stamp_build`, `version.py`, `Dockerfile`.
- **CRIT-R13 · Every model call carries one usage shape** (`observability/usage.py`: model · provider · prompt /
 completion / cached tokens · prompt / reply chars · ms · ttft · finish_reason · outcome; no other names): each
 decision call and each read of it (+ `age_ms`, `nucleo/jev`), and each Brain Worker turn — once, on the call's own
 `model_call` row (since 2026-11-06; before, on the turn's first row). — since 2026-11-02 (rewritten 2026-11-21,
 INI-078 L1) · nodes 7.83, 7.94 · `nucleo/jev`, `nucleo/workers/session_events.py::_turn_usage`.
- **CRIT-R14 · A switch, a close and a pressure alert say why.** Every `run` event and every session end carry
 `cause` (the caller's, else the source that switched it) and `device` when a page sent it; every `alert` and
 `homeostasis` event carries one `pressure` block (RSS, free MB and ratio, live browsers and workers) stamped at
 the observer's door; the brief door emits `brief composed` with the brief's declared fields on every outcome.
 — since 2026-11-02 · nodes 7.84 · `nucleo/runstate.py::_emit`, `observability/pressure.py`,
 `nucleo/dispatch/brief_door.py`.
- **CRIT-R15 · Every navigation says what came back.** One listener on the browser context keeps each main-frame
 document's `status` (0 when the request failed), `ms`, declared `bytes` and `wall` (none · antibot · captcha · http,
 read through `walls.py`); the tab's next `screenshot` row carries it, once. — since 2026-11-02 · nodes 7.85 ·
 `widgets/navegador/page_outcome.py`.
- **CRIT-R16 · Every push through the results sheet's door is one `widget door` event**: handed, landed, the gate
 that turned each row away (every off row is tagged by its gate in `search/row_fit.split`; an untagged one is
 counted as `untagged`; read off the rows the gate files in Rejected, from `widgets/results/actions.py`), pages filed as sources, copies, rows past the cap and the pool. — since 2026-11-02 ·
 nodes 7.86 · `widgets/results/door_event.py`.
- **CRIT-R17 · Every row brings its picture, fetched only from the public web**: after a push is saved, a row whose template draws a photo with a `url` and no `image` gets the cover its page declares, and every remote picture is copied once into the results folder and served by `/widgets/results/asset/` (background, one fetch per page, public addresses only at every hop, pinned connection, byte cap, image types and signatures, no SVG); `offer`/`link` rows stay without one; the door event counts `no_picture`. — since 2026-11-02 · nodes 7.87, 7.88 · `widgets/results/media.py`, `search/public_fetch.py`.

- **CRIT-R18 · A held worker names its true reason.** Memory only while `admits` is false, the host while the body loop stalled within `loop_hold_s` for at least `loop_hold_min_s` in all (`waiting_host`: a paging host shows it in the loop, not in «available»; one short hiccup holds nothing, and a task resumed with his answer is never held for the host), the voice's shed as the voice, else what it queues behind; a shed names its source (`voice_loop` · `voice_audio` · `watchdog`) and ends when THAT source recovers, the seconds only a ceiling (V2-867 F0) — since 2026-11-09, narrowed 2026-11-17 · nodes 3.178 · `nucleo/workers/envelope.py`, `nucleo/dispatch/session.py`, `voice/lag.py`.
- **CRIT-R19 · Admission is a limit, not a delay.** A worker waits for room with no deadline start (the exit is his cancel) and is admitted one at a time, the next measured only once the previous runs; the floor is the deployment's own `free_floor` (V2-891, CRIT-R39): what its declared `pieces` need (ceilings + reserve), the ratio of the total only a CAP, never under the voice reserve — a block without `pieces`, and a policy without `budgets`, keep max(ratio × total, reserve); the host is SHORT under its `pressure_pieces` (+ reserve), capped by `pause_free_ratio` × total (2026-11-13: 20 % of a 48 GB laptop held every errand with 4.5 GB free); the queue's worker lane is the ceiling: `lane_width.worker` tasks at once (two), at most `browser_width` (one) ON a site (`nucleo/queue/lanes.tick`, operator 2026-11-22) — since 2026-11-09 · nodes 3.178, 3.194 · `nucleo/workers/envelope.py`, `nucleo/dispatch/session.py`, `nucleo/queue/lanes.py`.
- **CRIT-R20 · A Chromium never launches outside the worker envelope.** Without room the newest running worker nobody else paused is paused first and resumed when room returns; room undoes only its own pauses; the operator's own window is never refused; the search browser waits like a worker through `search.hooks.room` (V2-867 F2) — since 2026-11-09 · nodes 3.179 · `nucleo/workers/room.py`.
- **CRIT-R41 · A remote browser is reached, never launched.** With `ZAELAR_BROWSER_CDP_URL` or `ZAELAR_BROWSER_LEASE=1` every browser consumer (the navigator, the search browser) connects over CDP and opens a fresh context; the engine launches no Chromium of its own, an unreachable endpoint is the named `RemoteBrowserUnavailable` (never a local fallback), the boot prewarm takes no browser, and a lease is renewed only when used. Nothing configured = local, unchanged (V2-918) — since 2026-11-16 · nodes 4.550 · `nucleo/remote_browser.py`.
- **CRIT-R42 · A timed call to a platform slows down when the platform refuses.** A sync pass or a beat that asks an outside API on a timer never asks again at its own pace after a refusal: a row Google refused and the calendar read wait a next try that doubles from `RETRY_FLOOR_S` to `RETRY_CEIL_S` (or the `Retry-After` named, when longer, never past the ceiling) and clears when it is taken or on a reconnect; a failure with no answer is a short fixed retry, never a doubling; the writes are offered while the read waits; a 404 / 410 on an edit settles the row; a chat list nobody reads is asked once `background_idle_every_s`, and once `BEAT_AFTER_ERROR_S` after an answer with an error — since 2026-11-26 · nodes 4.644, 4.643 · `widgets/agenda/mirror.py`, `widgets/agenda/gcal.py`, `widgets/mensajeria/chatlist.py`.
- **CRIT-R43 · One complaint is one report, by its row's id.** The note act's receipt names the feedback row it wrote
 (`row`) and TIMELINE keeps that line; a fuller report about one the agent sent goes with `amends` set to that row — the
 model's choice by identity, never a share of words — which the receiver applies while the row is unread and otherwise
 files as a new one, so an amendment never loses a report; no row named is another row. — since 2026-11-30 (INI-042 A1),
 by id since 2026-12-05 · nodes 2.1832 · `nucleo/conversation_host/acts_tasks.py`, `nucleo/conversation_host/memory_read.py`, `server/feedback_api.py`.
- **CRIT-R21 · A LiveKit recycle never awaits the old worker unbounded.** The close is bounded and abandoned past `recycle_close_s`, the new worker is verified REGISTERED within `recycle_verify_s` and retried `recycle_attempts` times; a voice that stays dead `voice_dead_s` after a session was asked — counted from the FIRST ask it left unanswered, never re-stamped by a page that keeps asking, and from the last resume when the process was suspended since: frozen time is not time the worker failed to answer (3.198) — is an alert plus a restart under a supervisor (self-host: retries and says so once); the cold-start window `boot_grace_s` is warm-up, never degradation (V2-871) — since 2026-11-09, the resume since 2026-12-01 (V2-956 T9) · nodes 3.180, 3.198 · `nucleo/pulse/voice_recycle.py`, `nucleo/pulse/homeostasis.py`.
- **CRIT-R22 · «Voice on» is a live session, and a fresh session is never recycled.** The recycle guard reads `server.active.count` (a running `run_bot`), never the voice's index in `STATE`, and `safe_to_recycle` refuses within `session_grace_s` of the last session START whatever the timeline's mtime says (V2-872) — since 2026-11-10 · nodes 3.182 · `nucleo/pulse/homeostasis.py`, `nucleo/pulse/homeostasis_policy.py`, `server/active.py`.
- **CRIT-R23 · A starved CPU is not a dead worker.** Between two heartbeats the host's steal share (`/proc/stat`) over `steal_pct_starved`, or any cgroup throttling (`cpu.stat`), makes that window's LiveKit marks the host's: a `starved` event with the numbers, ONE on-screen notice per episode in his language, never a recycle; the pressure block carries `cpu_steal_pct` and `cpu_throttled_ms`, and a host without those files changes nothing (V2-872) — since 2026-11-10 · nodes 3.182 · `nucleo/pulse/starvation.py`, `observability/pressure.py`.
- **CRIT-R24 · A tab sleeps on its own and never reconnects without a gesture.** The browser never auto-reconnects the event stream: an error closes it, and `reconnectDecision` reopens it only while the tab is visible and a person touched it within `tab_sleep_min` (the stream's hello; 0 on an engine that never stops), with a 2 s → 60 s backoff; a hidden or untouched tab goes dormant, says so on the orb, sends no request until a gesture, and `engine.sleep` puts it to sleep (V2-872) — since 2026-11-10 · nodes 4.433, 2.830 · `frontend/app/services/presence.js`, `frontend/app/services/sse.js`, `nucleo/idle_stop.py`.
- **CRIT-R25 · Presence is a connected person; an engine woken for nothing stops in about a minute.** The idle stop counts a screen's input (a touch, a typed line, his turn) AND a visible tab with its stream open, which says so on open, on becoming visible and every minute (`voice/screens.present`, `POST /api/screens/beat {present}`) — never a stream open alone or a hidden/sleeping tab; until someone is present after boot or resume its window is `wake_grace_min` (1; `ZAELAR_WAKE_GRACE_MIN` overrides it), then the full `ZAELAR_IDLE_STOP_MIN` from the last presence or activity; workers and the next notice the engine can still FIRE keep their veto in both, and a job already past due at the check (⏻ held it) vetoes nothing (`nucleo/pulse/due.next_owed`); a widget's background tick is never real activity (`observability/identity.paced`) (V2-872) — since 2026-11-10 · nodes 2.830, 2.1658 · `nucleo/idle_stop.py`, `voice/screens.py`, `server/screens_api.py`, `widgets/background.py`.
- **CRIT-R25c · Nobody wakes the agent to leave it stopped.** The server keeps the ⏻ across a sleep and a resume
 (`nucleo/runstate.py`, persisted) and every page REFLECTS it — at boot and on coming back (`presence.reflectRunState`) —
 and never sends one: a stale «stopped» in a page's storage follows a running agent. Only a press stops it
 (`power.setPower` is the one client caller of `runStop`); an agent stopped on purpose stays stopped and still needs ⏻
 (INI-042 #46) — since 2026-11-19 · nodes 4.598 · `frontend/app/main.js`, `frontend/mobile/app/main.js`.
- **CRIT-R25d · A phone back from the background runs the new screen.** A page knows it runs an older frontend when
 `GET /api/update` answers another `ui_rev` than its first answer (V2-553); the desktop shows the reload bar, and the
 phone shell (`watch.reloadOnReturn`) reloads at once when it comes back to the foreground onto a newer one — nothing
 is in his hand then; the same frontend reloads nothing — since 2026-11-19 · nodes 4.600 · `frontend/app/update/watch.js`.
- **CRIT-R25b · The app on his phone is opened by a person, and leaving it is said.** In the native companion or a
 page installed on a PHONE's home screen (never a standalone window on a computer), coming to the foreground is a
 gesture (`presence.js::installedApp`); with music sounding in the page, putting it away is not leaving; it counts as
 input, wakes a sleeping tab and reopens its stream with `wake=1`, with nothing to press. Putting the app away says
 the person left (`POST /api/screens/beat {left}` → `screens.left`), and with no other screen on and no voice session
 open the idle stop counts its short `wake_grace_min` from that moment; a worker running or a notice due keeps its
 veto. Inside the native companion the shell leaves a hint cookie (`zaelar_app=1`) a deployment's edge may read. A
 browser tab coming to the foreground is still not a person (R24, R25). — since 2026-11-16 · nodes 4.553 ·
 `frontend/app/services/presence.js`, `voice/screens.py`, `nucleo/idle_stop.py`, `server/screens_api.py`.
- **CRIT-R26 · Nothing at boot starts the Chromium on a host that stops when idle.** `prewarm_browser` decides the search browser's warm-up (a declared value wins; undeclared, it is false under `ZAELAR_IDLE_STOP_MIN`), the first search starts the browser itself, the boot status probe leaves the browser rows `unprobed` while it is down, and loading the video card issues no search (V2-872) — since 2026-11-10 · nodes 3.183 · `nucleo/llm/prewarm.py`, `search/api.py`, `search/browser.py`.
- **CRIT-R27 · A passive tick follows presence.** With a screen open (or `background.always`) a passive widget keeps its declared cadence; with none it ticks at most every `background_idle_every_s`, the first tick a full idle period after boot; reminders are scheduler jobs and never depend on the tick (V2-872) — since 2026-11-10 · nodes 3.183 · `widgets/background.py`, `widgets/validator_actions.py`.
- **CRIT-R28 · An open the tab decided says it is a person.** Every event-stream open that `presence.js` decides (the first gesture on a sleeping tab, a retry while someone is there) carries `wake=1`; the boot open and a browser's own retry never do. The engine counts it as input (`voice/screens.touched`), so the unattended-wake grace ends with it; a hosted deployment's edge may start a stopped engine for a navigation or for this mark and for nothing else (V2-872) — since 2026-11-10 · nodes 4.433 · `frontend/app/services/presence.js`, `frontend/app/services/sse.js`, `server/voice_api.py`.
- **CRIT-R29 · A sleeping engine is woken for one instant, and listens only when something reacts.** The wake report is the earliest of the scheduler's next job, the pulse's own deadlines ahead of now (an errand's `expires_at`, a waiting row's `deadline`, an owed notice's retry when a device can take it) and — only while a connected channel that can be caught up (email, WhatsApp, Telegram; never a cluster, which keeps no backlog) has something reacting to it (a subscribed rule or an unread note that could subscribe, a row waiting for its event, a live errand's conversation, his notify or autoresponder preference) — the next pass on a `listen_every_min` grid; with none, `null`. The default triage alone is not a listener. The report goes stale by itself when its instant passes and every `_RECHECK_S` (V2-872 F2) — since 2026-11-10 · nodes 2.841 · `nucleo/pulse/wake.py`, `nucleo/pulse/listeners.py`, `nucleo/pulse/deadlines.py`.
- **CRIT-R33 · A voice room is given only once this engine's worker is registered, and the page is ready only with
 the agent in it.** `/api/token` answers 503 `voice_starting` while the embedded worker has no LiveKit id (a room born
 before it is never dispatched an agent); the page waits and asks again, leaves a room no agent joined within its
 bound and asks for a new one, and never says «ready» without the agent. — since 2026-11-10 (V2-873) · nodes 3.185 ·
 `nucleo/pulse/voice_recycle.py`, `server/livekit_api.py`, `frontend/app/services/voice-arrival.js`.
- **CRIT-R30 · An arrival is dealt with once, across processes.** The mailbox keeps a durable cursor (`UIDVALIDITY` + highest UID dealt with, trailing delivery by a poll): a new process hands over only what arrived since, asleep or not, and a renumbered folder voids it; the messaging widget asks its durable `taken` ledger BEFORE the classifier; the event router routes `<platform>:<chat>:<message>` once, so a re-delivery resumes no row and runs no rule twice. A series' notice hands over to the next occurrence right after it rings (the pulse runs `scheduler.AFTER_RUNG`) and at start (V2-872 F2) — since 2026-11-10 · nodes 2.842, 2.843 · `connectors/email/cursor.py`, `widgets/mensajeria/owner/apply.py`, `nucleo/events/once.py`, `widgets/agenda/reminders.py`.
- **CRIT-R31 · An idle engine asks to be suspended, and a resume is never a failure.** The stop flushes the wake report first (a report that fails keeps the engine up and retries in `WAKE_RETRY_S`), says goodnight (`engine.sleep`), then POSTs the sleep endpoint (`ZAELAR_SLEEP_URL`, else `CONTROL_PLANE_URL`/sleep with the service token): 202 waits `SLEEP_CONFIRM_S` to be suspended and exits cleanly if it was not, 200 is a resume already, anything else or no answer is the clean exit; every one of those decisions is taken on the pulse AFTER it looked for a resume (wall vs monotonic skew, or a long gap once a sleep was asked), and a resume starts the idle state over (the short grace again), marks the wake report stale and publishes `engine.resumed` (a system event); with no endpoint it is the clean exit, as before — since 2026-11-10 · nodes 2.1658 · `nucleo/idle_stop.py` (the decision), `nucleo/suspend.py` (the sleep and the resume), `nucleo/pulse/loop.py`, `nucleo/pulse/wake.py`.
- **CRIT-R31b · The loader moves on its own thread, from the first byte, and its words never cover it on a phone.**
 `core/preboot.js` starts the loader's animation in a worker on an OffscreenCanvas (`core/boot-worker.js`) before any
 module exists; `components/boot-anim.js` takes its size, colours and frame clock as an `env`, so it runs with no page
 and keeps moving while the page's thread loads the agent; `BootOverlay` drives that same animation (a browser without
 OffscreenCanvas draws on the page as before). On every screen — phone or desktop — the words live in a band at the
 foot (`CAPTION_BAND`) and the drawing in the screen above it. — since 2026-11-16 · nodes 4.554.
- **CRIT-R32 · One veil, one face, one press.** The screen is covered by ONE veil (`Veil.js`, both shells) whenever this screen cannot use the agent, with one face at a time by priority: stopped by him (`off`/`pausing`) over the engine's sleep (`engine.sleep`) over `starting` over the voice held by another screen (`moved`, with «use it here» and «continue here with text»); its one button wakes the engine (a gesture, so the stream reopens with `wake=1`), switches the agent on and claims the voice here — never two presses (V2-881) — since 2026-11-10, one veil since 2026-11-11 · nodes 4.434, 4.481 · `frontend/app/components/Veil.js`, `frontend/app/services/presence.js`, `frontend/app/services/power.js`.
- **CRIT-R32b · Stopped shades the whole width.** While the agent is stopped or in transit the docked chat wears the
 veil's own shade (a layer that takes its clicks) and the veil's box is centred in the window; the bottom rail and
 the top bar stay usable (the ⏻ is there). Asleep and «moved» are black over everything, the chat included.
 — since 2026-11-16 · nodes 4.555 · `frontend/app/core/shared-surfaces.css`.
- **CRIT-R36 · The voice runs in its own process; the body answers it over loopback.** `python -m voice.engine`
 (LiveKit, the VAD, the ear, the mouth; none of the brain); asked to embed it (`ZAELAR_VOICE_EMBEDDED=1`) the body
 refuses and says so (`server/boot/surfaces.voice_worker`). The body spawns it with a per-spawn token and its own pid,
 watches it like the embedded worker (`id`/`_closed`/`_connecting`) and its doors (`/api/voice/child/*`,
 `/api/turn/stream`) answer only that token from loopback. The conversation is the manager's: his words reach it
 through its ear (`conversation_host/ear_in`) and its lines are said through the voice's `/voice/say`
 (`conversation_host/voice_mouth`); a turn LiveKit still asks of the body (`/api/turn/stream`, NDJSON) replays the
 facts it carried and ends with nothing said (`remote_session.turn_lines`). The session's facts reach the body in
 order through one sender that drops a late batch instead of waiting and retries a session's start/close once; a
 request that must follow them takes the facts still queued and carries them (`body_link.ahead`; `back` when it never
 arrived) — the order is the request's own, never a wait on the sender; they are replayed through the SAME
 `agent_events` handlers against a session that answers over HTTP; what the body asks (say, reply to a typed line with
 the screen that typed it, mute, open/close the ear, clear a discarded turn, re-point the voice, close) goes to the
 voice's control routes. The ear's windows keep a p99 ≤ 50 ms while the body writes 1.5 GB and holds its interpreter
 (V2-891). A body it cannot reach is tried ONCE more a second later, then he hears «it's running slow» (i18n
 `brain_slow`), never «say that again», and his line rides the next turn as `prior`; while the body does not answer
 the sender opens at most one connection per `RETRY_GAP_S`, retrying transcripts and items at the front of the queue —
 never a new connection per batch. — since 2026-11-12 (rewritten 2026-11-21, INI-078 L1) · nodes 3.190, 3.191, 3.203 ·
 `voice/engine/pipeline/child.py`, `voice/engine/pipeline/child_session.py`, `voice/engine/pipeline/body_link.py`,
 `voice/engine/pipeline/remote_brain.py`, `voice/remote_session.py`, `voice/child_process.py`,
 `server/voice_child_api.py`.
- **CRIT-R37 · A read never waits on a LOCAL embedding past `embed_budget_ms`.** A local embedder (Ollama, fastembed) slower than the budget (300 ms) leaves the read to the lexical channel and says so; the abandoned embedding runs in a bounded pool; a remote embedder is bounded by the turn's own recall budget (V2-891) — since 2026-11-12 · nodes 3.192 · `memory/retriever/recall.py`.
- **CRIT-R38 · The engine gives memory back by a declared ladder.** Under pressure (free under the PRESSURE floor — `envelope.pressure_band`, the band the watchdog opens and closes on, never the admission floor — or the voice's lag or the body's own loop lag over its bound) the rungs of `shed_ladder` engage in order, one per heartbeat, whoever is short (`cause` engine|machine said, never a reason to stand still); recovered past the band's top (pressure floor × `pressure_band_ratio`, never over the admission floor) they release in reverse, one per heartbeat; every rung has a hand that undoes only its own (V2-891) — since 2026-11-12 · nodes 3.193, 3.201 · `nucleo/pulse/shed_ladder.py`, `nucleo/pulse/shed_actuators.py`, `widgets/background.py`.
- **CRIT-R39 · Budgets and priorities are data per deployment.** `budgets.{local,cloud}` declare the voice, the body, a worker and the browser (`mb`, `ceiling_mb`) and the free floor; `priorities` the nice and OOM score per role (a worker at an ABSOLUTE nice); an actuator reports what the host allowed and never raises; the voice's own process over its ceiling is recycled only BETWEEN sessions (V2-891) — since 2026-11-12 · nodes 3.194 · `nucleo/pulse/budgets.py`, `nucleo/pulse/priority.py`, `nucleo/workers/envelope.py`, `nucleo/pulse/voice_recycle.py`.
- **CRIT-R40 · A stalled host is not a stalled provider: the body measures its own loop.** A probe on the server loop
 (`nucleo/pulse/loop_lag.py`) reads every late wake; over `loop_lag_s` (declared beside the envelope) it is a STALL —
 recorded with its end, one `homeostasis` event «host stalled N s», a quiet shed (never a spoken line) and pressure
 for the ladder (R38), by origin (host · engine · unknown, `pulse/shed_actuators`); `GET /api/debug/loop` answers from
 the process. A host that stalled holds new workers until its loop runs again (`workers/envelope.host_stalled`), never
 blamed on a provider. Heavy work in a thread gives way every N rows and paces itself while the loop stalls
 (`loop_lag.give_way`). — since 2026-11-12 (rewritten 2026-11-21, INI-078 L1) · nodes 3.201, 3.202, 3.204 ·
 `nucleo/pulse/loop_lag.py`, `nucleo/workers/envelope.py`.
- **CRIT-R35 · A cluster wakes the brain only for what its subscription attends to.** Every subscription carries `attention` flags (`addressed_to_me`, `general_messages`, `generated_content`), written with the defaults of its kind whenever it is saved and migrated at boot: a public cluster attends only to messages addressed to us (`to` set; a broadcast arrives with `to: null`), a private one to everything. `_brain_turn(kind=…)` asks `attention.wakes` before opening anything; an unattended message is journaled and shown and touches no other state; a cluster is engaged by being subscribed or connected only with general attention, so the heartbeat never nudges a public one on its own — since 2026-11-11 · nodes 2.1707 · `connectors/meshkore/attention.py`, `connectors/meshkore/store.py`.
