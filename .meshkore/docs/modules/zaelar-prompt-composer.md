---
title: The prompt composer — awareness, focus, recall and the cache
category: modules
updated: 2026-11-26
owner: ricart
status: design accepted, built in phases (layers, HIM, the timeline, their snapshot and recall built)
---

# The prompt composer — what the conversation model reads, and in what order

`conversation/composer/` (the pure function) and the host's Memory port (`nucleo/conversation_host/memory_read.py`,
`prefix.py`, `open_block.py`). Map view: `views.composer` in
`.meshkore/docs/architecture/zaelar-architecture-map.json` — what is not built yet is a `planned` piece there, drawn
dashed. Mechanism only.

## In three lines

1. **Awareness** — what always travels, ordered from what never changes to what changes every turn: who he is, the
   days before, today, the conversation, and now. It only grows at its end, so almost all of it is a cache hit.
2. **Focus** — what memory has on what he just said. The engine puts it last, with no model, and it changes only when
   the topic changes.
3. **Recall** — when something is still missing, the model asks for more (memory, the literal dialogue, tasks, a
   widget's data); if it is not there, it asks him.

Focus and recall read through the SAME door. There is no new piece: the composer goes from four loose fields to one
ordered list of layers, and almost every reader exists already.

## Today (built)

`compose` returns `PromptParts`, and `PromptParts.layers()` is the ONE order every client builds from (the model's
messages in `nucleo/conversation_host/model.py`, the run's `prompt` event): `PREFIX · HIM · TIMELINE · TAIL ·
INPUT`, each layer with its role (system text, today's turns and lines, the user's batch) and its stable mark.

| Layer | What it carries | Where |
|---|---|---|
| PREFIX | who is who, the language, how it speaks, the declared catalogue of reads and acts, the widgets' index | `conversation_host/prefix.py` |
| HIM | the facts about him the state reflects (`memory.operator_fields`: the slots' register, his name being the prefix's PERSON), critical facts, tastes, then the salient things for what is left of `him_tokens` (500), written by id, never an errand (`memory.ERRAND_KINDS`) | `memory_read.py` (`MemoryRead.him`) |
| TIMELINE | today and yesterday (`timeline_hours`, 48 — bounded by its token marks, not the clock): what is folded as ONE system message, then the turns since the fold point — his with their clock time, ours cut to what was heard — and, between them as system messages, the lines of what ended: a task of his as history (how it ended, title, result; a failed one without its reason; never its #n) and an act of ours whose action carries `data.write` | `composer/timeline.py`, `composer/compose.py`, `memory_read.py` (`MemoryRead.ended`) |
| TAIL | NOW, OPEN (open tasks, and the ones ended within the hour), ARRIVED, PRESENT, the widget in FRONT, the SCREEN, the next days, a lost voice — sharing `state_tokens` (1600), each block at most a third | `memory_read.py`, `open_block.py`, `composer/blocks.py` |
| INPUT | his batch, each entry with its id, channel and time | `composer/blocks.py` |
| Reads | `recall` (the memory's one door, by where and when), `read_widget`, `read_state`, `web_search`; `max_reads` 3 per run | `tools_read.py`, `memory/api/recall.py`, `nucleo/genesis.json` |

HIM is kept as it was sent in a row of the manager's store (`composer/snapshot.py`, table `composer`): it is sent
again byte for byte — after a restart too — and rewritten only when what memory reads of him differs (`first` with no
row, `changed`); a read that failed sends what was kept. TIMELINE only grows at its end and is kept the same way
(`composer/timeline`: what is folded and the point it reaches); it is rewritten only for a cause said on the run's
`composed` event: `fold` (past `timeline_high`, 6000 tokens, or `timeline_max_turns`, 120 literal turns, the oldest
literal turns fold into episode lines until it is under `timeline_low`, 3000, and half that many turns), `session`
(after `session_gap_ms` the session before folds whole) or `reopened` (a TASK open again leaves the fold; an act
accepted is final and never leaves that way). Nothing folds in a run where what ended could not be read: its lines
before the new point would be lost. An episode line is the cut `memory.day_ledger` makes, over the manager's own turns: turns
with no silence longer than `episode_gap_ms` (12 min) and at most `episode_max_turns` (10) of his, by when it started
and ended, what he opened with, what was answered first and how it ended. A line of what ended never becomes an
episode; a line of ours whose sound is not settled never folds; in a rewrite, what is older than the day leaves, and
the fold keeps at most `folded_share_pct` (67) of the low mark: the oldest EPISODE lines go first, a line of what ended
only when no episode is left — still reachable by recall. A run reads at most `timeline_rows` (400) of his newest
entries — by their kind, since the day began, so the world's events in the same inbox never push them out — and of our
newest lines: a bounded read.

A figure in the reply may rest on what the engine put in these layers from its own stores (operator, 2026-11-24):
HIM, and TIMELINE's lines of what ended (time, title, result), the clock time of each line, episode and turn of his,
and what he said there — every turn of his and what an episode quotes of him, kept apart as the episode line is built
— cited as `HIM` / `TIMELINE`, a clock time read in its spoken forms as NOW's (`timeline.evidence`,
`claims.his_words`), each counted (`evidence_timeline`, `evidence_him`). Never what an episode quotes of our replies,
nor a line of ours: what we said is no evidence for itself. The check is a shadow by default: a figure with no source
goes out as written and is annotated (`conv_run/claims_unsourced`), see `zaelar-conversation.md`. The prefix, with the whole catalogue, is by far the largest part of the prompt, so
most of its tokens are already served from the cache; the layers below are what CONSERVE that as memory and the
conversation grow.

## The screen, the widgets and the world in the tail (UI state)

What the models read of the screen, of each widget and of every connected service, how each of those gets there with
a screen or without one, and what is not covered yet. Each widget and connector doc links back here: a connector that
learns of a change made outside Zaelar feeds this section, and a gap here is a gap in what the model knows.

### The rule

A widget's state (what plays, what is loaded, the countdown, the open chat) is the widget's own and is the same
whether its card is in front, behind, minimized, in a hidden tab, or on no screen at all. **Visibility is one flag per
widget, never the source of its state.** What a screen reports CONFIRMS or CORRECTS that state (it sounds, the browser
blocked it). What nobody can confirm is read as unconfirmed, never as «nothing» and never as a failure: an end state
nobody sees settles `unverifiable` (`no_ack`, `nucleo/circuit/reported.py`), never `unmet`.

### Where each piece comes from

| Piece | Source of truth | Door | Reader |
|---|---|---|---|
| The canvas of one screen: apps open (by instance, top layer first), the one in front, full screen, minimized, the native panel over it | the screen's own document, per device | `POST /api/screen/report` → `widgets/screen_doc.write` | `screen_doc.canvas(dev)` — `None` is UNKNOWN, never an empty screen |
| What a card's face shows (section, open record, playing, phase) | the card, after each paint, with the revision it applied | `POST /widgets/{id}/state` → `widgets/state.report` (declared fields only, `state.report` in the manifest) | `widgets/state_render.read` / `clause` |
| What was ordered (track loaded, countdown target, chat asked to open) | the widget's store | the widget's own actions (`state.order` names the keys) | `state_decl.order_value`, the widget's `facts(order, known[, store])` |
| What a widget holds (rows, messages, events) | the widget's store, fed by its connector | the connector's loop or the widget's background tick (`widgets/background.py`) | `refs.prompt_digest`, `read_query`, `items_line` (`widgets/read.py`) |
| The tab is hidden | the reporter's snapshot on `visibilitychange` (`visible: false`, fields kept) | the state door | `state_render` (`(hidden)`) |

### How each surface keeps reporting when not in view (measured on the client code)

- **Minimized on the desktop**: a CSS class (`display:none`, `frontend/app/widgets/desktop.js`); the card stays
  mounted, keeps receiving data pushes (`refreshData` has no visibility check) and keeps reporting.
- **Behind on the phone's deck**: `visibility:hidden`, never unmounted (`frontend/mobile/app/shell/Deck.js`); same.
- **Hidden tab**: a full snapshot by beacon marked `visible: false`; the fields stay as they were.
- **No screen**: nothing reports. A screen counts as open while its event stream is open or for `GONE_AFTER_S` (90 s)
  after it dropped (`voice/screens.py`); a sleeping tab closes its stream after its idle timer.

Card-level exceptions found (each is the card's own code, not the host's; closed by V2-947, below):

| Card | Hidden behaviour | Why |
|---|---|---|
| `documento` | reports `at` = the LAST heading while minimized | under `display:none` every `offsetTop` is 0 |
| `fotos` | does not report while minimized or in a hidden tab | its report only fires from a `ResizeObserver`, which does not fire for a 0×0 element |
| `timer` | the face drifts in a hidden tab (`phase` stays `running` past the end) | it counts ticks, not the clock; the store computes the remainder from the clock and is right |
| `map` | `zoom` changes on restore with no order | computed from a fallback size while hidden |
| activity rail | gets no data pushes while shown in the rail | `refreshData` only handles cards |

### What reaches each model (built, V2-947)

ONE text is the state of his screens and widgets for every model: `widgets/state_render.screen()`. It is SCREEN in the
manager's TAIL, the `screen` topic of `read_state`, and `screen` in the worker's `act state`.

```
screen@computer (this turn): open mensajeria, musica, timer · front mensajeria · out of view timer · panel config over it
mensajeria@computer(front): thread_open="Proyecto X (whatsapp)", screen=thread, platform=whatsapp
musica@computer(visible): playing (stop: pause), playing_id=vid1, !muted, volume=80, title="Canción X"
timer@computer(min): phase=running (stop: pause), label="pasta" (ordered)
```

With no screen:

```
screen (this turn): ? — it has not said what it shows
musica(no-screen): playing (stop: pause), playing_id=vid1, title="Canción X" (ordered)
timer(no-screen): phase=running (stop: pause), label="pasta" (ordered)
```

How each line is built:

- **The screen lines.** One line per open screen, the turn's first, read from its document (`screen_doc.canvas`, the
  canvas's ONE reader; with no turn and nobody holding the voice, the only open screen). An unknown screen says `?`,
  never «nothing open».
- **Which widgets get a line.** Every widget open on any screen, the one in front first, then by layer. Also every
  widget with live work, seen or not: `stops_now`, a field that declares a `stop` at its `when`, as reported, else as
  ordered.
- **The head.** `app@surface(vis)`, with ONE visibility flag: `front | visible | behind | min | hidden` (its tab
  asleep) `| no-screen`. When two surfaces share a name, `here` marks the turn's.
- **The body.**
  - What a screen reports, as it reports it.
  - A field an order moved and no screen acked yet: `?ordered`.
  - What no screen confirms: what was ORDERED (`state_render.ordered`), marked `(ordered)` once. A field takes first
    what the widget derives for it in `facts(order, known[, store])` — it knows what is loaded: the timer's phase by the
    clock, music's `playing`, the conversation open, the picture, the document and its marked passage, the agenda's
    face — else the value of the one order it follows (`!` inverts a bool); only a value that fits the field's type
    (`decl.coerce`, so a counter never shows). A `facts` that takes a third argument reads the store, parsed once per
    version of its file (`state_render._stored`).
  - A field nobody confirms and nothing orders is absent. `at rest` only for a surface that reported its rest.
- **The budget.** Each line ≤ `CLAUSE_MAX`. The whole text ≤ `SCREEN_MAX` (1100), in whole lines, with `+N more` for
  what does not fit; `_blocks` cuts a block at a line, never inside one.
- **FRONT.** The widget REALLY in front (its document's full screen, else its front), with its actions, fields and
  digest. Its line is SCREEN's, never written twice.
- **The worker.** The brief carries the line of the widget its first act names. `read_widget` returns the state line,
  the actions by screen and the fields, with the data bounded (the whole manifest only with `full: true`).
- **A stop.** It ends what a screen reports sounding OR what the store still orders to sound
  (`widgets/producers.producing`): a start the browser kept silent would sound at the first tap. What the model reads
  is the line.

The card-level exceptions above are closed: `documento` and `map` forget `at`/`zoom` while not laid out, `fotos`
reports after mounting its data, the timer's face counts from its end time, and the activity rail's reporter is
disposed when it fades.

### Changes made outside Zaelar, by connector

No connector receives a true push into the engine today: each runs its own loop, and a change reaches the model through
the widget's store → its digest → `FRONT` (only while that card is in front) or a read.

| Connector | External change | How it arrives today | State it updates | Not covered |
|---|---|---|---|---|
| Spotify (`connectors/spotify`, `widgets/musica/now_playing.py`) | he pauses, skips or moves device in Spotify | the music card's declared tick (`background` 5 s; 300 s with no screen) reads `GET /me/player` while the card is on a screen or the session is ours, and stores it only when it changed (`spotify_seen`: track, playing, device) — the save repaints the card; with nobody looking at a session not ours, no call | `spotify_seen`; `now_playing`, `elsewhere`, `here` rebuilt from it | nothing while looking; the state line says what Spotify plays (`sound.facts` reads `spotify_seen` when the page is not what sounds), never the page's stale song |
| WhatsApp (`connectors/whatsapp`) | a message arrives | the bridge's socket queues it; drained every 5 s (`WA_POLL_INTERVAL`) | the inbox and its chat | — |
| WhatsApp | he reads a chat on his phone | `chats.update` when the unread count reaches 0 | the chat's pending items | partial reads |
| WhatsApp | he sends from his phone | observed outgoing messages join the thread | the thread | — |
| WhatsApp | he deletes or edits a message, deletes a chat | nothing (`messages.update`, `messages.delete`, `chats.delete` unused; a revoke has no body and is dropped) | — | the deleted or old text stays |
| Telegram (`connectors/telegram`) | in, out, read up to a message | Telethon updates (`NewMessage`, `MessageRead(inbox)`), drained every 5 s | inbox, thread, pending | deletions and edits (`MessageDeleted`, `MessageEdited` unused) |
| Email (`connectors/email`, IMAP + XOAUTH2) | new mail | poll every 20 s, `UID SEARCH` minus the UIDs seen; no IDLE | inbox | up to 20 s late |
| Email | read, archived, deleted, moved in the mail app | on each poll, only for what the card shows: pending inbox items and the first 60 rows of a list opened in the last 15 min; `\Seen`/`\Answered` clear pending items in INBOX only; a viewed page is re-read only when the folder's count changes | pending items, the open list | flags in category and folder lists; lists not viewed for 15 min; a category change that keeps the inbox count (tabs turned off in the provider) |
| Email | how the tabs are computed | the provider's own categories over IMAP (`X-GM-RAW "category:<key>"`, `connectors/email/categories.py`) plus his routing rules, which never touch his real mailbox | the tab rail and its counts | whether category searches still answer after the provider's tabs are turned off (unverified) |
| Calendar (`connectors/calendar`) | an event created, moved or deleted outside | the agenda's background tick every 10 s (300 s with no screen) with a `syncToken`; deletions applied | events, and the notice of a moved one (`service.merge` hands back the old notice; `reminders.move_with` cancels it and lands the new one at the same lead — his asked lead, else the default) | nothing left: measured red before the fix (X8), the notice now moves with the event |
| Contacts (People API) | created, changed, deleted outside | poll every 60 s with a `syncToken`, deletions applied | the directory | — |
| Files (Drive) | changed outside | on demand: the listing is stale after 120 s and is fetched on mount or `refresh` | the cached listing | an open card goes stale |
| Photos | his library | only the items he picks (the picker session) | picked items | the library is not synced (by design of the picker) |
| YouTube | subscriptions, playlists | on demand only (V2-597) | the account block | stale until asked |

What each provider offers to close a gap is in V2-947's task list; nothing there is built.

## The layers (decided)

From top to bottom, from the most stable to the most alive. A layer is rewritten only when what it holds changes;
what is below grows by appending at its end.

| # | Layer | What it carries | When it changes | Cached |
|---|---|---|---|---|
| 0 | PREFIX | who is who, the language, the style, the WHOLE catalogue of reads and acts, the widgets' index | a new widget, a rule, the language | yes |
| 1 | HIM | the facts about him the state reflects (`memory/slots.py` `operator_fields`: where he lives, treatment, hardware, car, job, goal, project, family), critical facts, tastes, the salient things that fit its budget | when what it holds changes (later: at night, or when NEW SINCE fills) | yes |
| 2 | DAYS | one short summary per closed day, for the days before; written by the Sleep, never touched after | once a day | yes |
| 3 | TIMELINE | today in order: earlier episodes folded to one line each, then the literal turns and, between them, the tasks that end — each with its time | only APPENDS; folds from behind now and then | yes |
| 4 | TAIL | NOW: the date and the day · SITUATION · the screen and the widget in front · OPEN · ARRIVED · NEW SINCE · FOCUS | every turn | no (small) |
| 5 | INPUT | his words being answered | every turn | no |

### What each layer holds

- **HIM** reads the facts about him the slots' register reflects in the state, not two of them. A slot with no state
  field — his phone, email, postal address, birthday, diet — does not travel in every call: it is not needed to
  converse, and it is reached by FOCUS or RECALL when asked for. Giving a slot a `state_field` puts it here.
- **DAYS** is one `summary` pill per closed day, dated, written by the Sleep with the same hook and the same verifier
  as its insights. It serves twice: in the prompt for the following days, and afterwards found by meaning like any
  pill. It fills the medium-term layer of memory.
- **TIMELINE** replaces the window of the last turns; OPEN still numbers a task ended within the hour (his words may
  reopen it), and TIMELINE writes it as history, without its number, so no id is said twice. A folded episode is the cut
  `day_ledger` already makes (when, what opened it, what was answered, how it ended); an ended task is its title and
  its result (the `open_block` rule: a failed one without its raw reason). One line looks like
  `13:51 · task done · <title> · «<result>»`. A widget's direct action that changes his data (its declared effect
  carries `data.write`) leaves its line too; one that only changes the screen or what plays does not.
- **SITUATION** is a slot of the register: where and with whom he is NOW (a boat, a plane, home with the family).
  The Heart writes it when he says it; it expires after a declared time or when he says otherwise. `location` stays
  where he lives.
- **OPEN** does not change: tasks in course, questions, and the ones ended within the hour (his words reopen them).
  It is in the tail because it changes every moment.
- **NEW SINCE** carries facts learned or corrected after HIM or DAYS were built. It comes last, where the model reads
  it last, and overrides what is above. The next rebuild absorbs it.

## The cache rules (what the composer guarantees)

Providers cache a prompt by PREFIX: what matches byte for byte from the start of the previous call is read at cache
price. The layers exist to keep that match.

- **Only append at the end.** A new turn, or a task that ends, is written at the end of the timeline. Nothing already
  sent is retouched.
- **Stable bytes.** Layers 0–3 are kept as they were sent (a persistent snapshot that survives a restart; built for HIM,
  the timeline joins it) and re-sent
  identical. In them time is absolute («13:51»), never relative; ages («5 min ago») live only in the tail.
- **New facts and corrections go to the tail** (NEW SINCE), never into a stable layer between rebuilds.
- **A rebuild is rare and says why.** Each one leaves an event with its cause:
  1. *fold* — the timeline passes its high mark: the oldest literal turns fold into episode lines down to the low
     mark (layer 3 only);
  2. *new session* — after a silence of `session_gap_ms`, the previous session folds whole; a fold then costs at most one
     call that misses the cache. A topic two hours old stays one line, not forty turns;
  3. *night* — after the Sleep, today moves to DAYS as a summary, the timeline starts empty and HIM is re-read;
  4. *NEW SINCE full* — HIM is re-read;
  5. *catalogue, rules or language* — the prefix changes (as today).
- **The catalogue travels whole.** Choosing tools or widgets per call would break the cache from the first line and
  cost more than it saves; cached, carrying all of it is almost free. Only the tail varies with the topic.
- **Folding uses no model.** It is deterministic, and therefore stable. The model-written summary comes at night, for
  DAYS.
- A turn the reply in course is answering is never folded.

Providers with explicit cache breakpoints get them at the end of layers 2 and 3: the composer hands the layers over in
order, each marked stable or live, and each client builds them as its API asks.

### Budgets (declared thresholds, changed without touching code)

Besides the prefix: HIM 500 tokens · DAYS 1000 · timeline high mark 6000 / low mark 3000 · tail 1200 (NOW 900, FOCUS
and NEW SINCE 300). Today in the timeline: 16 rolling hours. DAYS: the 7 days before. They are ceilings, raised only
when a measurement asks for it: more context is not free for attention, and a similar but wrong line confuses more
than filler. That is why the order runs from past to present and what is alive sits next to his words.

## Recall (built)

- `recall` reads through the memory's ONE door, `memory.api.recall` (`memory/api/recall.py`) — the same the workers'
  route (`/api/memory/recall`) reads, and FOCUS: his memory, his tasks (the errand kinds and `task`), the literal
  dialogue and the messages he received — lanes never fused, every line with its date, its lane and who said it (or
  its id, to forget or correct it by id).
- It takes **where** (memory · tasks · conversation · own — those three, the manager's default — · messages · all)
  and **when** (`since` / `until`, his local time, read in the zone NOW is written in). What others wrote reaches the
  manager's model only when it names `messages`, each line saying whose; the workers' route keeps `all`. *When* filters by date for real, but a fact with a slot is never filtered by when it was written: it is read
  as it was at `until` with the bitemporal reader (`memory/api/anchors.py` `as_of`), and left out when there was none
  then. Without a window only today's value is served: a superseded value never comes back as current.
- With a query every lane is searched by the retriever (vector ∥ lexical), the dialogue in its own lane, a lane's
  filter running before its cut; with no query the conversation and the tasks are read by their window, inside it and
  in order (`history.conversation(until=…)`). One way of searching each. A conversation window with dialogue in it
  never comes back empty: a query that matched nothing there returns the window itself, and a window with more turns
  than fit (4 per `k`) returns its EPISODES, one line each — when, his opening words, what we answered, how it ended
  (`_prompt/reads.day_ledger(since, until)`, no model); of an episode only his words are evidence. Narrow the window
  for the detail.
- **The literal dialogue is first-class memory.** The `conv` rows (`conversation_host/record.py`) keep one turn per
  row — what he said and what he heard of our reply, whole, apart in `meta.u` / `meta.a` — for `dialogue_days` (90).
  They are embedded (over their first 2000 characters) in a **lane of their own** (`retriever.LANE_DIALOGUE`), like
  `msg` and `contacts`: found by meaning, never competing with his facts. Each pill the Heart distils keeps the ref of
  the turn it came from (`meta.turn`), shown as its provenance; a turn a pill already names is not shown again.
- Only HIS words and his memory are evidence for a figure; what we said comes back apart (`ours`), read, and a figure
  from there is annotated `ours`.
- Bounded: each line cut around what matched, each lane to a budget — a read's result travels outside the cache in
  every step of the run. Its embedding waits `recall_embed_ms` (1500), then the lexical channel answers alone.
- Data that is not personal memory (the agenda, music, files, contacts, catalogues) stays in its widget and is read
  with `read_widget`; the prefix's widgets' index already says what each one holds. Nothing is copied into memory.
- The catalogue says when to use it, in its arguments' descriptions (with the tools, cached): something he takes as
  known and that is not in sight is looked up before asking him; if it does not appear, he is asked.
- Reads per run: `max_reads` 3, so «search, read the widget, answer» fits.

## Focus (built, OFF by default)

**It travels off** (2026-11-25, the release of that night): the `focus` preference (genesis `conversation.prefs`, read
at each turn by `conv.prefs`) is `false` from the factory — off, FOCUS reads nothing, early or at the close, adds no
block, the prompt is the one without it and `composed` carries no `focus`. Its early read runs on the ear's path at
every eager end, so whatever fails in it is said in a debug line and never reaches `Conversation.hear`, on or off.
What it brought to the door stays in use by `recall`: relevance apart from the score, one embedding per read.

FOCUS is what his own memory holds about his last exchange, read by the engine with no model through the memory's one
door (the manager's `Memory.recall` port → `memory.api.recall`, where `own`, today's values) and put LAST in the tail,
where the model reads it last. `conversation/manager/focus.py`.

- **The query is always the last exchange**: his entry before, what he heard of our last line (at most 200 characters)
  and his words now — the whole batch's — cut from the end to 600 characters. No rule reads his sentence to decide
  what goes in. It keeps no topic: what he left weighs one turn and goes (dogs → Paris → cars → dogs: Paris still in
  at «cars», the dogs back at «dogs» and Paris gone). It lives in the tail, so changing it never touches the cache.
- **Started while he speaks, without leaving the machine**: when the provider judges his voice about to end
  (`EotHint(eager)`, the ear's TENTATIVE state, read by `Ear.tentative`) the lexical channel alone is read — it is
  local, and nothing of a voice the guards may still discard goes to the embedding provider. At most one read in
  flight per device (cancelling a task never stops its thread). By text there is no «while he speaks».
- **At his close it adds no wait** (the operator's priority, 2026-11-25: a quick voice). The lexical read (in voice it
  came already from the eager end) and the whole one (vector ∥ lexical) start beside the run's other reads
  (`focus.ask`), which the turn already pays; when those are done FOCUS takes what it has right then
  (`focus.take`): the whole read if it arrived, else the lexical one. A whole read that arrives later is not thrown
  away: it goes into the NEXT turn (one slot per conversation, used once), joined with that turn's own lines within
  the line cap — the next query holds this exchange, so it is still what is being talked about. `focus_ms` is the
  most it may add, 0 from the factory: declared in case aim is one day bought with latency. A voice discarded, or a
  close over other words, drops what was read early.
- **The floor is on relevance, never on the blended score** (which mixes recency, importance and weight: an important
  recent pill with nothing to do with his words would pass it): the retriever gives each row its `similarity` (cosine
  to the query) and its `lexical` share (the query's terms it holds, by the FTS channel's own term rule), and the door
  gives each line `relevance`, the higher of the two. **The wide query finds, his words now score** (`score_with`):
  the last exchange searches, but relevance is measured against what he just said — measured with the real shape,
  scoring against the whole exchange closed the gap (after an unrelated exchange, his music fell to 0.37 while
  nothing of his reached 0.33). Both vectors come from ONE embedding call; the rows' stored vectors are read back to
  score them. A line goes in at `focus_floor_pct` (40). Measured on his memory (2026-11-25, `text-embedding-3-small`,
  12 phrases, each after an exchange on its topic and after an unrelated one): what was his scored 0.53–1.0, what was
  nothing of his at most 0.32. The `composed` event always says the highest relevance read and how many lines stayed
  under the floor, block or not: the number is tuned on his account, not fixed from twelve phrases.
- One embedding per read: the door reads two lanes (his memory, the dialogue), and what a real embedder answered is
  kept a minute (`embeddings._recent`); a lane that asks while the call is in flight waits on that same call, and once
  it missed its budget the next lane only looks whether it arrived (`retriever._IN_FLIGHT`). Measured on his engine
  before this: every read came late (two embeddings of ~200 ms each).
- A read that names its embedding budget is held to it whatever the embedder (`retriever._embed_query`; before, a
  remote embedder was waited for whatever the caller said).
- **Nothing said twice**: never a row HIM carries (by the id `him()` returns in its block's `ref`), never today's
  dialogue (TIMELINE holds it), never a line whose text HIM or TIMELINE already says. At most `focus_tokens` (300),
  six lines of 160 characters. Nothing left: no block at all.
- What FOCUS brings of HIS counts as evidence for a figure (`evidence_focus`); what we said there is `ours`, read,
  never evidence.
- The `composed` event says what it did: `focus: {lines, ids, top, under, ms, early, reused, late, carried}`.
- Not built: a small model judging what goes in. It stays an option if the measure says the search alone points wrong.

## Measured before generating

Every run leaves ONE composer event, `conv_run/composed`: tokens per layer (estimated from their characters), the
model calls it made, the provider's `prompt_tokens` and `prompt_cache_hit_tokens` summed over them, and a rewrite of a
stable layer with its reason, and what FOCUS brought (`focus`); what `recall` asked for and what came back is its
read's own events. It answers «was the fact in the prompt?» and «how
much of the cache are we using?» by looking, not guessing. Like every event, it is read in the engine's event viewer.

## Status

| Piece | Map id | Status |
|---|---|---|
| Composer: layers as one ordered list, clock times in the stable layers, the composer event | `c_composer` | built |
| HIM · the tail · the snapshot (a row of the manager's store) | `cp_him`, `cp_tail`, `cp_snapshot` | built |
| Timeline (replaces the last turns; tasks and acts on his data that end inside; folding) | `cp_timeline` | built |
| Recall through the one door · when/where · `as_of` · 3 reads · the dialogue lane, 90 days | `cp_recall` | built |
| Focus · the last exchange · lexical while he speaks · the relevance floor — off by the `focus` preference | `cp_focus` | built, off |
| Day summary in the Sleep · DAYS · SITUATION · NEW SINCE | `cp_days` | planned |

Each piece moves from `planned` to `pieces` in the map, with its paths, when it is built.

## Tests

`tests/infrastructure/unit/test_the_architecture_map_matches_the_code.py` keeps the view honest: a planned piece points
at no code and is never a flow, and every edge to it is drawn `decided`. Each built step adds its own mechanism test
(for example: two compositions in a row share their stable layers byte for byte; a fold leaves layers 0–2 untouched).
