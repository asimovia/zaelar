# Criteria 3 · The canvas — whose card, what runs

One section of the standing rules of the engine. How to read and change a line: `README.md` in this folder.

- **CRIT-K46 · An app's provider is a preference, its end state is real, and it iterates before «unmet».** An
 unavailable provider falls to the next one and anything needing his choice is an offer; `done_when` is THIS call's
 outcome on our side (never stale, never another actor's), every field it names is a value of the view; an unmet end
 state runs the app's declared `on_unmet` steps (bounded) before it is said; a named source is honoured for that call.
 Reviewed across every app at once. The end state is read from what the card REPORTS — what the page's player says
 it plays (`musica.here`, YouTube's `report.playing_id` through the state door), the period the chart shows, what the screen's canvas holds after a
 close, minimise or full screen — never from the order sent; a refused song is skipped by our own pick and never
 said to sound; an action that names no value it needs is refused with its field (V2-873). — since 2026-11-08 ·
 nodes 4.395, 4.396, 4.408, 5.74, 5.75, 4.440, 4.441, 4.411, 4.218, 2.1661 ·
 `nucleo/circuit/__init__.py::_next_step`, `widgets/*/manifest.json`, `zaelar-widgets-workflow.md` §2b.

- **CRIT-K1 · A verb table is not a router.** A grammar may PROPOSE (free, instant); the choice is made among DECLARED
 options — the conversation model calls one of the acts the host declares (`nucleo/conversation_host/declared.json`)
 on a widget resolved against the catalogue by id, name or declared alias (`widgets.runtime`), and a door that needs a
 decision asks the decision model among its declared choices (`nucleo/jev/`); no word table read after the model eats
 or replaces its call. — since 2026-09-22 (rewritten 2026-11-21, INI-078 L1) · nodes 2.72 ·
 `nucleo/conversation_host/acts.py`, `nucleo/jev/`.
- **CRIT-K3 · The verdict's action lands on the LIVE card**, never a bare phantom; with several cards of one type
 «close» goes to the one his last turn touched; «it» / «that» is the card his last turn acted on. — since
 2026-09-29 · nodes 2.85 · `nucleo/canvas_focus.py`.
- **CRIT-K4 · An order NAMES its target.** A show resolves the widget by the name he used (`runtime.identify_named`,
 `named_only` in `conversation_host/acts._resolve`), never by the card that happens to be open; a name nothing matches
 is a `failed` result naming the widgets there are, and two candidates are a question — never a contextual guess. —
 since 2026-09-29 (rewritten 2026-11-21, INI-078 L1) · nodes 4.160 · `nucleo/conversation_host/acts.py`.
- **CRIT-K5 · A canvas mutation needs the operator's words.** The room is not the operator: ambient speech
 reaches neither the chat nor the canvas (a turn not said to us is the ear's discard, its line deleted); no system
 note rides a turn (the notes mailbox went in V2-851 F5), so none can name a card to close or veto a show. — since
 2026-09-09 · nodes 13.91.
- **CRIT-K6 · The canvas that counts is the tab holding the voice session**; a fullscreen card covers everything
 and always has an exit; leaving fullscreen is its own, idempotent order. — since 2026-09-24 · nodes 2.91, 2.78.
- **CRIT-K7 · A descriptor is written under the cut and measured against its NEIGHBOURS** (`MAX_DESC_CHARS`); a
 homograph is closed by naming it; a number he said is a READING, not an invention, and a question asked twice
 keeps its answer. — since 2026-09-23 · nodes 2.74, 4.204.
- **CRIT-K8 · Closing a card is a TOOL, like opening one.** The manager closes a card with `close_widget`, naming it
 by its card; several cards named are several closes in one run; a close with nothing to name asks which, and
 never closes every card — that is `widget: "all"`, the one bulk close (`bulk_close.close_all`, its receipt said as
 the door's line), or with `mode: minimize` every open card one step down. A close with live work behind it (the
 browser driving a tab, an errand delivering into THAT sheet) is `failed: live_work` naming it, and a card the canvas
 reported as not on screen is `failed: not_on_screen`: nothing closes before the model, the phrase table that once
 did is gone (C5). — since 2026-11-21 (rewritten, INI-078 L1; C5 2026-11-22) · nodes 13.127, 13.180 ·
 `nucleo/conversation_host/acts.py`, `nucleo/acts/bulk_close.py`.
- **CRIT-K8b · A close that names no card closes the OTHERS, never nothing, and never in silence.** The card in use
 (the newest card a data-op ran on, still open, or one the turn kept) is spared unless his words name it; when
 sparing would leave nothing to close, everything closes; every bulk close leaves one short line in his language —
 what it closed, what is still on screen, cards by name — spoken by the doors with no model reply of their own (hard interrupt,
 the manager's canvas door). — since 2026-10-26 · nodes 3.133, 3.135.
- **CRIT-K8d · «Close all» closes ALL, and a close with no model stays in the conversation.** A close whose words
 quantify the canvas (the grammar's own reading, `interrupt_grammar.close_scope`) spares nothing — the K8b spare is
 only for a close with no total; and a turn answered without the model writes his line and its receipt into the
 dialog window like a model turn (`dialog.record_turn_without_model`), so a repair («I said all») finds what it
 repairs. — since 2026-10-28 · nodes 3.148.
- **CRIT-K10b · A card is named by what it shows, never by its id.** Every «which card?» names an instance by its
 content (title, what it was looking for, its first row), else by its kind, and two that still collide by their
 place among the open cards (`instances_nth`); the last door before the question (`widgets/instances._no_ids`)
 replaces any label carrying an open card's id, whatever the widget's `card_face` returned. — since 2026-10-26 ·
 nodes 3.137 · `widgets/instances.py`, `widgets/results/sheet_names.py`.
- **CRIT-K11 · A close order answered with a player's pause is the card's CLOSE** («cierra la música» →
 `musica:pause` closes the card, both channels through `card_close.data_close`, and the receipt says closed).
 — since 2026-10-11 · nodes 2.430.
- **CRIT-K12 · A redo is not a drag.** A re-emitted op is context-bleed only when the previous one LANDED and the
 turn did not ask for it again: the card reporting afterwards that it did not happen (`late_report.falsified_since`),
 his turn naming that card as its target (never one named to be left alone), or the redo verdict on that card make
 it a redo that runs — with or without a verdict, no phrase table. — since
 2026-10-24 · nodes 2.793.
- **CRIT-K13 · What an order changes ends where he can see or hear it, or the card says why not.** An answer that
 fills a card's list brings that face forward; a video ordered to be watched wants sound unless he muted it, and
 what the player really lets be heard is the player's own report (`audio_blocked`: the hint stays, the brain reads
 it, an agent order is told); what it shows carries the fact he needs to check it (a video's publication date).
 The state the brain reads is the player's report for the loaded video, never the order, in one line with that
 video; a late tell waits `late_report.SETTLE_S`; the card's contrary report is recorded whenever it comes, and a tell still queued is re-read against it right before it is said (`circuit.still_owed_by`).
 — since 2026-10-24, the re-read since 2026-11-30 · nodes 2.791, 2.792, 2.1696, 13.201 · `widgets/youtube/sound.py`, `widgets/youtube/library._fill_list`.
- **CRIT-K15 · A skip says what sounds now.** A list is handed to a provider whose skip lives in its context
 (`plays_lists_as_context`, Spotify) as ONE play, and a skip reports the song the player shows afterwards or says that
 nothing changed. — since 2026-10-24 (rewritten 2026-11-21, INI-078 L1) · nodes 5.63 · `connectors/music.play_list`.
- **CRIT-K16 · A player's capability is a declared op of its card, and a provider's limit is said, not faked.** List management, the queue, play modes, mute and the catalogue are ops of the music card reached through the generic widget door; what the card fires about itself (`played`, `ended`, `enrich_art`) is `"internal": true` and never offered to the model. The catalogue asks the connected account first and the free metadata next (played by its words), never coming back emptier than a play; a queue the provider cannot edit is shown read-only and an edit answers `unsupported`. The card's effects say the REAL state: the meter animates only while the player reports sounding, a paused current song wears a still marker. — since 2026-10-24 · nodes 4.264, 4.265, 5.64 · `widgets/musica/player.py`, `widgets/musica/browse.py`, `connectors/music/catalog.py`.
- **CRIT-K17 · One agent, many screens: what a request does to a screen happens on the screen that asked.** Every event carries `origin_dev` (the voice holder for a spoken turn, the typing screen for a typed one, the commissioning screen for an errand's cards, by trace within a turn — `voice/screens.py`); `event-scope.js` is the one table of what is origin-scoped (a card opening, full screen, the panel) and everything else reaches every screen; another screen gets a chip, never the card. Voice in and out live on one screen and the loser stands down on the hand-over event; any screen types (`POST /api/chat`); every widget declares `"screens"` — `shared` (a reflection, open anywhere) or `single` (takes the device's sound or picture: lives on one screen, and asking for it from another screen moves it), with `runtime.output` ⇒ `single` (`widgets/screen_policy.py`); the brain sees the canvas of the current turn's screen. — since 2026-10-25 · nodes 4.266, 4.267, 4.268, 4.269, 4.270 · a widget is done only after the two-screen test (`.meshkore/docs/ops/zaelar-two-screen-test.md`).
- **CRIT-K49 · A refused pick is replaced a bounded number of times, then said with its fallback.** Our own pick the page player refuses (IFrame API 101/150/100/2/5) is replaced by the next candidate of the same order at most `availability.WALK_MAX` refusals per order — one walk per order, shared by the music and video cards (`walk_step`/`walk_put`/`walk_spent`); past it the card keeps `player_error`, carries where it can still be heard (the watch URL, `yt.refused_at`) as data in the brain's digest, and returns a `tell` naming what the ORDER put on, in his language, said only when an agent order is contradicted (`widgets/late_report.py`). — since 2026-11-13 · nodes 4.532 · `widgets/youtube/availability.py`, `widgets/musica/sound.py`.
- **CRIT-K17b · Music plays where he asked, and «playing» is read back.** Since 2026-11-01 (operator's rule, V2-833 F2) a start ALWAYS plays in the page of the screen that asked — phone, computer or no known screen — whatever Spotify session is open elsewhere; a connected catalogue that plays only on its own devices (Spotify) IDENTIFIES the song (a search, no device) and the page player plays what it identified; where it went (`placed`) and who named it (`identified_by`) ride the event. With no page player installed, the active provider plays and a start on a device elsewhere is true only once the player reports it sounding (`confirm`). The same words again while it sounds are not re-sent. The page player (the hidden embed and the `<audio>`) REPORTS through the card's state door whether it plays, which song, its sound and volume (V2-884 step 2, the protocol every card's player shares); sound wanted and the player silent or not playing is the fact `audio_blocked` — never stored: the card shows the tap, the app's state line says it, an agent start is told against; «what sounds here» (`here`, the end state of every start) is what that report says. — since 2026-10-26 · nodes 5.65, 4.297, 4.440 · `connectors/music/__init__.py`, `connectors/music/placement.py`, `connectors/spotify/provider.py`, `widgets/musica/sound.py`.
- **CRIT-K16b · The brain sees what a card shows, and controls reach the player that sounds.** No rows is not «empty»: a card whose published interior (`prompt_digest`) says something is not reported EMPTY (`refs.items_line`). The music card publishes its live state — song, which player and where; on a provider's device, playing or paused and the volume as the provider says; the page player's own state is its report (the app's state line), never painted from the order. Pause, volume, next, the queue and the reading go to the provider the last start was recorded on (`music.sounding_provider`), the first connected one only when nothing was started. — since 2026-10-26 · nodes 4.298 · `widgets/refs.py`, `widgets/musica/data.py`, `connectors/music/__init__.py`.
- **CRIT-K18 · Each screen shows its own state, the same on the desktop eye, the desktop bar and the phone.** One derived state per screen (`store.screenState`): stopped → the grey ⏻; holder → the grey orb; speaking → the ORANGE orb, only on the screen that holds the voice (`services/orb-colour.js`, replacing «orange = listening»); voice elsewhere → the grey orb with the slashed mic, never orange, and a tap on it brings the voice here — it never stops the agent. The ⏻ means power only. Icons are lilac when on/open and grey when off/closed; the mic and the speaker only when really live on this screen. Switching the agent on goes through ONE door for both shells, the server first (`services/power.js`). — since 2026-10-25 · nodes 4.147, 4.266.
- **CRIT-K19 · ⚙ Settings is one left menu, everything reads from the left, and «Back» goes where he came from.** Settings (its sections listed under it), Appearance, Connectors and Widgets are the groups of ONE side menu, no top tabs; on a phone the menu is the first page and a section opens with «← Menu». Content is never centred: a row is a label column then a control column, both from the left, and a form's actions sit on the left, primary first. A connector page is built from the same pieces on every step and ends on «Back to <whoever opened it>» · «Close»; a card that opens a connector names itself (`openConnector` → `from`), and its «Back» closes the panel instead of landing on the list. A message about how the deployment is configured never reaches the end user. — since 2026-10-25 · nodes 2.219, 2.803 · `frontend/app/components/ConfigPanel.js`, `frontend/app/components/ConnectorWizard.js`.
- **CRIT-K20 · A result card is laid out by the space it really has; length is never the data's fault.** The results sheet stores a field whole up to a storage cap and never budgets characters for the layout; every card is a container, its text clamped to its lines for its real width with the whole text one click away («Ver todo») and in the hover title; the grid reflows by width; every card of a photo layout keeps a fixed-aspect plate (a monogram for a missing or dead photo); the list shows the declared `meta` chips (else the first facts) and the record keeps everything else; the presentation audit reports data quality (shape, links, `columns`), never a length. Tokens come from the design system, the card one rung above its sheet. — since 2026-10-26 · nodes 4.274, 4.10, 2.685 · `widgets/results/widget.js`, `widgets/presentation.py`.
- **CRIT-K40 · A result is a NAMED row, and the list's shape follows MOST of its rows.** The results sheet's door strips markup from every text slot and keeps only rows with a name — a title that is its own price, or leads with an amount (a number next to a currency sign), is a price option folded into the named row before it as a fact, else dropped; bare digits stay a name (structural, no vocabulary). A photo layout needs MOST rows to carry a photo; otherwise the list is rows and no card paints a monogram. Inside the layout a card may be drawn by its item template — `offer` (price-led, a logo at most, ≤2 chips, never a plate), `video` (16:9 thumbnail beside its text), `link` (site icon + host over a snippet) — declared in one word (`kind` on the item or the list) or, in a rows list, inferred from the fields. A push that names its errand but no sheet owns the shared sheet: another errand's rows are replaced, not appended to. — since 2026-10-28 · nodes 4.322, 4.323, 4.324 · `widgets/results/clean.py`, `widgets/results/intake.py`, `widgets/results/js/parts.js`, `widgets/results/js/card.js`.
- **CRIT-K21 · A card says where he is, and the messaging card's mail section is a mail client.** A house left of the card's title is lit with the title on its home and dims inside a section, whose name follows as the current crumb; every screen below has a way back one level. The messaging home holds only what is addressed to him — a held draft or a scheduled send lives in its own channel (email's in Drafts). The mail section is ONE left rail and a list — no folder row under the header, which names only where he is: Compose, the Inbox split into the categories the PROVIDER returns (only when the server advertises them, `X-GM-EXT-1`; never invented), each with the provider's own unread figure (the Inbox badge is its first category's, as in Gmail), then every folder the server declares (RFC 6154 roles, never read from a folder's name); the rail folds to icons, then to a drawer, by the card's own width. Pages come a page at a time, read-only; a draft is the WHOLE card and its only content — recipient, subject, text and Send · Save · Discard, found by state for «abre el borrador» — STATE that survives the card mounting after the order and an order that only names the section; on any list (and in a channel's strip) a held draft is one line that opens it, never its body or a Send button; «back» returns to the list it was opened from; each button is ONE order whose outcome the screen reads back from the state. — since 2026-10-26 · nodes 4.275, 4.278, 4.279 · `widgets/mensajeria/mailbox.py`, `widgets/mensajeria/mail_actions.py`, `connectors/email/folders.py`, `connectors/email/categories.py`.
- **CRIT-K22 · The mail card mirrors the server's membership, not only its flags.** Of the messages on screen (the pending Inbox items, the first page of a folder he entered in the last 15 min), each poll tick asks the folder which it still holds: what it no longer holds (archived, deleted or moved in his own client) leaves the card, and a folder whose size changed has its first page read again, so mail moved back reappears. One login per folder per tick, no connection held open (no IMAP IDLE); an unanswered check removes nothing. — since 2026-10-26 · nodes 4.277 · `connectors/email/membership.py`, `connectors/email/service/`, `widgets/mensajeria/mailbox.py`.
- **CRIT-K23 · His mail categories are criteria he reorganises by voice, rows of the rules table — the default is the provider's own sorting.** With no row the card lists the provider's categories as they are. «Los de Amazon que vayan a Principal» / «no me enseñes Social» is the turn model's verdict over what is declared (the categories the provider returned, a sender he named) → `mail_sort` → a `pref` row at `widget:mensajeria` (`mail_route:<sender>` = category, `mail_hide:<category>`) in his words; code composes routes into the provider's own query, so the list and its count follow, and hides an entry from the rail. Listed and removable by id in the card, by voice and in ⚙ Settings → Rules; a category the provider never returned and a sender that is not an address, a domain or a word are refused; nothing moves in his real mailbox. — since 2026-10-26 · nodes 4.280 · `widgets/mensajeria/mail_rules.py`, `widgets/mensajeria/mailbox.py`, `connectors/email/categories.py`.
- **CRIT-K35 · A repaint never moves him.** Every repaint of a card goes through one door that keeps where he is: a scroller that declares itself (`data-scroll-key`) keeps its bottom if he was on it, else the same row at the same offset; a chat opens on its latest message (`data-open="bottom"`); the focused field (`data-keep`) gets its focus and caret back, its value being its own buffer's job. — since 2026-10-27 · nodes 4.305 · `widgets/mensajeria/widget.js` (`_captureWhere`/`_restoreWhere`).
- **CRIT-K36 · A send from his own hand is his order, and it is answered.** The card's Send is ONE order with the box's text naming its conversation (never «the most recent draft»); what cannot leave is refused before it is queued; every connector's reply drain echoes the order's `ref` on success and publishes `msg.send_failed` with the reason on failure, the owner settles the card's outbox row, and the box keeps his text until the row says it left — refused, failed or unconfirmed, the text stays and the reason is shown. — since 2026-10-27 · nodes 4.304 · `widgets/mensajeria/card_send.py`, `widgets/messages/sent.py`.
- **CRIT-K37 · A conversation is named by his contacts first, through one resolver.** `directory.namer`: the contact holding the conversation, then the contact whose phone (a phone JID only) or address its id carries — unique, or nobody — then the platform's own display name, then the bare id; applied once to the whole messaging view and to the voice lookup. A chat has ONE name on every surface: its header, its row in the list and the state line read the conversation's own name first, an inbound sender's profile name only as a fallback; a group keeps its subject. His own downloaded media plays in the thread like what he receives (`store.with_media`, both doors). — since 2026-10-27 · nodes 4.306, 4.307 · `widgets/directory.py`, `widgets/messages/names.py`, `connectors/messaging/store/`.
- **CRIT-K38 · A header that stays put is not in the scroller.** A card's own fixed band (title, sub-header, tab bar) is a `flex:none` child of a root that fills the card, and ONE region below it scrolls, starting at the band's bottom edge — never `position:sticky` against the card's padded scroller, whose inset is a window the content scrolls through. That region declares itself (`data-hb-scroller`) and both hosts' `ctx.top`/`ctx.scroll` move it (else the card's own scroller); a data repaint keeps its offset. — since 2026-10-27 · nodes 4.309 · `widgets/results/widget.js`, `frontend/app/widgets/desktop.js` (`_scrollerOf`), `frontend/mobile/app/shell/Deck.js` (`scrollerOf`).
- **CRIT-K39 · An app's page says only what its manifest declares, on the desk and on the phone alike.** The launcher lists the catalogue the Apps tab reads (System · Custom) and shows the selected app's page, built ONCE (`apps-catalog.js`) for both shells. Desk: the rail's corner icon opens a window; one click shows the page, a double click or «Open» opens the app and closes the window. Phone: an «Apps» entry in the ☰ menu; a tap shows the page (no double click on touch), «Open» opens the app on the deck and closes the menu; every control ≥ 44px. Opening is `hb:open-card`, which both hosts (desktop.js, Deck.js) listen on. The page is `/widgets/<id>/about`: owner, created, licence, what it does (`widgets.<id>.about` in his language, else the manifest `description`) and the live connectors serving its declared `uses` (`connector:<family>`) (read with `serves`); a field the manifest does not declare is absent, never a placeholder. — since 2026-10-27 · nodes 4.315, 4.316, 4.317 · `widgets/about.py`, `frontend/app/components/apps-catalog.js`, `AppsWindow.js`, `frontend/mobile/app/shell/AppsPane.js`.
- **CRIT-K24 · A message to someone has ONE body: its held row.** An action that writes free text on a card declares the field (`text_field`); a card that holds outbound messages declares `claims_text` and answers `claim_text(text, title)`. At the one door (the turn's data door and `server_api._dispatch`) a text that is a version of a held draft — most of its content, or a good part of it while naming the draft's own recipient address; overlap measured, no word read for its meaning — is written to that row (`save_draft`), the draft card comes up through the canvas door, and the redirect is on the timeline. A document that only mentions the address stays a document. — since 2026-10-26 · nodes 4.281 · `widgets/text_home.py`, `widgets/messages/held.py`.
- **CRIT-K25 · A held draft is part of the agent's state while it exists, whichever cards are open.** It reaches the prompt from ONE source, its pending-work row (`pending_rows` → `nucleo/pending_work.py`): recipient, subject, a bounded excerpt and the actions that act on it (`open_draft` / `draft` / `send_draft` / `discard_draft`, only those the card declares) with the payload that names it. The card's digest does not repeat it. — since 2026-10-26 · nodes 4.282 · `nucleo/pending_work.py`, `widgets/mensajeria/data.py`.
- **CRIT-K26 · A worker never runs the operator's own controls of a card.** An action a widget declares
 `"worker": false` (its view navigation and settings) is DENIED to a Brain Worker at its one door
 (`worker_policy.operator_only`); the same widget's other declared acts still pass. — since 2026-11-21 (kept from
 2026-10-26, INI-078 L1) · nodes 2.5 · `nucleo/cli/worker_policy.py`.
- **CRIT-K27 · What was sent is read from the record of what left.** A widget's `recent_facts` lines reach every turn through `nucleo/pending_work.fact_lines`; the mail card's are its sends of the last half hour as the connector sent them (head and tail of the body, so the signature is there) and what is still leaving, marked as not left yet. The timeline records the body a send of this card left with (`widget/sent` on `mensajeria`, from the connector's echo), never what he typed in his own app. — since 2026-10-26 · nodes 4.283 · `widgets/mensajeria/inbox_read.py`, `widgets/messages/sent.py`, `widgets/mensajeria/owner/`.
- **CRIT-K48 · A mail is named once: the card's veto and its action resolve it alike, and «held» means holding THAT message.** An `open` by `n` or `name` resolves through ONE resolver (`actions/open.resolve_ref`: the list on screen, the conversations held, then what the card last found, by a shared word) that both the backed route's read-only veto (`answers._open`) and the action ask — a veto never refuses what the action would open. The card holds a mail only when a pending row or a thread message carries its id; an empty thread under the same address does not, so the found mail is asked back (`found_mail._held_mail`), and opening it while it is on its way keeps the conversation open (`opening`) instead of auto-closing on nothing. — since 2026-11-13 · nodes 4.531 · `widgets/mensajeria/actions/open.py`, `widgets/mensajeria/answers.py`, `widgets/mensajeria/found_mail.py`.
- **CRIT-K28 · Reading a card answers from what its screen holds.** With a draft or one mail open on the mail card, its `read_query` returns that object (recipient, subject, body — a stranger's words fenced) and does not search the inbox; with a list on screen the inbox is searched as before. — since 2026-10-26 · nodes 4.284 · `widgets/mensajeria/inbox_read.py`.
- **CRIT-K30 · Only the engine changes the canvas, and every change says who made it.** The browser never opens, closes or moves a card from words (interim, spoken or typed); a card opens from an engine `widget show` (verdict, tool). Each host names a cause for every show/close at its call site (`by`), the canvas report carries it, and only a gesture of his hands keeps `user` provenance — client code is `client:<cause>` (unnamed: `client`) on the timeline and to the arbiter, and no screen obeys either back. The observability stamp is CRIT-R12. — since 2026-10-26 · nodes 4.115, 2.813 · `frontend/app/services/sse.js`, `voice/canvas_src.py`, `server/canvas_api.py`, `version.py`.
- **CRIT-K31 · A phone shows every card whole: the shell's touch floor, its two exceptions, and the keyboard.** On the phone every control in a card is at least 44px and a text field 16px (below that iOS zooms); a row that directly holds controls wraps rather than push the card sideways — EXCEPT a row that manages its own width (a tab strip `role="tablist"` that scrolls sideways, a thumbnail rail or a title that ellipsizes beside its close, `data-strip`) and a box that directly holds a text field, which is one control: it never wraps and grows with its field. While a field inside a card has focus and the visual viewport is shorter than the screen, the deck covers only the visible part and the dock steps aside. Hover-only affordances do not hold space on a touch screen, and one tap opens what a double-click opens. Each app is checked in the REAL shell on iPhone 14 (WebKit) and Pixel 7 (Chromium) and its screenshots are looked at. — since 2026-10-26 · nodes 4.300, 4.301 · `frontend/mobile/app/styles.css`, `frontend/mobile/app/shell/keyboard.js`, `tests/browser/e2e/mobile/phone_pass.py`.
- **CRIT-K32 · The phone's deck has a HOME, a top bar and one-finger paging.** Page zero is the home, and it draws NOTHING — no greeting, today, hint or tiles: the agent's face on the dark ground, or the dark ground alone with the face off (V2-928, operator 2026-11-19; node 4.595); the open apps are a swipe or a pip away. Every card wears ⌂ · ‹ · name with k/n · › · × as 44px targets; the pips above the dock count the home plus every card, the current one lit. One finger pages anywhere when the swipe is clearly sideways (48px, 2:1) and did not start on something that scrolls or drags sideways on its own (unless from the screen's edge); two or three fingers still page; a finger that commits to going down first is the widget's. The engine's `minimize` lands on the home; the Android back goes home before it leaves. The dock is 64px plus the safe area once, the orb rises above its edge, and a card ends exactly at the dock's top; with the keyboard up the surface holding the field (card or sheet) covers the visible part and the dock is gone. — since 2026-10-26 · nodes 4.19, 4.87, 4.300 · `frontend/mobile/app/shell/Deck.js`, `frontend/mobile/app/styles.css`, `frontend/mobile/app/shell/keyboard.js`.
- **CRIT-K50 · A card brought to the front is SEEN.** Both hosts knock on ONE door (`frontend/app/widgets/card-front.js`)
 for every show that is not a background or restore one, and for a full screen; whatever covers the screen gives way —
 on the phone every page over the deck closes (chat, menu, widgets, settings…), on the desktop a FLOATING chat wall
 covering ≥35 % of the window folds (a docked column never covers a card and stays). A worker's background show never
 takes the screen. — since 2026-11-16 · nodes 4.317, 4.246 ·
 `frontend/app/widgets/card-front.js`, `frontend/mobile/app/shell/pages.js`, `frontend/app/components/ChatWall.js`.
- **CRIT-K51 · A widget's name is the same name in the plural.** `widgets/runtime.identify` answers by exact name/alias
 first; only when that names nothing at all does a second pass fold grammatical number on both sides (EN/ES,
 `_sing`/`_canon`), still word-aligned — an exact name always wins. — since 2026-11-16 · nodes 4.551 ·
 `widgets/runtime.py`.
- **CRIT-K52 · The phone's ☰ is the person, its chat is the agent — as the desktop's top bar and wall.** ☰ = account
 (on the web) · Energy · Settings · Voice · Connectors · Feedback · the computer (read only) · desktop version ·
 delete (in the app); the chat page = Chat · Processes, the live count on 💬. The connectors list is ONE component
 both shells draw (`frontend/side/conectores/conectores.js`); its «Connect» on the phone opens the desktop's settings panel on
 that connector by link (`core/config-link.js`, `?config=…&back=m`, never a sticky shell choice). The dock is three a
 side: ≡ · 💬 · ▦ | orb | 🎤 · 🔊 · 🤖. — since 2026-11-16 · nodes 4.317,
 4.492 · `frontend/mobile/app/shell/MenuSheet.js`, `ChatSheet.js`, `ConnectorsSheet.js`, `DockBar.js`.
- **CRIT-K33 · An errand runs behind the screen.** A card action that a rung runs instead of a worker (the catalogue rung, the card that answers a search, the order carried out after a read) brings its card up only when its output exists only on screen (`present.mount`), when it is a lens (`data.read`) over a closed card, or when the turn's verdict says `canvas = show`; otherwise it runs and the visibility flag stays where he left it, and the refusal is emitted. A lens is never such an action for an errand whose deliverable has its own box (a document, pictures — the surface verdict when it is sure, else the `surface` the escalation itself declared) unless the verdict says `canvas = show`: the catalogue rung leaves it to the worker (`a_view_is_not_the_deliverable`; V2-851 F2: the promise-pass clause died with the promise repair), so talking about a card's content, or an errand that will read it, does not open it. A browser card — the base one included — with no live task behind it is never restored on reload, on either host. — since 2026-10-27 · nodes 4.87 · `::a_view_is_not_the_deliverable`, `frontend/mobile/app/shell/Deck.js`, `frontend/app/widgets/desktop.js`.
- **CRIT-K44 · A refused card action hands back its declared shape.** At the one door every caller shares (`widgets/server_api.brain_action`) a refusal carries the action's DECLARED `payload` and, when the card named no field, the first declared key the call left out as `field` — level 2 of the action, given only on a refusal, never added to a prompt up front; a worker's bridge forwards it beside `detail/options/field`. Manifest payloads are prose, so nothing is coerced. — since 2026-11-08 (V2-860 T2.7) · nodes 2.1633 · `widgets/action_shape.py`, `nucleo/cli/worker_api_exec.py`.
- **CRIT-K47 · A periodic job is an object with one reader and one door by reference.** The scheduler's rows are read as a card's items (`scheduler.ref_index`: `{id, label, field, hint}`, a short label) by the turn's live record and by a worker (`act schedules`); `cron.cancel` takes an id or the label he says, resolved by the cards' resolver (`widgets.refs.match`, a stale id is no row), and its answer is the end state — the job is no longer listed — so a miss is said with the jobs that exist, never «cancelled». An order over a job is a turn act: the door declares it once (`scheduler.TURN_ACTS`) and the escalate and capability-gap questions read it. Jobs are created by asking, never by a hand-filled form (V2-883) — since 2026-11-11 · nodes 4.486, 4.193 · `nucleo/pulse/scheduler.py`.
- **CRIT-K53 · The agent has a face, behind every card, and the eye is hidden.** The desk draws the chosen face (Porcelain by default) above its backdrop and under every card, never catching a click; it moves its lips from the agent's own audio stream (observed, never played again), is never a statue (random idle actions, accents on its speech) and exists only while presence is on — off means no canvas, no loop, no audio graph. The orb lives in the bottom bar (the eye is hidden, not deleted) and the bar's swap, the top bar's ☺, Settings ▸ Presence and the voice (`controls` presence_on · presence_off · presence_settings) all go through ONE door, `presence/state.js`; the choice is kept per account in `/api/settings` `presence`, sanitised. On the phone the home draws nothing, so the face is all there is on it (it stops drawing under a card or a page), switched from the ☰ page, chosen on its own Presence page; «open the presence settings» opens the page of the shell that heard it (`state.openPresencePage`). — since 2026-11-17 · nodes 4.133, 4.566, 4.567, 4.569, 4.595 · `frontend/app/presence/`, `frontend/mobile/app/shell/PresenceSheet.js`, `config/settings.py`.
- **CRIT-K54 · «Look at me» runs on the device and only while asked.** The face turns its head and eyes toward the person the front camera sees (an on-device detector, vendored picojs: no model, no API, no frame, box or number ever leaves the page), or inside the iPhone app toward where the AirPods say the head turns (the app's `window.ZaelarNative.headMotion`, the contract in `presence/head-motion.js`); a lost person hands the head back to the idle life. Each source has ONE switch per device, OFF by default, and the camera runs only while its switch is on, the face is on, the tab is visible and the face is not covered — with a badge on screen that turns it off; a refusal turns the switch back off and says why. — since 2026-11-17 · nodes 4.570 · `frontend/app/presence/look*.js`, `LookAtMe.js`, `head-motion.js`.
- **CRIT-K55 · What the hand can do on a card, the model can do, offered by the screen it is on.** Every control that changes what a card shows is a declared action, and the card reports its `screen` (an enum of `state.report`) plus a field per active filter. An action may declare `"on": [<screen>…]`; with none it is global. ONE reader splits them (`brief._offered_action_names(screen=…)`): the prefix's index carries the globals, the card in front adds the actions of the screen it reports (none known → all), `read_widget` gives all of them grouped by screen; `on` trims only the offer, the act's door is unchanged. Ratchets in the widget shape test: every `on` is a value of its card's screen enum, every action a card's JS fires is declared, and a handler that reaches no action is counted per card and the count only shrinks (`CLIENT_ONLY`). — since 2026-11-22 · nodes 7.136, 3.147 · `widgets/brief.py`, `nucleo/conversation_host/memory_read.py`.
- **CRIT-K56 · A document reads itself aloud to its end, as a producer.** The sheet declares `read` and a `runtime` (`produce`, `suspend`, `resume`,
 `active_when`), so the global stop, «stop» on what plays and the stopped-agent gate hold for it with no code of its own. The walk
 (`widgets/documento/aloud.py`) hands the voice one paragraph at a time through one door (`voice_mouth.passage`): it never starts over his voice, the
 echo guard compares against the paragraph sounding, and it is never a line of ours (no row in the conversation window). The place moves only when a
 paragraph ends whole; a cut, his voice or a stop ends the reading and keeps the place, and `resume` goes on from there. A new document ends it; with
 no voice session `read` refuses. `read.from` is TEXT OF THE DOCUMENT (a section's title, a phrase of the passage) or its one declared value `start`
 (the beginning); with none the reading goes on from where the sheet is. A `show` whose body is a PART of the document already on the sheet is
 refused and the sheet stays whole (the way is `goto` or `read`); an outline of its headings alone is a new document. The act's receipt says
 `sound` and how many `paragraphs` there are to read: the reply is written, never spoken over the reading, and names only what is there. — since 2026-11-30
 (INI-042 H3; `from` and the part of the sheet 2026-12-04) · nodes 4.720, 13.90 · `widgets/documento/aloud.py`, `nucleo/conversation_host/voice_mouth.py`.
- **CRIT-K57 · On a phone a loading card is one small quiet ring above the orb.** The loader is a ring in the theme's ink above the dock; the card under
 it is transparent and lets touches through, and no card rule deforms it. — since 2026-11-30 (INI-042 H11) · nodes 4.719.
- **CRIT-K58 · A group's members are a page, and what is said of them is what is known.** The members face holds ONE page of
 the rows the platform gave (its declared `abilities.members.page`), searched on the server by name, phone and handle;
 its search and its pages are the screen's state, so the box and the voice are the same act (`open {tab: members,
 search, more}`); an act that changes nothing writes nothing, and a search answers with the face alone. Its counts are
 the honest ones — how many the group has, how many match, how many are on screen, what the platform caps, and members it
 does not let him see as a reported fact with its date, never an empty list. What a platform does (paging with a total,
 searching on its side) is a declared ability read by the one reader, never a platform's name in the card. What the
 store keeps is bounded per chat and in total, the group answered longest ago first; a member list is never written to
 the directory, the memory or the archive; the brain reads the count, the admins and at most ten names of the page on
 screen. — since 2026-12-01 (V2-955 M5b) · nodes 4.725 · `widgets/mensajeria/groups.py`,
 `connectors/messaging/store/members.py`.
- **CRIT-K65 · His hand is answered by the screen before the server.** A navigation he taps is painted at once from
 what the page was last given — never from a store of its own — and the acts that move him travel one at a time, in his
 order, so the server sees what he did in the order he did it. When the road is empty the server's answer is what is
 on screen: it owns where he is, and a refusal, a different place or no answer at all end with him there and the
 reason said. A loading state appears only when the answer is slow. A view never goes
 backwards on screen: an act's answer says the revision it was built at, and it is not painted over a later one. — since 2026-12-02 (V2-955 M6) · nodes 4.736 ·
 `widgets/mensajeria/js/going.js`, `widgets/state.py`.
- **CRIT-K64 · His people are offered from the directory, a page at a time.** A list he chooses a person from is the
 directory's own, closest first, searched on the server; it shows who he can be written to now and says how many he
 cannot, as a number. Choosing is the act that already opens a conversation, by the row chosen. What tells two
 namesakes apart may be on his screen; what the brain reads of that list is that it is open, how many and what he
 searches — never a person's row. A group is made of the people ticked there, where ALL of them can be: the platform
 is derived, a choice only when more than one fits, and whoever cannot be there is named before it is created. — since 2026-12-01 (V2-955 M5c-2c-2) · nodes 4.730 · `widgets/mensajeria/picker.py`,
 `widgets/directory.py`.
- **CRIT-K63 · A conversation that does not exist yet opens empty and leaves nothing.** Opening a person is the same
 act whether or not he has ever written to them; who it is and by which channel is read by the door every send uses.
 An empty conversation is only what he is looking at: it makes no thread, no row of his list and no archive entry
 until something is sent or typed, and leaving it leaves the store as it was. A person is named by an id only by his
 own hand, from a row the screen holds; an act of the screen that is refused is shown to him. Looking someone up
 invents no message and leaves no question of a send behind. What he writes there is a first message to that person,
 and when its receipt names the chat by the platform's own id the conversation in front of him follows it: one
 conversation, one row. — since 2026-12-01
 (V2-955 M5c-2c-1) · nodes 4.729 · `widgets/mensajeria/person.py`.
- **CRIT-K62 · What a platform limits is a declared fact with its source.** How many people a group holds is a value
 of the platform's catalogue entry, for the kind of group the connector creates, with the page's own sentence, its URL
 and the date it was read — a search result is not a source. A group that would pass it is refused before anything is
 queued, with the number; where nothing is declared or the size is not known, the platform answers. The screen names
 what it acts on by the act's declared fields and pins WHICH by an id of its own — the group in front of him, a member's
 row — so a namesake is never touched. — since 2026-12-01 (V2-955 M5c-2b) · nodes 4.728 · `widgets/mensajeria/groups.py`,
 `connectors/catalog/whatsapp.json`, `connectors/catalog/telegram.json`.
- **CRIT-K61 · A group's invite link is a key.** It is read from the platform only when he asks to see it, and made
 only where there is none and he asked. What is read waits in memory for the screen that asked and is answered only to
 his own hand; the store, the view the widget is painted with, what the brain reads, the bus and the log learn that a
 link exists, never the link, and it is never spoken. Ordering its revoke takes it off the screen at once. A question
 the screen asks before what cannot be taken back is the act's own, built by the one builder. — since 2026-12-01
 (V2-955 M5c-2) · nodes 4.727 · `widgets/mensajeria/group_info.py`, `connectors/messaging/link_box.py`,
 `connectors/telegram/group_link.py`.
- **CRIT-K60 · A group of his is changed by one act, and only what cannot be taken back asks.** Its name, its
 description, a member's role and its invite link revoked are ONE declared act for the screen and the voice. What is
 offered is what the platform declares (a role is a value of its list, never a field of the act), read by the one
 reader; a change it does not declare is refused as a fact, never tried. A revoked link asks once — the old one dies —
 and the rest run on his order. Each change of a call is its own order with its own receipt, so what the platform took
 is confirmed and what it refused is said as only that. «He is not an admin» refuses only what the platform declares
 admin-only, and only on a known, dated fact (a name or a description is every member's by default); unknown, the order leaves and
 the platform's refusal comes back as a declared reason, never its sentence. A connector makes no link by itself:
 revoking reads the one that exists. The group's row echoed with the order's reference is what confirms the change. —
 since 2026-12-01 (V2-955 M5c-1) · nodes 4.726 · `widgets/mensajeria/group_edit.py`,
 `connectors/telegram/group_edit.py`, `connectors/whatsapp/service/group_edit.py`.
- **CRIT-K59 · A chat he may not write in is known from the platform, with its date.** Only a reported, recent `false`
 refuses a send before it is queued (unknown never blocks); the refusal says since when and asks the platform to read
 that chat's rights again, at most once per chat per interval, so a «no» that went stale is corrected and a refused send
 never loops. A send the PLATFORM refuses for rights carries the connector's declared reason on the failed order, and
 the chat is known as such from then: a card never reads a platform's error text. — since 2026-11-28 (V2-955 M5a), the
 re-read and the declared reason since 2026-12-01 (M5b) · nodes 4.718, 4.725 · `widgets/messages/outbound/queue.py`,
 `connectors/messaging/ingest.py`.
- **CRIT-K66 · A widget whose central requirement is impossible today is installed only on his answer.** The draft
 states what it was asked in `requirements.json` (never carried into the catalog), each requirement with its `fit`
 (`rails`, `degraded`, `impossible`); a central one that is impossible names in `decided` the `ask_id` of his answer
 about the substitute. The install door holds every draft to it: no file is refused, and the id must be a question
 of THIS row that declares the requirement it decides (`ask --decides <id>`) and that he did not answer no (the
 row's record, `asker.answered`, matched by identity); with no row nothing central-impossible installs. —
 since 2026-12-06 (INI-083 N6, F1) · nodes 4.742, 4.743 · `widgets/acceptance.py` (`unfit`), `widgets/install.py`,
 `nucleo/circuit/asker.py`.
- **CRIT-K67 · What is installed never goes down, and that is part of the door's verdict before his yes.** A
 criterion met in the widget he has that a draft drops or no longer meets refuses the draft in the install door's ONE
 verdict (`install.refusal`), read before he is asked (`checked_green`, the moment before the question) and again under
 the lock: he is never asked about a draft the door would refuse. That verdict is the WHOLE door — what the draft
says it was asked (`acceptance.unfit`) and his data copied into it (`his_data.copied`), then the check — so no yes of
his is spent before a later part refuses (INI-083 N3-rest). Only his yes to a question of this row that declares
 the criterion (`ask --decides <its id>`, not declined, the row's record) retires it (`acceptance.retired`); nothing
 else does. — since 2026-12-07 (INI-083 N3) · nodes 4.1 · `widgets/install.py`, `widgets/acceptance.py`,
 `nucleo/cli/worker_api_widget.py`.
- **CRIT-K68 · A draft's `requirements.json` is judged in its shape by ONE validator, wherever it is read.**
 `acceptance.shape` is used by its writer verb (`widget requirements`, which says a bad shape at once and writes
 nothing) and by every verb that reads the file (`check`, `install`): a file in another shape is refused at the next
 verb, naming the verb that writes it in its own. A hand-written file in the right shape is fine; no stamp. What it
 OWES is said at the same door: each central requirement impossible today with no question of this row deciding it
 (`acceptance.undecided`) comes back with the writer's answer (`owes: ask --decides <id>`), before anything is built,
 and `check` refuses with the same `acceptance.unfit` that `install` reads (INI-083 F2-EN). — since 2026-12-07
 (INI-083 N15, F2-EN) · nodes 4.749 · `widgets/acceptance.py`, `nucleo/cli/worker_api_widget.py`,
 `nucleo/cli/widget_build.py`.
- **CRIT-K69 · A requirement cites what the row took; its origin, not its label, makes it central.** Each requirement
 says `by: said <id>` (the words that started the row, `request`; an answer the door took as a change; an answer to a
 question that decides) or `by: deduced`. What he said is central whatever `central` says; a `said` id must be one the
 row took (`acceptance.taken`, from the row's record, classed by the door that received it); everything the row took
 must be cited (a decision by the requirement or criterion it names). A «go on», or a yes to a question that decides
 nothing, binds nothing; an empty id names nothing and cites nothing. Not covered: citing an id does not prove the
requirement says what he asked; and his words delivered to a running worker, or on a reopen, carry no id on the row,
so they bind no citation (the general form, for later: the delivery door records each delivery with its id and
`taken` reads them). — since
 2026-12-07 (INI-083 N6-b) · nodes 4.750 · `widgets/acceptance.py`, `nucleo/circuit/asker.py`,
 `nucleo/cli/worker_api_answer.py`, `i18n/genesis/*/voice.json`.
- **CRIT-K70 · What of his a widget reaches leaves only to the hosts his one yes named.** His data and every sensor
 of his device (`device.<sensor>`, whichever) are his (`access.his`). Installing asks when the draft reaches something
 of his the installed widget did not, and when a widget that reaches something of his calls a host his earlier yes did
 not name; the one question names both, and nothing more is asked while it runs. A host outside `uses` is refused at
 the one door (`fetch`, `host_allowed`); a manifest with no `uses` has network only when the widget came with the engine,
 by its folder (`paths.is_repo_source`), never its name. The question covers only what leaves through that server door
(`access`): the app's page has no network policy, so what `widget.js` sends from the screen, or a widget's code that
calls the network around the door, is not covered. Plan (C3, after the release): a generated widget's screen renders in
a sandboxed iframe whose content policy is built from its declared hosts. Known limits: a widget that stored his data
can add a host in a version that no longer declares the read, and no question is asked (the question follows what the
draft reaches, not what it already stored); the question when the hosts grow names all its hosts, not which one is
new. — since 2026-12-07 (INI-083 N8) · nodes
 4.755 · `widgets/access.py`, `i18n/genesis/*/voice.json`.
