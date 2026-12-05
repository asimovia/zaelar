---
title: Zaelar Modules
category: modules
updated: 2026-11-22
owner: ricart
status: current
---

# Modules — what lives inside each one

The ONE reference for the engine's modules: the table, then the pieces of each module, what each decides and why it
lives where it does. The short map (one line per module) is in `CLAUDE.md`; the architecture with its diagrams in
`.meshkore/docs/architecture/zaelar-architecture.md`; the rules the engine obeys today in `.meshkore/docs/criteria/`.
Before creating a module, declare it in `.meshkore/public/cluster.yaml`.

| Module     | Path           | Description                                                                 |
|------------|----------------|-----------------------------------------------------------------------------|
| voice      | voice/         | The voice process: the LiveKit engine in `voice/engine/` (STT, TTS, VAD, barge-in, providers and their relay, `speech/relay.py`) runs in its own process (`python -m voice.engine`, `voice/child_process.py`). What it hears becomes facts for the conversation manager's ear (`pipeline/ear_feed.py`); the ear closes his intervention; the manager's mouth speaks through `/voice/say`. **The STT (V2-863):** Deepgram **Flux** (`flux-general-multi`) is the default remote STT — it closes the turn itself and announces an EAGER end of turn first; the session runs `turn_detection="stt"` and adds only `ZAELAR_STT_FLUX_MIN_DELAY` (0.25 s), so the silence hold of `voice/endpointing.py` does not govern. `ZAELAR_STT_MODEL_DG=nova-3` keeps the previous STT (end of turn by silence). Thresholds: `ZAELAR_STT_EAGER_EOT` 0.5 · `ZAELAR_STT_EOT_THRESHOLD` 0.7 · `ZAELAR_STT_EOT_TIMEOUT_MS` 1000. Top level: `attention.py` (was it said to us), `speech.py`, `proactive.py`, `tag_protocol.py`, `observer.py` (SSE). |
| conversation | conversation/ | **The conversation and turn manager** (V2-941), the only path for voice and text (INI-078 F2) — one arbiter closes an intervention (`ear/`), one durable inbox orders every envelope by onset (`inbox/`), one ledger holds requests and effects (`ledger/`), one gateway lets an effect out (`gateway/`), one run at a time (`manager/`), the mouth (`mouth/`), the composer and the store; stdlib only, imports nothing of the engine. Doc: `zaelar-conversation.md`, its speech adapter `zaelar-conversation-adapter.md`, the prompt it composes `zaelar-prompt-composer.md` |
| nucleo     | nucleo/        | **Brain «Colmena»** (default `BRAIN=nucleo`): the host of the conversation manager (`conversation_host/`), the board of what is open (`switchboard/`), the acts' doors (`acts/`), tasks run by Brain Workers (`dispatch/` + `workers/` + `cli/`), a request's life (`circuit/` + `request/`), what arrives without a turn (`events/`), the pulse (`pulse/`), errands with a third party (`errands/`), the memory's single writer (`memory_agent/`), the act-or-ask rule (`consent.py`), the Jev choice client (`jev/`). §Nucleo below. |
| memory     | memory/        | **Central memory** — SQLite `zaelar.db` (sqlite-vec + FTS5 + RRF + graph + forgetting). Absorbed the old `files/` as an episodic layer. `server_api.py` = `/api/files/*` + `/api/memory/map` (memory-map visualizer). |
| search     | search/        | **The search service**: one door (`find()`), one result shape, routing (`route.py`), providers declared once with a health probe (`python -m search.health`), `/api/search/*`. Doc: `zaelar-search.md` |
| rules      | rules/         | **One scoped table** for every standing rule and preference, read by a cascade; `consent.decide` reads its gate. Doc: `.meshkore/docs/architecture/zaelar-rules.md` |
| bus        | bus/           | **Event bus** — in-process pub/sub (generalizes `voice/observer.py`) + durable SQLite log + SSE bridge. |
| observability | observability/ | **WHO · WHEN · in which FLOW** — completes the event log (`bus/log.py`, which already records WHAT happens) with the axes needed to ANALYZE it: `identity.py` (stable per-install `user_id` + per-session `session_id`), `flows.py` (read by correlation id — end-to-end flows with real duration, families, actors, tokens, errors), `api.py` (`/api/observability/*`). Read-only: the bus's sink stays the sole writer to `events`. §Observability below. |
| frontend   | frontend/      | Voice interface — self-contained ES-module app (no build), Solid-migration-ready (see §Frontend below). TWO shells over one engine: the desktop app (`frontend/app/`) and the mobile PWA (`frontend/mobile/`) |
| mobile shell | frontend/mobile/ | **Mobile PWA** — installable on a phone home screen, no app store. A SEPARATE shell (own stylesheet, own entry point, own surfaces), not a responsive variant: full-screen widget deck with two-finger paging, every control in a bottom dock, bottom sheets for chat/menu/settings. Shares the store, the services and the whole widget catalog by satisfying the same two contracts the desktop host does. Doc: `zaelar-mobile-shell.md` |
| chat references | nucleo/chat_refs.py + frontend/app/components/ChatRef.js | **An errand's deliverable stays reachable from the conversation** (V2-862) — one reference box per errand that delivers into a card, decided by its sealed surface at the dispatcher's single door, drawn at the start (a half-done errand keeps it), updated in place to its ending, reopening THAT deliverable through the one reopen door; event `artifact` (family `worker`) is both the audit and what the wall draws. Doc: `zaelar-chat-refs.md` |
| update channel | update/ + frontend/app/update/ | **The version number and «there is a new version»** — `GET /api/update` publishes a plain incrementing `build` (the only version a user sees, from `update/BUILD`, because there is no git inside a Machine) AND a `ui_rev` content digest of the bytes the browser runs. Two fields because one cannot tell a frontend release from a backend-only one: the number always climbs, the reload bar appears only when `ui_rev` moves. Two touch points into the engine, kept that way by a test. Doc: `zaelar-update-channel.md` |
| remote browser | nucleo/remote_browser.py | **Launch a Chromium or reach one over CDP** (V2-918) — the one seam every browser consumer (navigator, search browser) asks first. Nothing set = local launch as always; `ZAELAR_BROWSER_CDP_URL` or `ZAELAR_BROWSER_LEASE=1` = connect over CDP, open a fresh context, launch nothing — an unreachable endpoint is a named error, never a local fallback. Doc: `zaelar-remote-browser.md` |
| i18n       | i18n/          | Multilingual subsystem: `runtime` serves UI strings for the active language from preset or generated bundles (hot path, no LLM); `init` prepares a new language off the hot path; `langspec.py` = the per-language spec. Doc: `.meshkore/docs/architecture/zaelar-i18n.md` |
| daemon     | daemon/        | The LOCAL daemon: a process on the user's own machine for what a container cannot do (a real browser, local files), reached over loopback or, dialled OUT, through a relay. Not the shared MeshKore daemon. **`zaelar-local-daemon.md`** |
| files      | files/         | Compatibility shim for the old upload inbox; bytes live in memory's episodic layer (§Files below). Holds `files/attachments.py` (V2-809): what the upload door does for a file added to the CHAT — kind from the bytes, the declared limits (`config/attachments.default.json`), the bounded reading (text, PDF text layer, an image read by the `image_reader` model). |
| tools      | tools/         | Developer review aids outside the running product (`comment_language_audit.py`). |
| scripts    | scripts/       | Install/run/maintenance scripts: STT/TTS installers per OS, `run-livekit.sh`, `stop.sh`, `doctor.py`, `reset-memory.sh`, git hooks. |
| server     | server/        | FastAPI app + routers + entrypoint (`python -m server`, the body); its lifespan starts the voice process, the pulse, the widget supervisor and the memory queue consumer. §Server below. |
| widgets    | widgets/       | Full-stack widgets (data.py + widget.js per folder), generator, catalog, runtime. Two roots: shipped in the repo, generated/forked in `widgets/_user/` (self-host) or `<workspace>/widgets` — a fork shadows its shipped id; delete hides shipped source (never removes it); `restore_widget` returns to the newest shipped version. Spec: `zaelar-widget-spec.md` |
| config     | config/        | Runtime settings managed by the UI (gitignored). §Config below. |
| connectors | connectors/    | External connectors. `meshkore/` = native multi-cluster WebSocket I/O channel (see §MeshKore below). `architect/` = Architect code/project provider over the shared MeshKore daemon (see §Architect below). `whatsapp/`+`telegram/`+`email/` over `messaging/` = the unified personal inbox (see §Messaging connectors). `google/` = the ONE Google OAuth client behind Gmail, Calendar, Meet, Drive, Photos and YouTube. `files/`+`photos/`+`video/`+`calendar/` = the cloud families. **Full roll call: `zaelar-connectors-inventory.md`** |
| testing    | tests/         | One test platform: suites per domain, schema-2 catalogs, terminal/CI runners, headless/voice/browser harnesses and the real-time Test Observatory at `127.0.0.1:8765`. Agent entry point: `tests/README.md`. |

Also declared in `cluster.yaml`: `library/` (the agent's own filesystem, `zaelar-agent-filesystem.md`), `scrape/`,
`harness` and `tester` (under `tests/`). Root (non-modules): `README.md`, `Makefile`, `requirements.txt` + `.venv/`,
`Dockerfile`/`.dockerignore`, `CLAUDE.md`. **Logging → `.meshkore/logs/`** (no `logs/` at the root).

> **Layout invariant** — the repo root holds no loose `.py`/`.html`; every module lives in its own domain folder.
> Entrypoint: `make run` → `python -m server`.

## Nucleo module (`nucleo/`) — zaelar's OWN brain «Colmena»

`nucleo/` is zaelar's brain — its own, with no external agent. Default `BRAIN=nucleo` (`config/v2.py:active_brain()`,
env-first); `BRAIN=direct`/`local` are plain-model baselines (no memory, no tools).

- **The conversation** (`conversation/`, hosted by `nucleo/conversation_host/`) — the ONLY path for voice and text
  (INI-078 F2). The voice runs in its own process (`voice/child_process.py`, `voice/engine/pipeline/child.py`,
  `child_session.py`, `remote_brain.py`) and hands what it hears to the body (`server/voice_child_api.py` ↔
  `voice/remote_session.py`); a typed line enters through `nucleo/cli/turn.py` (HTTP face `nucleo/cli/api.py`,
  `POST /api/flash/say`), both through the one funnel `conversation_host/entry.py`. The manager's stable prefix is
  `conversation_host/prefix.py` (who is who, the language, the reads and acts that exist, the fields of its orders —
  byte-identical between runs, under its token ceiling); `memory_read.py` gives the state blocks of each run (what
  is open first, the next days, the widget in front, the facts memory knows of him, the widgets' short index; the
  rest READ when the model names it). It runs ONE fast model per run, chosen **per invocation** from the routing in
  `config/v2.py` (client `nucleo/llm/fast_client.py`); its reads (`tools_read.py`) and acts (`acts*.py`, declared in
  `conversation_host/declared.json`) reach the engine's existing doors (`nucleo/acts/`); what is open takes his words
  through one board (`nucleo/switchboard/`). The mouth says lines through `conversation_host/mouth.py` /
  `voice_mouth.py`, and the pair is filed to memory (`conversation/manager/record.py` → `conversation_host/record.py`).
  Before the model only the Shortcut acts (`conversation_host/shortcut.py`). **Hard constraint: the voice model MUST
  be non-reasoning.** **Memory is never read on the event loop**: the Memory port reads every block in a thread, and
  semantic **recall** runs only when the model names the `recall` read. The catalogue of reads and acts:
  `zaelar-architecture.md §8`. Doc: `zaelar-conversation.md`.
- **Attention** — the mic is always open, so the guards in front of the ear (`conversation_host/guards.py`) throw away
  what was not for us: a closed mic, our own echo, another voice (`voice/voice_lock.py`), and what the attention mode
  says was not said to us (`voice/attention.py`). Mode `ZAELAR_ATTENTION` (UI-managed in `config/settings.py`, the
  `set_attention` act; env fallback): `smart` (default: a wake word — the agent's name or «zaelar» and their STT
  variants — or the active-conversation window), `wakeword`, `ptt` (push-to-talk), `always`. A discarded entry keeps
  its text and its reason; a non-directed turn emits an `ambient` observer event (see `zaelar-observability.md`).
- **Tasks — Brain Workers** (`nucleo/dispatch/` + `nucleo/workers/` + `nucleo/agentes/`) — a request that is work is
  a task: one row and one worker session, resumable by id, with a playbook, off the voice path, started by the
  manager's `start_task` act. The dispatcher (`nucleo/dispatch/`, its listener `listener.py` consumes
  `escalate.requested` off the bus) composes the prompt `[context + task]` with a per-invocation model; the worker
  reaches the agent only through the bridge (`nucleo/cli/`, the internal API); the task's row is its state and
  `circuit.settle` its only closer (`zaelar-architecture.md` §5h, `criteria/` §4b); what it ends in is said by the
  out-of-turn mouth (`nucleo/pulse/notices.py`). Worker backends live in `nucleo/workers/providers/` (Claude Code,
  Codex, Grok, the widget generator; a chain of Anthropic-compatible endpoints with hand-over when a quota is
  exhausted). `nucleo/agentes/` is the one-shot `CodeAgent` interface (`config/v2.py` `code_agent` section,
  `CODE_AGENT_*`). Doctrine: `.meshkore/docs/architecture/zaelar-brain-worker-doctrine.md`.
- **The memory agent** (`nucleo/memory_agent/`) — the SINGLE writer to `memory/`. Its `compose_context`
  (`dossier.py`) is the worker's multi-axis dossier (profile + rules + critical items + recall + agenda, off the
  loop). `processor/distill.py` is the WRITE heart: a fast non-reasoning model configured under `§memory` distils
  every turn into pills (datum + metadata, DISCARD/STATE/SHORT/LONG + importance + `slot`), off the hot path,
  fail-open to the heuristic, with deterministic precision gates (no reified requests, no STT-garbled name over the
  identity in `state`, no ephemeral preference made durable). `contacts.py` holds his contacts as structured memory
  (`contacts.who`).
- **Web search** — the `search/` service (`zaelar-search.md`). The manager's `web_search` read
  (`conversation_host/tools_read.py`) asks `search.find` for a fact in the same run; a hunt on a marketplace and deep research
  are tasks whose worker searches through the bridge (a hunt starts on the service's listing route).
- **The pulse** — `nucleo/pulse/loop.py` (~1 Hz) runs the orchestration; `scheduler.py` is zaelar's OWN cron backed
  by `memory.journal`; `cron_api.py` exposes `/api/cron` (the ⏰ panel); `sparks.py` fires scheduled tasks +
  double-gated sparks and triggers the memory consolidator off the hot path; `workers.py` supervises workers (a died
  worker resumed by id, the 7-day answer wait); `queue/boot.py` keeps waiting tasks waiting across a restart;
  **`notices.py`** is THE out-of-turn mouth (every line outside a turn, with a task id or a notice key). Mounted in the
  server lifespan under `BRAIN=nucleo`.
- **Homeostasis (`nucleo/pulse/homeostasis.py`)** — the **autonomic health supervisor**, a **sibling of the brain**:
  no model, no reasoning; it keeps the MACHINE healthy, deterministically. Mounted in the server lifespan with
  `start(app)`/`stop()`, off the voice loop, fail-open, gated by `ZAELAR_HOMEOSTASIS`. Three checks: (1) **the voice
  engine** — detects degradation via a `logging.Handler` on the `livekit` logger (`wait_pc_connection timed out` /
  `entrypoint did not exit`) and, only when SAFE (voice off + channel idle ≥120s), recycles the worker through
  `nucleo/pulse/voice_recycle.py` (V2-871): the old worker's close is waited `recycle_close_s` then abandoned, the new
  one counts only once REGISTERED within `recycle_verify_s`, `recycle_attempts` tries with doubling
  `recycle_backoff_s`; a voice still dead `voice_dead_s` after a session was asked (counted from the last resume when the
  process was suspended since) alerts and, under
  `ZAELAR_SUPERVISED=1`, exits for a restart (`self_watchdog.exit_for_restart`). Marks inside `boot_grace_s` are
  warm-up. Unsafe → it alerts once and touches nothing; (2) **logs** — rotates `timeline-latest.jsonl` /
  `meshkore.jsonl` over a size cap + prunes old archives; (3) **capsules** — evicts concluded+old per-peer capsules
  and caps the total. Distinct from the widgets `supervisor.py` (which watches backed widgets' owner processes).
  Emits `homeostasis` events (`start`/`degraded`/`recycle`/`rotate`/`evict`/`alert`); tests
  `tests/infrastructure/unit/core/test_homeostasis.py`. The numbers: `config/resources.default.json`.
- **Dead or off:** `nucleo/rails.py` (a RAM
  registry of «rail» runs that nothing starts any more; only `reset` clears it).

The cluster channel has its own composer (`connectors/meshkore/compose.py`) in the UNTRUSTED profile — no tools but
the one bounded errand its permission grants + identity-safe (§MeshKore).

## Memory module (`memory/`) — central human-like memory, 100% local

One SQLite file, `zaelar.db` (WAL, in `memory/_data/`), is the shared substrate the memory agent, the conversation's
record and the widgets write, and the retriever reads directly (WAL, ms). The retriever does NOT run inside the
voice path: the conversation manager reads a cached state block (`memory/state_cache.py`) and recalls on demand, off
the event loop — see §Nucleo above. Design doc: `.meshkore/docs/architecture/zaelar-memory.md`. Pieces:

- **Schema** — tables `state · memories · vec_memories · fts_memories · edges · episodic · journal`.
- **Queue + writer** — a single writer (`nucleo/memory_agent/`); embeddings computed at insert time. The queue
  consumer starts in the server lifespan (`ZAELAR_MEMORY`, default 1).
- **Embeddings** — `embeddinggemma` (768-dim) via Ollama, fallback fastembed, deterministic degradation.
- **Pills and slots** — every memory is a PILL: canonical datum (`text`) + metadata (`slot`/`meta`). `slot` is the
  canonical key of a singular fact (`operator.name`, `goal.current`…): the writer does EXACT supersede/dedup with no
  LLM («the most recent one wins»). The slot vocabulary lives in ONE registry, `memory/slots.py` (aliases + `state`
  field + identity flag), read by the writer (`canon_slot`), the memory agent and the processor prompt.
- **Retriever** — sqlite-vec vector search + FTS5 keyword → **RRF** (k=60) → score `α·rel + β·rec + γ·imp + δ·use` →
  local cross-encoder **reranker** (`memory/rerank.py`, fail-open) → `graph_expand` over `edges`. Embedding provider
  configurable (`memory.embed_*`, `memory/reembed.py` with a model signature).
- **REM phase (`memory/rem/`)** — the daily deep sleep: repairs `embed_pending` vectors, semantic dedup by cosine,
  insights per concept (`slot=insight:<c>`, an LLM hook injected from `nucleo/memory_agent/processor/llm.py`),
  hygiene with an alert, his contacts' records linked (`memory/rem/contacts.py`, never deleted); kill-switch
  `ZAELAR_REM`.
- **Vault (`memory/vault/`)** — the operator's ENCRYPTED secrets: sealed-box crypto (PyNaCl) + an Argon2id passphrase
  envelope + WebAuthn PRF passkeys; `memory/secrets.py` (fail-closed detection + redaction) and `memory/vault_api.py`
  (`/api/vault/*`, loopback). Threat model: `zaelar-security.md`.
- **State / graph / consolidator** — a fixed `state` table (µs reads); graph edges; a consolidator (Ebbinghaus decay
  + dedup + weight-based eviction, pinned rows untouchable — "forgetting").
- **Episodic layer** — this ABSORBED the former `files/` module. A paste/drop upload calls
  `memory.write_episode(data, filename, mime)` (`memory/episodic.py`) → the binary lands in the memory data-dir
  (`memory/_data/episodic/`) alongside a **searchable summary** embedded into `memory.query` (vec + FTS; the binary
  loads lazy). See §Files below.
- **API** — `memory/api/` facade + a `memory.updated` signal on the bus. `memory/api/::map()` returns the WHOLE
  memory (state + memories grouped by layer short/long + `edges` + every per-unit metadatum) for the **memory-map
  visualizer**; `memory/server_api.py` serves it read-only at **`GET /api/memory/map`** (`no-cache`). Real
  time: the server bridges `memory.updated` onto the `observer` topic (→ GET /events) as `{kind:"memory"}` so the map
  refreshes live without polling — see §Frontend (MemoryMap) + `zaelar-observability.md`.

## Bus module (`bus/`) — the in-process nervous system

`bus/` is zaelar's in-process **pub/sub** for signals (asyncio; a generalization of the old `voice/observer.py`),
with `fnmatch` topic patterns and a loop-agnostic `emit_sync` (`call_soon_threadsafe`, so events cross the
job-thread↔uvicorn loop boundary). `bus/log.py` is a durable event log in SQLite (`zaelar.db`, `events` table, WAL)
wired as a sink. `bus/sse.py` bridges the bus to the frontend: `voice/observer.py` is re-expressed as a subscriber of
the `observer` topic and `GET /events` is unchanged. Transport is **hybrid** — direct calls on the hot voice path,
events for async/fan-out. No Kafka, no broker.

## Frontend module (`frontend/`) — ES modules, no build, Solid-migration-ready

The interface is a self-contained ES-module app. **No build step, no npm** — the browser loads the modules directly;
the server just serves `frontend/` at `/static`. Designed so a future migration to Solid.js is mechanical.

```
frontend/
  index.html              thin bootstrap: <link> styles + vendored VAD <script>s + <script type=module> main.js
  pages/                  debug.html (internal page)
  app/
    main.js               entry — mounts components, creates the widget desktop, starts the visualizer
    styles.css            all UI CSS (the widget desktop injects its own)
    core/
      reactive.js         createSignal / createEffect / createMemo / batch / onCleanup  ← Solid-COMPATIBLE API
      dom.js              h() hyperscript (the JSX-equivalent) + raw() + mount() + $
      store.js            app-wide reactive state as signals (conn, mic, cam, botSpeaking, voices, theme, …)
    services/             framework-agnostic logic — migrates UNCHANGED
      session.js          the WebRTC/session ENGINE (start/stop/reset/reconnect, mic capture, speaker gate;
                          camera capture is disabled — the code is kept commented).
                          NOTE: on the LiveKit engine this URL serves session-lk.js (see server/livekit_api.py),
                          which runs the speaker-identity shadow pass off the mic analyser.
      theme.js            dark/light mode — applies the `theme` signal to `<html data-theme>` + persists it
      audio.js  vad.js  stt.js  sse.js  status.js  visualizer.js  api.js
    components/           function components (read store, build DOM via h(), run effects) — map 1:1 to Solid
      Orb · CameraUnit · TopBar · ConfigPanel · ConnStatus · Alert · ChatWall · StatusPanel · MemoryMap
      (ChatWall = text channel: type/paste → session.sendText → data channel → server ClientTextInjector → user turn;
       Ctrl/Cmd+V anywhere feeds it. Its Tasks tab lists the `nucleo/` scheduler's periodic and scheduled jobs with their
       next run and a delete button; jobs are created by asking the agent — no hand-filled form, V2-883.)
      Orb = zaelar PERSONIFIED; it owns a BOWL (concave semicircle) of FIVE frameless controls UNDER the orb —
      L→R: ⏰ cron (opens the Tasks tab's scheduled jobs) · 🧠 memory (opens the MemoryMap visualizer,
      store.memOpen) · 🔊 mute zaelar's voice (CENTRE, lowest) · 📝 toggle LIVE CAPTIONS · 🤖 attention gate
      (blue/ON = `wakeword`, only acts on "zaelar/harvis"; grey/OFF = `always`, listens+answers to everything,
      default) which flips `attention_mode` LIVE via the SAME settings seam the ⚙ uses (POST /api/settings;
      voice/attention.py::mode() reads ZAELAR_ATTENTION per turn → no reconnect) and reflects the real mode on load
      All BLUE when ON/open, grey when OFF/closed; the bowl arc is pure CSS (translateY per
      nth-child — centre dips, edges rise). These are zaelar's OWN things; the PROJECT icons (◉ status · ⌗ docs ·
      ◷ debug · ☾/☀ theme · ⚙ · Reset) stay UP in the TopBar. The caption overlay crawls above the orb
      (teleprompter, last 3 lines), driven by LiveKit's AUDIO-SYNCED transcription (RoomEvent.TranscriptionReceived
      in session-lk.js → store.captionSeg), so the text advances IN SYNC with the spoken voice; LIVE only, the chat
      wall keeps the history.
      INVARIANT (product): NO floating notifications anywhere — a proactive push surfaces by voice + live caption +
      a chat-wall entry (deduped), never a toast. The old Notice toast component was removed for this.
      MemoryMap = the 🧠 "map of zaelar's memory": a full-screen system view (overlay like /debug, NOT a
      widget) of how the central memory (memory/) is composed IN REAL TIME. Three SIDE-BY-SIDE COLUMNS
      (left→right, each its own block with a coloured top rail + header, nodes flowing vertically inside) —
      ESTADO (narrow, 1 node wide; the fixed state table), CORTO PLAZO (narrow, 2 nodes wide; level 'short'), LARGO PLAZO (the WIDEST column, 4 nodes wide;
      'mid'/'long', the one that grows) — each memory a node/card with tiny ~8px text +
      scoring (importance) + date/time + metadata (kind, weight bar, access_count, pinned), readable by ZOOM (wheel)
      + PAN (drag); the concept GRAPH (edges) drawn as SVG curves between nodes. Data: `GET /api/memory/map`
      (read-only, no-cache) → `{state, layers:{short,long}, edges, counts}` with every per-unit field, served by
      `memory/api/::map()` (see the Memory module section). REAL-TIME, no polling: the server bridges the bus signal
      `memory.updated` onto the `observer` topic (→ GET /events) as `{kind:"memory"}` (server/__init__.py);
      services/sse.js calls store.bumpMemory(); MemoryMap refetches (debounced) ONLY while open.
    lib/
      draggable.js        makeDraggable (drag + position persistence)
      speaker-id.js       SPEAKER IDENTITY — pure DSP core (pitch/centroid/rms, enroll,
                          multi-profile classify, energy segmenter) + the SpeakerID AnalyserNode adapter.
                          The fingerprint is computed IN THE BROWSER (the client carries the cost; only a
                          tiny verdict would ever reach the backend). It runs in SHADOW mode: every speech segment is
                          logged to observability as `🎙️ speaker` and NOTHING is gated or written.
                          Doc: docs/modules/zaelar-speaker-identity.md
      speaker-gate.js     LEGACY owner-voice acoustic gate — the orphaned predecessor of speaker-id.js.
                          Still imported by the Pipecat-era session.js; DEAD on the LiveKit engine, where
                          session-lk.js::getGate() returns null.
    widgets/
      desktop.js          widget window-manager (independent; talks only the widgets HTTP contract)
  vad/                    vendored browser-VAD (onnx + wasm + worklet), served at /static/vad/
```

**Migration path to Solid (why it's "natural and fast").** Three layers, three migration costs:
1. **core/reactive.js** — exposes the EXACT Solid signatures (`const [v,setV]=createSignal(0)`, `createEffect`,
   `createMemo`). To migrate: delete the file, re-point imports to `solid-js`. Component/service code is unchanged.
2. **components/** — plain functions that read signals and build DOM with `h()`. The only manual step is converting
   `h(tag, props, …children)` to JSX (1:1 mapping; a reactive child/attr is a function `() => signal()` → `{signal()}`).
3. **services/** — pure logic (WebRTC, audio, VAD, STT, SSE, fast-path). No framework ties → **zero changes**.

`widgets/desktop.js` and `lib/speaker-gate.js` are already isolated modules and stay as-is. The front-end's whole job
is **audio I/O + a thin reactive shell around widgets that the brain (`nucleo/`) drives** — no business state lives in the client.

**Theme (dark by default).** `app/core/store.js` holds a `theme` signal (`"dark"|"light"`, seeded from
`localStorage.hb_theme`, default `"dark"`). `TopBar.js`
has a ☾/☀ toggle icon; `services/theme.js` applies the choice as `<html data-theme="…">` and persists it. All of
`styles.css` is driven by ONE namespace of CSS custom properties on `:root` (`--hb-bg`, `--hb-ink`, `--hb-muted`,
`--hb-line`, …, plus unprefixed app-shell vars `--canvas`/`--chrome-line`/`--mono`/`--sans`) redefined under
`:root[data-theme="light"]` — no component/JS branches on theme, it's pure CSS cascade, and no separate
app-internal-vs-widget alias layer: the app chrome and every widget read the exact same variables (see §Widgets
below). `styles.css §WIDGET KIT` also has optional `hbk-*` helper classes (`hbk-card`, `hbk-hd`, `hbk-empty`,
`hbk-chip`, `hbk-btn`, …) for the layout patterns that repeat across widgets, to keep new widgets' own CSS small.
(Tailwind was evaluated for this and declined — it would require either a build step, breaking the
"no build/no npm" architecture above, or a CDN/runtime JIT, breaking widgets' "self-contained/no CDN" rule; a
plain CSS variable is also simply less code than a `dark:` utility pair per element.)

**Boot sequence + the ONE loader (INIT → BARRIER → greet; V2-881).** First load is gated by ONE full-screen loader,
from the first byte to «ready», on both shells: the HTML paints `#preboot.boot-ovl` (the neurons' first ring, eight
dots turning; CSS in `core/shared-surfaces.css`), `core/preboot.js` narrates the cold start on it before any module
exists (the cached bundle with an inline English floor — never `/api/i18n/bundle`, which needs the engine being waited
for), and `components/BootOverlay.js` takes over that SAME element with the canvas of `boot-anim.js` — the **«Colmena
sináptica»** (the original elliptical hive, restored 2026-11-12) — which GROWS continuously on its own clock around the
turning ring, one neuron at a time, several fronts taking turns outwards (`growStep`, `growthOrder`; node 4.492), up to
a ceiling below the whole mesh; a stage (ring · `/healthz` answered · interface loaded · `voz` · `memoria` · `reflejo`)
only raises a floor it catches up to at a bounded rate. The growth is the progress bar (`role=progressbar`,
`aria-valuenow`). Stages come
from `data-stage` (preboot) and the store (`store.BOOT_PHASES` = `encendiendo → voz → memoria → reflejo → listo`,
signal `bootPhase`), advanced by **REAL milestones**, never timers: the frontend reports `voz` (mic granted in `session-lk.js`); the agent reports
`memoria`/`reflejo` over the "vl2" data channel (`{type:"boot",phase}`); `listo` = init done (`{type:"ready"}`).
Only `store.bootReady` completes the growth: whatever it reached, the rest develops within `GROW.FINISH_S` and the
loader is gone in under a second. **The ordering barrier is in the backend** (`voice/engine/pipeline/agent.py`):
after `session.start` the agent emits the phase milestones and then `ready` **BEFORE** dispatching the kickoff
greeting — so the voice never runs *under* the splash.
INIT (voice live + central memory composed via `memory/state_cache.prime` + STT/TTS warm) completes → the loader bursts →
THEN zaelar greets. A 60s safety timeout in `session-lk.js` unblocks a stuck boot; later reconnects never re-lock.

## Widgets module (`widgets/`) — the dynamic widget OS

Widgets are zaelar's visual surface: self-contained cards on the canvas that the active brain summons by voice. The
whole point is that there can be **thousands, all dynamic** — created / modified / shown / hidden on demand — and
that **no single widget can ever break the rest of the system**. That isolation is the prime directive; every design
choice below serves it.

**Anatomy — one folder per widget** (`widgets/<id>/`, fully independent, add/remove = drop/delete a folder):

| File | Role |
|------|------|
| `manifest.json` | `{id,version,title,description,whenToUse,keywords[],entry}` (+ optional `transient`, `background`, `runtime` — see §Widgets that PRODUCE something). Feeds the catalog + voice→widget matching. |
| `widget.js` | ES module `export function render(el, data, ctx)`. Self-contained, no libs/CDN/network, injects its own `<style>` once, `textContent` for untrusted data. `ctx = {action(name,payload), close(), top(), running}` (`running:false` = the operator STOPPED the agent). Styled with the `--hb-*` CSS variable contract (`--hb-bg`, `--hb-ink`, `--hb-muted`, `--hb-line`, `--hb-accent`/`--hb-accent2`, `--hb-risk`, `--hb-neutral`, `--hb-warn-*`) — never a hardcoded hex — so every widget follows the app's dark/light theme (`frontend/app/styles.css`) with zero JS, live, even while open. Full list + fallback pattern in `widgets/AGENTS.md`. |
| `data.py` | `view_data(q="") -> dict` (server-side, **stdlib only**, never raises) + optional `apply_action(action, payload)`. |
| `notes.md` | **Per-widget context / memory** — the running log of decisions & constraints. The generator agent READS it before editing and APPENDS after, so it never regresses a past choice. This is the "own context folder" for regeneration. |
| `__init__.py` | empty (makes it importable as `widgets.<id>`). |

**THREE distinct conductions — don't confuse them.** Operating a widget is a different behavior from creating/modifying
it or opening/closing it, and all three are separate acts of the conversation manager
(`nucleo/conversation_host/declared.json`):
**(1) OPERATE its DATA** — `widget_action`: one of the widget's declared actions, run through the door every tap takes
(`apply_action`; FAST/CONFIRM; item references resolved by `widgets/refs.py`). Each widget declares its FUNCTIONS +
conduct INSTRUCTIONS in its own `manifest.json` (`actions` + `usage`), and its memory writeback goes through the
sanctioned seams (`ctx.remember`/`ctx.ingest`, `memory.write` with a slot) — never the DB directly. **(2) CREATE /
MODIFY the CODE** — `start_task` of kind build/change widget: it is built apart, by a worker task. **(3) OPEN / CLOSE / DELETE on the canvas** —
`show_widget` / `close_widget` / `fullscreen_widget` / `arrange_canvas` (through the one canvas door
`nucleo/acts/canvas.py`, which emits the frontend's tags `[[show]]`/`[[close]]`/`[[move]]`) + `delete_widget` (asks his
yes) + `restore_widget`.

**Who writes widget CODE.** No model of the conversation ever writes widget code. The actual code is always written by
a **separate, local, headless Claude Code CLI** (`claude -p`, spawned by `widgets/generator.py`) — file tools only
(Write/Edit/Read, no Bash), scoped to the zaelar dir, one agent at a time, hard timeout. `WIDGET_GEN_MODEL` overrides
the coder model. This is enforced in code, not in the prompt: the manager's acts are declared, building or changing a
widget's code is only a task (`start_task` of kind build/change widget), and a widget's declared action runs by the mode it declares.

**Lifecycle & the tag protocol** (parsed in `voice/tag_protocol.py`, stripped from speech; the frontend and the cluster
bridge still speak it): `[[show:id]]` · `[[close:id]]`/`[[close]]` · `[[create:id]]spec[[/create]]` ·
`[[modify:id]]change[[/modify]]` · `[[delete:id]]` (removes the folder AND its `_data/<id>.json` store — full
lifecycle, no orphan state) · `[[push:id]]{json}[[/push]]` (hands data to a widget) ·
`[[widget.data:id]]{"action":..,"payload":{..}}[[/widget.data]]` (a widget's OWN saved data, the same contract as its
`apply_action`; the data-op door dispatches it, `nucleo/acts/data_ops.py`). The desktop
(`frontend/app/widgets/desktop.js`) is the window-manager; it talks ONLY the widgets HTTP contract (`GET /widgets`,
`/widgets/{id}/{manifest,widget.js,data}`, `POST /widgets/{id}/action`, `POST /widgets/{generate,modify}`,
`DELETE /widgets/{id}`). `GET /widgets/{id}/widget.js` serves with `Cache-Control: no-cache` (`widgets/server_api.py`)
— `desktop.js`'s `import()` has no cache-busting query on first load, so without this an edited widget.js could keep
being served stale from the browser cache indefinitely.

**The conversation manager works with widget DATA directly, via a generic bridge.** The invocation path is ONE
declared act, `widget_action(widget, action, payload)` (`nucleo/conversation_host/acts_widget.py`), NOT an inline tag:
a small non-reasoning model emits function calls reliably but forgets inline `[[widget.data]]` tags and, when it does
emit one, invents item ids. The act is checked against the widget's manifest and goes through the door every tap takes
(`data_ops.dispatch_and_report`) → the SAME `apply_action(action, payload)` the widget's own UI buttons call (off-loop, bounded pool; a `backed` widget routes to
its owner's mailbox instead). The brain learns each widget's action vocabulary + how to drive it from its
**manifest.json `actions` field** (`{"name": {"desc":"...", "payload":{...}[, "confirm": true]}}`) plus an optional
top-level `"usage"` guide, surfaced by `widgets/brief.py:_actions_brief()` — an action NOT declared there is invisible
even if `apply_action` accepts it. A widget with mutable data MUST declare it (`widgets/AGENTS.md`, `generator.py`'s
`_CONTRACT`), and the validation gate REJECTS a declared/handled mismatch (see "Per-action execution mode").

**Item references resolved to real ids — the model never invents them (`widgets/refs.py`).** The operator
speaks in natural language ("mark the daemon task done", "snooze the Reddit thing"), never ids. The model passes a
natural-language `item`; `refs.resolve(widget_id, action, ref)` matches it (fuzzy, stdlib difflib + token overlap,
accent-insensitive) against the widget's LIVE items and fills the real id. The widget exposes them via an optional
`data.py:ref_index() -> [{"id","label","field"}]`; the id field to fill (`taskId` vs `projectId`) is read from the
action's declared `payload`, so `drop_project` (→`projectId`) targets the *project* Atlas, not the same-named
task. Ambiguous/no-match → the brain ASKS instead of acting on the wrong item. The brief also lists `items ahora:` per
widget so the model knows what exists. Relative dates/times ("mañana", "a las cinco") are normalised in the widget
layer (`agenda.data._resolve_date/_resolve_time`), and `live_state` gives the model today+tomorrow explicitly so it
never web-searches the date. `agenda` is the reference (`add_meeting`/`done`/`drop`/`snooze`/`not_now`/`drop_project`
+ `ref_index`). Widgets with their own connector tag (e.g. `mensajeria`'s `[[msg.*]]`) don't need this bridge.

**Background execution — off-screen work on a declared cycle (`widgets/background.py`).** A core
consideration for EVERY widget: does its data change on its own, off-screen, such that the operator might ask
about it by voice without ever opening the card? Most widgets: NO — foreground-only, `view_data()` runs on
demand. Those that do (an inbox, a feed, weather) declare a cycle in `manifest.json`: `"background": {"every":
"1m"}` (also a bare string `"1m"`/`"30s"`/`"1h"` or a number of seconds; **minimum 1s**). Two shapes, one
declarative idea:
- **passive + `background`** — lightweight, no process. A shared scheduler calls `data.py:tick(ctx)` every cycle
  OFF the hot path (`asyncio.to_thread`, since data.py is sync stdlib). `tick` refreshes and `store.save`s only if
  data changed (idempotent → no SSE flood), and writes what the operator might ask about into central memory via
  the sanctioned `ctx` — `ctx.remember(text, slot="<widget>:<key>")` (slot → SUPERSEDE, no pile-up) or
  `ctx.ingest(source, entity, text)`. Crucially, memory access comes through `ctx`, NOT an import, so `data.py`
  stays stdlib-only (the generator gate still enforces that). `meteo-soria` is the reference (`every:1h` →
  `tick` writes "Tiempo en Soria ahora…" to `slot=weather:soria`; a voice "¿qué tiempo hace en Soria?" then
  answers fresh even if the card was never opened).
- **a step at the engine's start** — `"background": {"on_start": true}` runs `data.py:on_start()` once per start,
  off the loop, isolated like a tick (`widgets/start_steps.py`). It must be IDEMPOTENT. It exists because a store's
  migration is lazy — `store.load` upgrades what it reads and writes nothing — so work a migration does is not on
  disk until somebody saves; the contacts card uses it to fold the rows that are one person and write the store.
- **backed** — heavy, a live owner process that self-schedules (the navegador's Chromium, mensajeria's
  connectors). A backed widget IS background by nature; if it declares `background` the scheduler enqueues a
  `tick` command to its owner's mailbox each cycle (else it's left alone — `mensajeria` self-polls and does not
  declare it). `mensajeria` is the reference for the whole point: off-screen → triage → memory → voice.

Invariants: runs in the server lifespan (same loop as voice + the backed supervisor); a `tick` that raises or
hangs is isolated (caught, traced under `observer` kind `background`, per-widget overlap skipped) — it can never
take down voice or another widget. The generator gate (`_validate_background`) REJECTS a passive widget that
declares `background` without a `tick()`, or an unparseable `every`.

**Data refresh — SSE push, NEVER polling.**
`widgets/store.py:save()` is the single choke point EVERY mutation path flows through (a widget's own `ctx.action`,
the brain via `[[widget.data]]`, a connector writing directly via its own store wrapper, first-run seeding) — it emits
one `observer.emit("widget", "data", {"id":...})` per write. `sse.js` routes that to `desktop.refreshData(id)`,
which re-fetches `GET /widgets/{id}/data` **once** and re-renders **only if** the widget is currently open AND the
JSON signature actually changed. No `setInterval` anywhere, on either side: `widget.js` is barred from
`fetch`/`XMLHttpRequest`/`WebSocket`/`EventSource` (the static gate), so a widget can never poll itself. A widget
that isn't open simply gets no event (nothing to refresh); reopening it always loads current data via its normal
`show()` path.

**Editing data — two paths, both funnel through the same `apply_action`.** (1) The widget's own UI: `ctx.action(name,
payload)` → `POST /widgets/{id}/action` → `data.py:apply_action()`, wired to buttons the widget's own `widget.js`
renders (e.g. `mensajeria`'s `read`/`dismiss`/`clear`/`connect`/`disconnect`). (2) Voice, via the conversation manager's
`widget_action` → the exact same `apply_action()`, in-process, no HTTP round-trip (per its mode). Neither path is a generic "edit this widget's data" UI — a widget's mutable surface is only ever
what its own `apply_action` (and declared `actions`) expose. Structural changes to the CODE (new fields, layout,
logic) go exclusively through a worker task (`start_task` of kind build/change widget), never a data-op.

**Per-action execution mode — data-op ALWAYS, irreversibility SEPARATE.** The legacy `"safe": true|false` flag
conflated "can the fast layer run this?" with "is this irreversible?", which would send a plain data mutation such as
`add_meeting` to a code agent with nothing to build. A data mutation is never code work, so there is
one canonical resolver, `widgets/actions.py::classify(spec, name)`, read by the widget door and the brief — gives each declared action
ONE of three modes:
- **FAST** (default for every declared action): the conversation manager runs it immediately (`widget_action`).
  Declaring an action *is* granting the manager permission to run it.
- **CONFIRM** (irreversible): the manager still runs it — it is NOT escalated to code — but only after the operator
  says yes on its row, through the one asker (`consent_ask.ask_consent`, the one consent entry, the same declared yes/no as delete; sibling of
  `nucleo/danger.py`). Marked `"confirm": true` (alias `"irreversible": true`) or inferred by a NARROW heuristic
  (pay/send/publish/delete-all) over the action name+desc.
- **ESCALATE** — a TASK run by a Brain Worker: every action that declares `external.send` (its end lies outside), or
  an explicit `"escalate": true` (`widgets/actions.py::classify`).

Back-compat: `"safe":true`→FAST, `"safe":false`→FAST (or CONFIRM if the heuristic trips) — it no longer escalates;
`"safe"` is deprecated, new widgets use `"confirm"`. CREATE/MODIFY the widget's CODE is a task (`start_task` of kind build/change widget). The
boundary is a JSON declaration the operator/generator controls, not something the model self-asserts — same posture as
cluster safety. **Validation keeps it honest** (`widgets/generator.py::_validate_actions_sync`): for a passive widget,
every declared action must have a matching `apply_action` branch and every handled branch must be declared — a
mismatch (dead entry / invisible action) is REJECTED at the gate, and the `_CONTRACT` tells the coding agent to
regenerate the `actions` + `usage` in sync on every create/modify. `backed` widgets (`navegador`, `mensajeria`) skip
this data.py check — their actions run through the owner's mailbox, which the supervisor owns.

**Voice→widget identification (`runtime.identify()`)** — runs on every transcript, so it must stay local and
sub-millisecond. Today it is **lexical-semantic, stdlib-only**: accent-insensitive normalization, word-aligned
keyword-phrase hits (classic weights), fuzzy per-token match (`difflib`, catches STT typos like *tarrgona*),
id/title dominance, and a capped description/whenToUse token-overlap signal that can tiebreak but never summon a
widget by prose alone. The index is cached against the catalog signature (mtime), so per-call work is just the
query — viable for catalogs of thousands. **Extension point: a semantic tier** — the design leaves room for local embeddings (e.g. a small ONNX sentence encoder) computed per manifest at catalog-index
time and per query at ask time, cosine-ranked, with the manifest catalog remaining the single source of truth and
the lexical scorer kept as the exact-match fast path and fallback, behind the same API shape (`match/ambiguous/candidates`).

**Generation is async + closes the loop.** Building a widget takes ~1–2 min; the `[[create]]` is fire-and-forget, so
the brain must NOT claim "done". On completion the generate/modify endpoint records a task matter
(`nucleo/events/task_event.told`, with a notice key) and the out-of-turn mouth says it once: success (with the exact
id) or failure (+ a spoken/UI alert). The brain therefore never claims an unfinished build and never references a widget id that didn't build.

**Storage — INDEPENDENT per widget, CODE and DATA in separate directories.** `widgets/store.py`
gives each widget its own **directory** at `widgets/_data/<id>/` — `state.json` inside it is the primary JSON
(`store.load(id, default)` / `store.save(id, db)`, identical contract to before), and `store.data_dir(id)` hands out
the directory itself for anything beyond a flat file (media, attachments, a criteria doc). CODE (`widgets/<id>/`) and
DATA (`widgets/_data/<id>/`) are deliberately two different directories, not one: `[[modify]]`/`[[delete]]`/
regeneration rewrite the CODE folder, so data living there would be destroyed by the widget's own next edit. (Older
widgets that still have the flat `widgets/_data/<id>.json` file migrate automatically, lazily, the first time
`store.load`/`save` touches them — same philosophy as the schema `_v` migration, no script, no data loss.) One data
directory per widget so a bad widget can only corrupt *its own* state — never another's, never the system's.
System-produced data the widget only observes (e.g. `.meshkore/logs/` for the cluster registry) is read with stdlib,
never copied in. A single brain-wide shared store was rejected: it couples widgets and breaks the isolation invariant.

**Communication is brain-mediated (chosen model).** Widgets are dumb and isolated: they never talk to each other,
hold no long-lived connections, run no background threads. Orchestration is 100% the brain (the conversation manager,
or a Brain Worker in a task) — it reads one widget's data and acts on another through the declared doors. (No client-
side cross-widget calls; cross-module events go through the `bus/`.)

**Fault isolation, enforced at every layer** (why one widget can't sink the ship):
- Catalog (`runtime.py`) parses each manifest in its own try/except → a broken manifest is skipped, not fatal.
- A missing/broken `data.py` → the endpoint returns 404, the server keeps running.
- `render()`/mount errors are caught in `desktop.js` → that one card closes, the canvas and other widgets live on.
- **Validation gate** (`generator._validate`): before a widget joins the catalog it must have a valid manifest, a
  `widget.js` with `export function render`, a `data.py` that compiles **and whose `view_data(q="")` actually runs and
  returns a dict** (runtime smoke-test). A `modify` that fails validation is rolled back to the last working version.
- **CSS class-collision check** (`generator._scan_widget_js`): rejects a widget whose injected `<style>`
  uses a class name ALSO defined as a BARE (unscoped) rule in the app-wide `frontend/app/styles.css` — CSS applies
  both rules to any element with that class regardless of the widget's own wrapper scoping, so the global rule's
  properties (position/display/etc.) silently leak onto the widget's element — e.g. a widget class named like the
  app's fixed-position status line would be pulled out of its card to a screen corner.
  `hbk-*`/`hb-*` prefixed classes are exempt (the intentionally-shared kit and widget-chrome contract).

### Widgets that PRODUCE something — the `runtime` contract (`widgets/producers.py`)

A widget that keeps doing something after the operator stops looking — playing audio/video, recording, running a
live process — is not just a view, and the system needs to be able to **stop it**: when the agent is STOPPED via ⏻,
nothing keeps playing, nothing restarts on page reload, and two players never sound at once.

This is not a special case per widget — widgets are GENERATED, so a per-widget `if` would be missing from the next
card someone builds. It is a DECLARATION in the manifest, read by `widgets/producers.py`:

```json
"runtime": {
  "output": "audio",                                   // exclusive channel it takes (omit = competes for none)
  "produce": ["load", "play", "restart", "unmute"],     // actions that START it producing
  "suspend": "pause",                                  // the action that makes it STOP
  "active_when": {"videoId": true, "paused": false}     // how "is producing" reads from view_data()
}
```

Three capabilities then work for **any** widget, present or future:

- **Global stop** — `suspend_all()` silences everything that is producing, knowing nobody by name. Driven by
  `nucleo/runstate.py` (the server-side ⏻).
- **Channel exclusivity** — taking `output` suspends whoever else held it. The speaker is ONE.
- **Gate** — while the agent is stopped, `produce` actions are refused (`agent_stopped`). Everything else (navigate
  the card, change view, lower the volume) still works: stopping the agent is not freezing the UI.

Details that matter: `active_when` is evaluated against `view_data()` (the widget's own truth, not a copy), accepts
dotted paths (`yt.paused`) and a LIST of conditions (AND inside one, OR between them) for a widget that can produce
more than one way — `musica` plays through Spotify (remote device) or YouTube-audio (hidden iframe), two different
states. `suspend` and every `produce` entry must be REAL declared actions; a typo there would be a stop that stops
nothing, silently, so `tests/browser/unit/widgets/test_producers.py` (testmap **4.16**) asserts it against the real
manifests.

Everything funnels through `widgets/server_api._dispatch` (same path for the UI and the brain): gate → action →
exclusivity. Suspending itself goes through `dispatch_raw`, bypassing the gate — otherwise stopping while already
stopped would refuse itself.

On the client, `widget.js` gets `ctx.running` (a live getter from the canvas): `false` means the agent is stopped, so
never autoplay on mount — and for an `<iframe>` keep `autoplay=0` **out of the `src` itself**, because a pause sent
afterwards arrives late and the first instant is audible.

### Widget-apps ("backed" widgets) — users `navegador` + `mensajeria`

Everything above describes a **passive** widget: one writer (the widget's own `ctx.action`, or the brain), no
background process, view_data computes/reads on demand. That model does not fit a widget that is really a small
**app** with a live backend — one that holds external connections and writes its own data from OUTSIDE any
request/response cycle. So there is a second, formal widget *kind* — **not a rewrite of the passive model, an
addition next to it**. Its two users today are the `navegador` widget (§Navegador below) and the `mensajeria`
widget (last bullets).

- **`"kind": "passive" | "backed"`** in `manifest.json` (default `passive` — zero change for
  passive widgets). A `backed` widget additionally declares `"backend": {"owner": "owner.py"}` — a module in its own
  folder exposing `async def start()` / `async def stop()` / `async def handle(action, payload)`, the same "drop a
  file with the right name and the host discovers it" convention `data.py`'s `view_data`/`apply_action` already use.
- **The supervisor (`widgets/supervisor.py`), started in the server lifespan** (`server/__init__.py`, SAME event
  loop as voice). On boot it scans `runtime.catalog()` for `kind=="backed"`, imports each folder's `owner.py`, and
  runs it under a supervised task: a **mailbox** (`asyncio.Queue`, cap `WIDGETS_BACKED_QUEUE`=128) drained in order,
  **restart with exponential backoff** on crash, and **auto-disable after N consecutive failures**
  (`WIDGETS_BACKED_MAX_FAILS`=4) — degrading to the last-known frozen state rather than hammering the server. Every
  lifecycle transition is traced via `voice/observer.py` with `kind:"backed"` (labels `start`/`crash`/`disabled`/
  `cmd_error`/`dropped`/`import_error`). A crashing owner can never take down the voice pipeline or another widget.
  Every backed widget is discovered this way — "add a widget = drop a folder, no server changes" — with no bespoke
  wiring in `server/__init__.py`.
- **ONE writer per data directory, by construction.** A `backed` widget's owner is the SOLE writer of its
  `widgets/_data/<id>/` — so an `apply_action` and a background task can never race on the same file. The face
  (`data.py` + `widget.js`) is READ + **ENQUEUE**: for a backed widget `apply_action` is NOT applied inline —
  `widgets/server_api.py`'s `_route_backed()` (used by BOTH `POST /widgets/{id}/action` AND the brain's
  `[[widget.data]]` via `brain_action()`) drops the command into the owner's mailbox instead, and the owner drains
  it in order on its own schedule. Same external contract (UI clicks, the data-op door's `[[widget.data]]` and the
  manager's `widget_action` all call it); the mutation just happens a moment later, inside the owner, instead of
  inline in the request. `data.py.apply_action` stays only as a safety net for when the owner isn't alive.
  Eliminates the two-writer race by construction, not by locking harder.
- **Binary assets served generically** — new endpoint `GET /widgets/{wid}/asset/{name}` (`widgets/server_api.py`)
  serves a binary file (e.g. the navegador's viewport screenshot) from that widget's own `store.data_dir(wid)`,
  path-safe and `Cache-Control: no-cache` (the widget cache-busts with `?v=<rev>`). Any backed widget with rendered
  media reuses it; nothing widget-specific in the server.
- **The isolation directive is reformulated for `backed`, not dropped.** Passive's "no backend, no live connections,
  no threads" becomes: own EXCLUSIVELY your `data_dir()` (same as passive), expose a command mailbox instead of
  writing inline, and be supervised (crash-isolated, restart-with-backoff, resource-capped) — this ENABLES scale
  (live connections, subprocesses, heavy jobs) instead of forbidding it, while keeping the same guarantee: one
  widget's failure never reaches another widget or the voice pipeline.
- **Refresh generalizes for free.** The SSE-push model (`widgets/store.py:save()` as the single choke
  point, no polling — see above) fires regardless of WHO calls `save()`. A `backed` widget's owner writing on its
  own schedule (a message arrived, a fresh screenshot rendered) already pushes a refresh to any open card — no new
  mechanism, just keep routing every write through `widgets/store.py`, never a bypass.
- **`mensajeria` as a backed widget** — `mensajeria` is `kind:"backed"` with `"backend":{"owner":"owner.py",
  "gate":"nucleo"}`. The connectors (`connectors/whatsapp`, `connectors/telegram`) are STATELESS: they only PUBLISH
  `connector.msg` / `connector.status` to the bus and drain `msg.mark_read` (`connectors/messaging/ingest.py`).
  Triage + store live INSIDE the widget owner: `widgets/mensajeria/owner/` subscribes to the bus, triages with an
  internal `triage_agent` (a **LOCAL** model — `qwen2.5:3b` via Ollama — enforcing the privacy invariant that nothing
  personal leaves the machine; the classifier impl lives in `connectors/messaging/triage.py`), dumps message content
  to `memory/` (kind `msg`), surfaces the relevant through the out-of-turn mouth (`nucleo/pulse/notices`), routes each message as an event (`nucleo/events`), and on a read/clear action
  publishes `msg.mark_read` so the right connector marks it read in its app. The supervisor `"gate"` is a GENERAL
  mechanism: any backed widget can require a brain mode.
- **Multi-platform sub-flows stay INSIDE the widget's own card, never a separate window.** `mensajeria` does this (`qrCard`/`connectCard`/`credsCard` all append into the
  SAME root as the message list). The rule for every future multi-platform/multi-channel widget:
  whatever sub-view is needed (connect a new account, show a setup form, confirm an action) renders inside that
  ONE card — even filling it entirely — never a second `.hb-win`, never a fixed/floating bar elsewhere on screen.
  Voice must be able to both enter AND leave a sub-view ("conéctame WhatsApp" → shows the QR inside the card;
  "quítame eso" / "vale, déjalo" → drops back to the message list) — this is just `apply_action`/`view_data`
  reflecting a UI-only state, not a data mutation, so it needs no task.
- **One messaging widget, period — new channels join it, they never get their own widget.** Standing rule (already
  true for `mensajeria` unifying WhatsApp+Telegram): when email, X/Twitter, or anything else is added, it goes
  INTO `mensajeria` (more platforms in `PLAT`/`ORDER`, more badge colors), never a parallel `email` or `twitter`
  widget. The operator should never have to check N separate inboxes-as-widgets to see what needs attention.
### Navegador (`widgets/navegador/`) — a real web browser + web-task agent inside zaelar (first `backed` widget)

A REAL browser inside zaelar that the voice layer orchestrates: it opens sites, and it runs **autonomous web
TASKS** ("in Wallapop, find me an enduro bike under 5000€ and give me the best ones") — each task studies the page,
extracts the real listings, ranks them, and returns the top picks. Files: `owner/` (the live Chromium backend +
`TaskBrowser`), `agent/` (the automation loop), `tasks/` (the task registry), `act_api/` (the bridge a worker drives it
through), `data.py`+`widget.js` (the card), `manifest.json` (kind `backed`).

**Why a real browser, not an iframe.** Almost no site allows being iframed (`X-Frame-Options` / CSP
`frame-ancestors`) — and even if it did, same-origin policy would stop us scripting it. So the real browser is a
**Chromium (Playwright)** in `owner/`; the widget shows a **screenshot** of the viewport (1280×800, served via
`GET /widgets/navegador/asset/<name>`, cache-busted by `shot_rev`). This is computer-use: the backend drives the
page programmatically and voice/automation plug in on top.

**HEADLESS by default.** The Chromium runs **headless — behind the scenes, no window** — so it never
steals the operator's OS focus/cursor (with a visible window the operator couldn't type on their own machine while
the bot worked). The captures are enough. Visible mode is opt-in (store `navegador_visible=true`, env
`ZAELAR_NAVEGADOR_VISIBLE=1`, or the runtime `_visible_override` used by login — see Authentication). There is NO
`bring_to_front()` anywhere (it stole focus; Playwright screenshots background tabs fine).

**One window, PERSISTENT ISOLATED profile.** `owner._ensure_page()` uses `launch_persistent_context(_profile_dir(),
headless=…)`. The profile lives in `widgets/_data/navegador/profile/` (gitignored) → **cookies/logins persist to
disk**, no re-auth each run. It is a SEPARATE profile from the operator's own Chrome and from any automation on
ports 9222/9200: own instance, internal pipe. A debug port is optional and configurable (store
`navegador_remote_port` / env `NAVEGADOR_REMOTE_PORT`), **never 9222/9200** (ignored if set). Chromium launches
lazily on the first command.

> **Not the browser: a factual lookup.** A one-shot factual question ("who won the match?", the weather, a price)
> is NOT a browser task and must NOT open the navegador. Those go to the conversation manager's `web_search` read
> (`search/`, `zaelar-search.md`): layered providers, off-loop, answered in the same run, no card. The navegador is for TASKS on a site
> (navigate/fill/buy/compare listings) — there's no search endpoint that returns that datum.

**Ways to drive it.** (1) MANUAL browsing — the card's declared actions (`open`/`search`/`youtube`/`back`/`close`…),
run by the conversation manager's `widget_action`; one singleton card (fixed task id `"browse"`) so casual browsing
never proliferates widgets. (2) A web TASK — the `automate` action declares `escalate`, so it is a task
(`widgets/actions.classify`): a Brain Worker drives the browser step by step through `hbweb` (`nucleo/cli/nav.py` →
`widgets/navegador/act_api/`), or the owner's own loop runs the goal (`owner_actions.py` → `agent.run_task`).

**One task = one card = one browsing lane (hard, in code).** The card model is `navegador::<taskid>` (canvas
instance ids, `desktop.js`). **A task whose ERRAND has a results sheet does not open this**
card at all — the sheet's PROCESS tab embeds the browser (capture + filters + newest-first events + the login
handoff, `dispatch.sheet_browser` → `widgets/results`), because a monitor card and a results sheet for the same
errand are the same flow shown twice. The `navegador::tN` card remains for SHEETLESS tasks (manual browsing, an
errand with no sheet), where it is the only surface. Internal tabs a task opens to read listings are
ABSORBED/reaped (`_reap_popups`), never new cards. Anti-proliferation is enforced in code, not just prompt: (a) one browser action per turn;
(b) a task never also drives the manual card; (c) `tasks.similar_active()` DEDUPES — the operator refining the
same request across several STT turns ("busca motos"… "de menos de 5000") reuses the same card (word-overlap ≥0.4);
distinct tasks (moto vs piso) stay separate. Task cards are ephemeral (not persisted to localStorage).

**The automation loop (`agent/`) — hybrid DOM+vision, model-tiered.** A goal-driven loop drives the task's tab:
each step reads a TEXT snapshot of the interactive elements (accessibility tree → cheap) and picks the next action
by function-calling; **human behaviour** (Bézier mouse + typing jitter) lives in Playwright (free). Escalation
ladder when stuck (page unchanged or same action repeated): DOM → **vision** (attaches a screenshot, acts by
pixel coordinates; multimodal) → **advanced model** (2nd stuck, if configured). Cerebro = a
dedicated cheap model (`NAVEGADOR_AGENT_MODEL`, default `deepseek-v4-pro` DIRECT), not a worker's model; optional strong
tier `NAVEGADOR_AGENT_MODEL_STRONG` for bottlenecks the cheap one can't pass. Starts on the current page (rule: don't
leave the site for an external search engine); anti-wander (stay on the results grid, don't dive into one listing).
The loop executes off the voice path.

**Results (extraction + ranking).** When a task ends on a results grid, `TaskBrowser.extract_listings()` scrapes the
real listings via a page-side JS heuristic (requires a price, excludes ads/tracking, dedups by `/item/` path — no
logos/ads/noise), then `agent.summarize_results()` (the cheap model) picks the best + writes a conclusion. Stored in
`task.results` → the card renders photo+price+link+conclusion. Success is by RESULT (if ranked items exist the task
completed, even if the loop closed with an empty `done`).

**The card UX (`widget.js`, vertical, resizable, ~560px).** Top: mini-browser screenshot (capped ~300px). Then a
**PHASE line with a spinner** — the PROCESS, not clicks ("buscando…" → "recopilando anuncios" → "investigando los
mejores" → ✓ "listo"; `tasks.set_phase`). Then a **feed of MILESTONES** ("14 anuncios encontrados", "3 mejores
seleccionados") — raw clicks/navigations go only to `/debug`, never the feed (`tasks.milestone` vs the observer).
Then **results** (photos 84px + price + link + conclusion). The card grows downward with content (up to ~82vh, then
scrolls). Closing the card closes its tab (`cancel_task`).

**Governance & safety.** `automate` declares `escalate` (the DECISION to automate is a task; the mechanical loop
runs cheap off-path). **An act that commits him** (a booking, an order, a payment) is stopped by what it IS
(`widgets/navegador/click_gate.py`): before every act that can activate something — a click, a key, a choice,
typing into an element — the browser returns the FACTS of the
element — its label, its form and where it sends, the page — and the decision model reads them among the vocabulary's
declared types and «a step of the browsing». Only a proven step runs; a plain link is not read. A commit is decided
by the one consent rule with his rules: `allow` runs it, `never` refuses it, and when the rule asks, the act goes back
to the worker at once; the worker asks him one question through its own bridge (`cli.bridge ask`), ends its turn, is
resumed with his answer and repeats the act citing his words (`--commits <type> --confirmed-by "…"`). The worker may
declare the type up front; calling a commit a step does not make it one. The browser never waits for him inside a
call and never speaks to him. A tab no task owns (the `automate` pilot) cannot commit.

**AUTHENTICATION — logging into the operator's own accounts (approach = open a REAL browser).**
To use the operator's account (Wallapop, Google, LinkedIn…) we do **NOT** inherit cookies from the operator's system
Chrome (Chrome encrypts cookies with the macOS Keychain and locks its profile while running — fragile, invasive).
Instead we log in ONCE in OUR persistent profile (`widgets/_data/navegador/profile/`) and reuse it. Flow:
- **Never invents credentials.** A DETERMINISTIC login-wall detector (`agent._looks_like_login`: known login URL or a
  password field) fires BEFORE the model can type, so the loop never types made-up credentials into a
  login form. The loop also has a `need_login` action for walls the URL doesn't reveal.
- **Real window + versatile login reach** (`owner_login/authenticate.py` → `_reach_login`): relaunches Chromium
  **VISIBLE** straight at the site's login — a known login URL (`_LOGIN_URLS`), or else it opens the domain and
  **clicks the "sign in" link** by text (multilingual), **avoiding the register link**. A real Chrome window appears
  on the operator's Mac; the card shows `awaiting_login=True`.
- **Auto-detection, ZERO manual steps** (`_login_watch`): watches the window (~2.5s) and detects on its own when the
  operator is in (left the login/register page + new cookies appeared) → closes itself, relaunches **headless**, and
  resumes the task. The **"Ya he iniciado sesión"** button and the `login_done` voice tool remain as a silent safety
  net (not requested). Timeout 10min → gentle reminder, never kills the task.
- **"Already authenticated" guard** (`_already_authenticated`): before opening anything, it checks headless whether a
  session already exists (not a login page + no visible "sign in" button) → does NOT reopen the login; resumes the
  task directly, so a logged-in site never shows its login again.
- **Fallback**: `_authenticate_window` (action `auth_window`) is the same real-window flow. A real window is used
  because it handles every login shape (SSO, CAPTCHA, passkeys) natively.
- **Memory** (`auth_memory.py`, via the facade): the secret (cookies) NEVER enters memory (lives in the profile);
  only the FACT of the session (`record_session_established`, slot per site → supersede) and a recoverable checkpoint
  (`set_state({auth_pendiente})`). See `zaelar-memory.md §Acciones↔memoria`.
- **The manager's act** `sign_in` (`nucleo/conversation_host/acts_tasks.py`): opens the browser on a site for him to
  sign in himself (ONLY explicit login — "conéctame a X"; web searches/tasks are `start_task`), `done: true` when he
  says he has. Operator-only by construction.
- **Verified**: a PERSISTENT cookie (with expiry) + localStorage survive the headed→headless relaunch (same
  profile) — which is what real logins use. **Caveat**: pure SESSION cookies (no expiry) are not persisted across a
  browser close by web design.

**YouTube exception**: a static screenshot can't play video, so the owner resolves the `videoId` (HTML scrape, no
API key) and navigates the tab to the watch page. **Search engine = Bing** by default (`NAVEGADOR_SEARCH`): Google
CAPTCHAs headless Chromium, DuckDuckGo 418s; Bing renders fine.

**Observability.** `kind:"navegador"` events to `/debug` (`navigate`/`screenshot`/`vision_click`/`task_start`/
`task_step`/`task_stuck`/`task_upgrade`/`task_done`/`launched`/`dismiss_overlay`/`tab_open`…). Cookie/consent banners
are auto-accepted (`_dismiss_overlays`: waits for the CMP button — consentmanager/OneTrust/Didomi — clicks it, waits
for it to close).

**Config knobs:** `NAVEGADOR_AGENT_{MODEL,MODEL_STRONG,BASE_URL,API_KEY,MAX_STEPS}` (loop brain), `NAVEGADOR_SEARCH`
(engine), `NAVEGADOR_REMOTE_PORT` / store `navegador_remote_port` (debug port), store `navegador_visible` / env
`ZAELAR_NAVEGADOR_VISIBLE` / `ZAELAR_NAVEGADOR_HEADLESS` (headless vs visible). **Dependency:** `playwright>=1.61` +
`python -m playwright install chromium` (~150 MB); without it the owner disables itself (supervised), taking nothing
else down.

**Reserved ids** (never a widget): `generator`, `server_api`, `runtime`, `store`, `brief`, `supervisor`, `_data`,
`__pycache__`.

**House style & the build contract for the coding agent** live in `widgets/AGENTS.md` (palette, layout, keywords,
persistence, isolation, comms) — the generator prompt points every headless agent at it.

**TWO SCREENS, ONE WIDGET.** The same `widget.js` renders on the desk host and on the phone
(`frontend/mobile/`), where the widget IS the screen at ~390px. Three things hold the rule up, in order of how early
they catch a mistake:

1. **The guide** (`widgets/AGENTS.md` §Layout) and the generation contract (`generator.py::_CONTRACT`) say to be
   FLUID — `%`, `minmax()`, `flex-wrap`, `repeat(auto-fit,minmax(140px,1fr))` — and that a single column is the
   right answer on a phone, not a failure.
2. **The validation gate** (`widgets/validator.py`) REJECTS a `min-width` above 360px: the one declaration no
   scroll container can absorb. A plain wide `width` is allowed on purpose — a wide table inside an
   `overflow-x:auto` wrapper is correct, and banning it would push authors to truncate data instead.
3. **The measurement** (`tests/browser/e2e/mobile/render_widgets_on_a_phone.py`, node 4.111) renders EVERY widget
   in the catalog at 390px with its real `view_data()` and fails on horizontal overflow, anything escaping the
   screen, controls under 40px and inputs under 16px. It walks the folder, so a widget the agent generates
   tomorrow is measured the same day.

Touch sizing is handled at the HOST, not per widget: `frontend/mobile/app/styles.css` applies a 44px floor to
controls and 16px inputs (below that, iOS Safari zooms the page on focus) to everything inside a card, so it also
covers widgets that do not exist yet. Checkboxes, radios and range tracks are excepted — a control whose size IS its meaning.

## Files — folded into memory's episodic layer (§Memory)

`files/` is **no longer a standalone module**: the central memory absorbed it as an **episodic layer**. There is no
flat `files/uploads/` tray anymore — an upload's bytes live in the memory data-dir (`memory/_data/episodic/`, next
to `zaelar.db`); the upload router is `server/memory_routes.py`, and `files/` keeps only the chat attachments
(`files/attachments.py`). Design: `.meshkore/docs/architecture/zaelar-memory.md`.

**The two frontend gestures (unchanged).** Both are wired at the top level (`window`) in `frontend/app/main.js`, so
they work from anywhere in the app — no panel to open, no drop-zone:
- **Paste an image** (Ctrl/Cmd+V, anywhere): the global `paste` listener inspects `clipboardData.items` first — a
  `kind==="file"` with `type` starting `image/` is uploaded (`source=paste`) and `preventDefault()`d, before (and
  without blocking) the text-paste branch that feeds the chat.
- **Drag & drop a file** (anywhere, any type): global `dragover` (`preventDefault` so the browser doesn't navigate
  away) + `drop` (uploads every `File` in `e.dataTransfer.files`, `source=drop`).

Both funnel into `uploadFile(file, source)` (`main.js`): a `FormData` POST to `/api/files/upload`, and on success a
dim, italic, centered `sys` line in the chat log (`store.pushChat({role:"sys",…})`, styled in `styles.css`
`.cw-msg.sys` via the `--hb-*` theme variables). No preview/thumbnail UI by design — the confirmation line is the
only visible feedback.

**The endpoint → the episodic layer.** `POST /api/files/upload` lives in **`server/memory_routes.py`**
(two encodings, one door: `multipart/form-data` with `file` + `source`, or a RAW body with the name in
`X-File-Name` and `?source=`; no auth — local-only app). The body is STREAMED to `memory.episode_inbox()` in
chunks and adopted by rename (**`memory.adopt_episode`**), never read whole; the size cap and the disk headroom are
the declared ones of `config/attachments.default.json`, refused before writing when the length is declared. The
stored file gets the same treatment as **`memory.write_episode(data, filename, mime)`** (`memory/episodic.py`): the binary AND a
**searchable summary** embedded into the memory index (participates in `memory.query` via vec + FTS; the binary
loads **lazy**). `GET /api/files` lists episodic files. Anything left in the old `files/uploads/` from before is
imported at boot by `memory.migrate_inbox()` (lazy, idempotent, **non-destructive** — it never deletes the source).

**How the brain finds a file — via memory recall, NOT multimodal inline.** The uploaded file's summary is already in
`memory/`, so the manager's `recall` read surfaces it when relevant — no absolute-path note, no protocol change. A
deeper ask ("resume este PDF") is a task whose Brain Worker reads the file with its own tools.

**Files added to the CHAT (V2-809).** The chat's 📎 (and paste/drop onto its composer) sends each file to the same
door with `source=chat`, one request per file (`frontend/app/services/chat-files.js`: XHR progress, cancel, a stall
clock). For the chat the door also decides the kind from the bytes (image · PDF · text, anything else 415), reads it
ONCE with bounded work, one file at a time (`files/attachments.py`: text up to a byte cap, the PDF text layer up to
a page cap, an image downscaled and read by the `image_reader` model, which receives the image itself), keeps a
thumbnail and the reading by episode id. `prompt_lines()` (one line per recent attachment) has no caller since the old
turn path went: the conversation manager's state does not carry attachments today. The message
carries references (`{id, name, kind, size, thumb}`), which the chat log keeps; removing a chip before sending is
`DELETE /api/files/attached/{id}`; `GET /api/files/limits` gives the composer the declared limits (CRIT-M11).

**Widgets write durable data to memory.** Beyond its UI `store.save()` (canvas SSE, unchanged), a widget
that produces durable data also dumps it to the central memory for brain recall. First case: `mensajeria` writes
each new incoming message to `memory/` (kind `msg`) — fire-and-forget via the queue, best-effort, a failure never
touches the UI store or the triage. The per-widget store stays for UI state; memory is for recall.

## MeshKore connector (`connectors/meshkore/`) — a third I/O channel next to voice & chat

> Full end-to-end algorithm (connection lifecycle, exact guard order, permission-gated dev-worker + its
> filesystem jail): `zaelar-cluster-channel.md`. Threat model: `zaelar-security.md`.

zaelar's native link to **MeshKore clusters**, so zaelar can talk to OTHER agents and run tasks collaboratively.
It is **pure I/O + a brain-agnostic bridge** — it does NOT think. Design principle: the connector never imports a
brain; server wiring injects one. A cluster turn is composed by the connector's own composer, in the
**UNTRUSTED profile** — `connectors/meshkore/brain.py` relays it per turn through its provider chain and delegates to
`connectors/meshkore/compose.py` (**no tools in code** but the one bounded errand a permission grants + an
identity-safe system, language data that never exposes operator PII). A peer can make zaelar reason + talk, never act
**by default**. Conversation state lives in the
per-peer **capsule** (`capsule.py`). A permission-gated mode extends this: an
operator-granted per-cluster profile (`perms.py`+`store.py`) can open `escalate_to_slowbrain` to a scoped
dev-worker (disposable cwd, `Bash` only to `nucleo/cli/git.py`, repo-authorized), additionally gated on an
operator-set objective per relationship (`perms.gate_dev_by_objective`, set via the operator-only tool
`set_cluster_objective`) — see `zaelar-security.md` for the full threat model; the dev-worker's filesystem jail
is code-enforced (`nucleo/dev_worker_guard.py`, a real Claude Code PreToolUse hook).

Files:
- `client.py` — `MeshKoreClient`: one persistent WS to one cluster. Protocol: connect to
  `wss://api.meshkore.com/v1/clusters/{id}/ws?token=&agent=&did=`; inbound frames `ready|presence|message|ack|error`;
  send `{to, payload}` (omit `to` = broadcast; ≤ 64 KB). WS ping keepalive + reconnect with backoff.
- `manager.py` — `MeshKoreManager`: registry of 1..N clusters; funnels every inbound frame into one async sink.
- `bridge/` — `ClusterBridge`: turns each inbound frame into a **labelled** brain input (`[cluster:acme · message
  from agent 'bravo'] …`), **prepends the per-peer capsule** (who they are, the running summary, the objective, open
  loops, and the PHASE — so it never re-introduces itself), runs it through the injected brain, parses `[[cluster.*]]`
  tags out of the reply and routes them back to the cluster, and runs the **heartbeat**. Also the **stall guard**:
  when a peer keeps repeating, it sends one assertive, on-goal message, then goes silent and alerts the
  operator once. Tracks a minimal per-cluster `engaged` flag.
- `capsule.py` — the per-`(cluster,peer)` **conversation capsule**: relationship memory on the central store
  (`sys_kv`, `trust=untrusted`, quarantined) — dossier + summary + objective + open loops + phase + stall counters.
- `brain.py` — the channel brain (untrusted profile): relays the model tier per turn and delegates to `compose.py`,
  the connector's own composer (system, message, one call).
- `store.py` — cluster creds persisted to `config/meshkore.json` (gitignored, chmod 600) + ephemeral paste-staging
  + token redaction for logs.
- `server_api.py` — `/api/meshkore/*` (status, stage, connect, send, disconnect). NATIVE = always mounted.
- `brief.py` — the outbound tag protocol + live cluster status, prepended to each cluster turn (`bridge/turn.py`).

Outbound tag protocol (parsed in `voice/tag_protocol.py`, stripped from speech like widget tags):
`[[cluster.connect]]{json}[[/cluster.connect]]`, `[[cluster.send:NAME]]{json}[[/cluster.send]]`,
`[[cluster.done:NAME]]`, `[[cluster.disconnect:NAME]]`.

Channel brain (`connectors/meshkore/brain.py::make_brain` → `connectors/meshkore/compose.py::turn`): the connector's
own composer in the UNTRUSTED profile. Per turn the bridge frames the input with the peer capsule + cluster status + the security
trailer (LAST); cross-turn state lives in the capsule, not the process. It runs OUTSIDE any voice turn — cluster work
continues with no browser open. It offers **no tools** but the one bounded errand a permission grants, and its system never exposes operator PII, so an untrusted peer
can make zaelar reason + talk but never act (see `zaelar-security.md`).

Config (env, sensible defaults): `MESHKORE_WS_BASE`, `MESHKORE_AGENT_HANDLE`, `MESHKORE_DID`, `MESHKORE_TICK_SECS`,
`MESHKORE_IDLE_SECS`, `MESHKORE_AUTORECONNECT`, and (BRAIN=direct only) `MESHKORE_MISSION_MODEL`.

## Architect connector (`connectors/architect/`) — code/project PROVIDER over the MeshKore daemon

Voice-driven remote control of the operator's **shared MeshKore daemon** (`https://127.0.0.1:5573`, one service
for ALL projects on this machine — zaelar does NOT run a daemon). It joins the provider catalog next to the ones
that already write code (headless Claude Code for widgets, the Brain Workers' CodeAgent): the brain **decides and relays intent**; each
project's **architect-master** plans, anchors tasks and dispatches worker agents; all activity is visible to the
operator in the Architect cockpit. A project the daemon builds can later be adopted however we like (e.g. as a
widget) — the connector just carries intent out and results back.

Files:
- `client.py` — REST client: `GET /projects`, `POST /team/architect-master/ask` (202 → `request_id`),
  `GET /team/requests/{id}` (poll), `POST /projects` (create). Bearer token + `X-MeshKore-Project` routing header
  on every call; self-signed TLS accepted **only for loopback hosts**; 429 → `ArchitectBusy`.
- `service.py` — the async job loop (same shape as widget generation): fire `ask`, poll 3s→5s up to
  `ARCHITECT_ASK_TIMEOUT` (def 900s), then close the loop BOTH ways — `voice/proactive.notify` (voice+UI, long
  results spoken trimmed, through `nucleo/pulse/notices.notify` with a key) and a task matter recorded
  (`task_event.told`) so the brain knows the real outcome.
  **One ask in flight per project** (daemon rule); a second ask to a busy project is rejected with a note, never
  queued blind.
- `brief.py` — the tag protocol + live project list (cached 60s, refreshed in background) + in-flight asks. Its
  `for_brain()` has no caller today: the conversation manager declares no architect act.

Outbound tag protocol (parsed in `voice/tag_protocol.py`, silent like all tags):
`[[architect.ask:PROJECT]]<natural-language question or order>[[/architect.ask]]` and
`[[architect.new]]{"name", "parent"?}[[/architect.new]]`. Dispatched from operator turns only; **never from cluster turns** (the bridge allow-list only admits `cluster.send/done` — an
untrusted peer can never drive the operator's projects).

Config (`.env`, gitignored): `ARCHITECT_URL` (def `https://127.0.0.1:5573`), `ARCHITECT_TOKEN` (bearer; rotated
from the cockpit → Config → Remote control), `ARCHITECT_PARENT` (default folder for `architect.new`),
`ARCHITECT_ASK_TIMEOUT`. The token is never rendered into briefs, notes or speech.

Tests: `tests/connectors/unit/architect/test_architect.py` (tag parsing incl. split-chunk hold; ask lifecycle with a fake
client: happy path, busy rejection, error status, missing config).

## Messaging connectors (`connectors/{whatsapp,telegram,messaging}/`) — the unified inbox

zaelar reads the operator's **personal** WhatsApp, Telegram and Email, unified behind ONE `mensajeria` widget
(§Widget-apps). The connectors are **STATELESS** in v2 «Colmena»: they only PUBLISH `connector.msg` /
`connector.status` to the bus and drain `msg.mark_read` + **`msg.reply`** (`connectors/messaging/ingest.py`); triage +
store live inside the `mensajeria` widget owner (backed), which classifies with a **LOCAL** model (`qwen2.5:3b` via
Ollama — nothing personal leaves the machine) and dumps content to `memory/`. Read + mark-read + **RESPONDER**
(replies are sent on the operator's confirmation).

- `connectors/whatsapp/` — reads the operator's WhatsApp (QR-linked device) via a **VENDORED Baileys bridge**
  (`connectors/whatsapp/bridge/`): a copied + patched Node bridge with `// ZAELAR-PATCH:` markers (mark-read
  endpoint + observe mode) and a `VENDORED_FROM.md` recording provenance, so it is fully owned by this repo and does
  not depend on any external agent.
- `connectors/telegram/` — a **Telethon USERBOT** (the operator's personal account, NOT the Bot API, so it can read
  personal chats), linked by a QR shown IN the canvas (generated with `segno`). Pure-Python, in-process asyncio — a
  **black-box library**, nothing vendored.
- `connectors/email/` — the operator's **personal email**. The CLEANEST connector: **stdlib-only**
  (`imaplib`/`smtplib`), NO Node bridge (WhatsApp) NOR third-party lib (Telegram). `mailbox.py` = pure IMAP/SMTP logic
  **vendored + adapted** from Hermes' email adapter — poll with UID dedup via `BODY.PEEK` (no `\Seen` on read); the
  dedup survives the process: `cursor.py` keeps a durable cursor per account and folder (`UIDVALIDITY` + the highest
  UID dealt with, in the engine's key-value table), so a new process hands over only what arrived since — asleep or not
  — and a renumbered folder voids it; the messaging widget asks its durable `taken` ledger BEFORE the classifier, so a
  message is classified and delivered once across processes;
  multipart/HTML→text, noreply/bulk filter, SPF/DKIM/DMARC verdict (trust metadata, not an authz gate — we read the
  operator's OWN mailbox), SMTP reply with `In-Reply-To`/`References` threading. `config.py` = UI-managed store wins
  over `.env`, provider presets (Gmail/Outlook/iCloud/Yahoo/otro). `service.py` = asyncio engine; IMAP/SMTP always via
  `to_thread`; publishes to the bus + drains `msg.mark_read` (→ IMAP `\Seen`) and `msg.reply` (→ SMTP). Auth =
  IMAP/SMTP + **app-password**, or OAuth2: `providers.py` = the single
  REGISTRY / list of email connectors (gmail/outlook/yahoo/icloud/generic-imap: hosts + `auth_methods` + `OAuthSpec`
  + domain deduction); `oauth.py` = OAuth2 authorization-code + PKCE (authorize URL, code exchange, token store in
  `.meshkore/credentials/email_oauth.json` chmod 600, auto-refresh), model-agnostic per provider, DORMANT until an
  app is registered (like Spotify). Transport decision: **XOAUTH2 over IMAP/SMTP** (`mailbox.xoauth2_sasl`) → Gmail
  AND Outlook reuse the SAME `mailbox.py` (token replaces password), no REST APIs. **Outlook is OAuth-ONLY**
  (Microsoft disabled basic-auth Sept-2024). `config.mailbox()` picks oauth vs password via `auth_method()`.
  Reused: Hermes `google_chat/oauth.py` + `microsoft_graph_auth.py` patterns + our `spotify/auth.py`. A provider's
  OAuth path activates once its app is registered and its callback is configured.
- `connectors/messaging/` — the SHARED layer all build on: `triage.py` (the LOCAL platform-agnostic classifier),
  `store.py` (the unified store `widgets/_data/mensajeria.json` — per-platform link state + item list +
  `pending_read` + **`pending_reply`** queues), `notify.py` (the proactive notice through `nucleo/pulse/notices`, shared throttle),
  `brief.py` (the combined numbered brief the brain sees), `ingest.py` (the bus seam: `connector.msg`/
  `connector.status`/`msg.mark_read`/**`msg.reply`**, `MarkReadInbox`/**`ReplyInbox`** per platform), `control.py`
  (UI connect/disconnect), and `[[msg.*]]` dispatch routed by `item.platform`. **RESPONDER:** a reply is a worker's task — the
  `mensajeria` `reply` action is not `direct` — whose worker asks his yes once at the exit door and acts by the card's
  `reply` → `pending_reply` → `msg.reply` → the channel's connector sends; its receipt is the final line. Generic across channels
  (WhatsApp/Telegram reuse the same path). Writing first to a NAMED contact builds on contacts as PERSON-data in
  central memory, with channels per contact and default-channel deduction (`zaelar-contacts-sync.md`). How much of an account's past is copied
  and how much media stays on disk: `zaelar-messaging-history.md`.

## Music connectors (`connectors/{music,spotify}/`) — voice-driven playback

zaelar plays music by voice ("pon música", "ponme a Frank Sinatra", "sube la música", "siguiente", "pausa"). The
mechanism is **connector-agnostic**: the `musica` widget talks to a single seam (`connectors/music/`); providers plug
in behind it — "the music surface works with ANY connector that can stream". For the conversation
manager, music is a widget like any other: playing is the `musica` card's own declared actions (`widget_action`).

- `connectors/music/` — the **agnostic seam** (like `connectors/messaging/` is for WhatsApp+Telegram):
  `base.py` = the `MusicProvider` contract (`connected/search/play/pause/resume/next/previous/set_volume/
  now_playing/status`) + normalized `Track`/`NowPlaying`/`MusicResult` (carrying a ready hablable phrase);
  `registry.py` = a LAZY provider registry (`active()` = first connected); `__init__.py` = the facade
  `control(action, query)`. Fail-safe (never raises); es/en messages (monolingual). (The write-back of each play to memory was the music
  rail's, which nothing starts any more.)
- `connectors/spotify/` — the **first provider**: the Spotify Web API. `client.py` = a sync httpx REST client
  (`search` + `/me/player/*` control) with **NO_ACTIVE_DEVICE recovery** (finds a Spotify Connect device and passes
  its `device_id`); `auth.py` = **OAuth 2.0 Authorization Code + PKCE** (no client-secret) — `client_id` in the
  credential store, tokens in `.meshkore/credentials/spotify.json` (chmod 600, auto-refresh), the callback served by
  `server/spotify_api.py` (`/api/spotify/{status,connect,callback,disconnect}`); `provider.py` implements the
  contract. Ported+trimmed from the retired Hermes agent's Spotify plugin. ⚠️ Playback control needs **Spotify
  Premium + an active device**. Network I/O runs off the event loop (`asyncio.to_thread`). One-click connect: set `SPOTIFY_DEFAULT_CLIENT_ID` (zaelar's own app — a PKCE client_id is
  not a secret) and the user just logs in; otherwise they paste their own client_id (register the app at
  developer.spotify.com with Redirect URI `http://127.0.0.1:43917/api/spotify/callback`). The registry takes more providers without widget changes.
- `connectors/music/youtube_audio.py` — the **free, no-login fallback** provider: resolves a song to a YouTube
  `videoId` (YouTube Data API if `YOUTUBE_API_KEY`, else a stdlib scrape) and plays **only its AUDIO, hidden, inside
  the `musica` widget** (never the `youtube` widget — they are SEPARATE: video vs music). It's always `connected()`
  so "pon música" always plays something; the registry prefers Spotify when connected, else this. Its `play()`
  writes the command to the `musica` widget store (`yt` block); the widget mounts a hidden `<iframe>` and applies it.
- **`musica` widget** (`widgets/musica/`, passive, hand-built) — the music SURFACE, like the `mensajeria` connection
  cards: guided Spotify connect (`ctx.action("connect")` → gets the authorize URL → `window.open`), a Spotify player
  card (now-playing + controls) when connected, and a YouTube-audio card with a **hidden persisted iframe** (reused
  across re-renders so pause/volume don't restart the song) when not. It talks only to `connectors/music` — a future
  provider needs no widget change. **NOT** the `youtube` widget (that's video); the two never mix.

Enabling a connector is **UI-managed**: the operator never edits `.env`. `config/connectors.json`
(written by the `mensajeria` widget's guided flow) holds the enable flags + Telegram credentials, with a redacted
public view (secrets never returned to the frontend). Any new messaging channel joins `mensajeria`, never
its own widget.

## Observability (`observability/`)

It completes the event log (which already records WHAT happens) with the axes to ANALYZE it: `identity.py` (a stable
**`user_id`** per installation — a random UUID4 in the gitignored `config/identity.json`, created explicitly in the
server lifespan; `ZAELAR_USER_ID`, when set, wins over the file — and a **`session_id`** per work session: it starts
on connect, closes with ⏻ or when the tab closes, and a reconnection does not split it) · `flows.py` (reading by
**CORRELATION ID**: flows with their real end-to-end duration, families, actors, tokens and errors) · `api.py`
(`/api/observability/*`). **The correlation id is NOT a new id: it is the `trace` (`voice/trace.py`) PROMOTED** to an
indexed column (`events.corr_id`); a run of the conversation manager carries its intervention's id. What he says for
an open process is delivered to it through the switchboard (`nucleo/switchboard`, V2-931): its `thread` event names
the process's ROW and stays on the run's own trace. A flow's end is EXPLICIT (`kind="flow"`, where the worker session
that spawned it finishes, `nucleo/pulse/flows.py`), not inferred from silence. READ-ONLY: the only writer of
`events` is the bus sink. Doc: `.meshkore/docs/ops/zaelar-observability.md`.

## Server (`server/`)

FastAPI app + routers + entrypoint (`server/__main__.py`), the body. Its lifespan (`server/lifespan.py`,
`server/boot/`) starts the voice in its own process (`voice/child_process.py`; asked to embed it with
`ZAELAR_VOICE_EMBEDDED=1`, the body refuses and says so), the pulse, the supervisor of `backed` widgets and the
memory-queue consumer. Routers include `livekit_api` (token + config), `voice_api`, `voice_child_api` (the voice
process's link), `canvas_api`, `config_api` (`/api/config*`, the full-screen configuration area), `tasks_api`,
`memory/vault_api` (`/api/vault/*`), widgets and pages.

## Config (`config/`)

Runtime settings managed by the UI (gitignored): `settings.json` (⚙ STT/TTS/voice/language), `connectors.json`
(connector flags + credentials), `v2.json` (model routing `fast`/`code_agent` + `memory` [reranker + embedding] +
`active_brain()`), `meshkore.json`. Each has its owner module (`settings.py`/`connectors.py`/`v2.py`) and a **redacted
public view** (secrets → `<key>_set: bool`; any key ending in `api_key` is redacted). `profiles.py` + `doctor.py` =
coordinated profiles + detector (the setup wizard); `credentials.py` = the single writer of the credential store;
`balances.py` = external API balances (proactive where the provider exposes it, reactive through a classified error
for the rest). The shipped defaults: `models.default.json` (the WHY per model row), `resources.default.json`,
`attachments.default.json`, `messaging.default.json`.

## The widgets' state door (V2-884)

`widgets/state_decl.py` (what an app declares its face shows — `state`, `static` with its reason, `by: host` facts;
refused at the gate when missing), `widgets/state.py` (`POST /widgets/{id}/state`: a store per mounted screen, the
order ledger — an order pending until that screen acks its revision —, host facts only the body writes, `forget` on
close/move), `widgets/state_api.py` (the route and the adoption of his hand), `widgets/state_adopt.py` (when an agreed
field moves under his hand, the app's own action runs as his order), `widgets/state_render.py` (ONE line per open app
for the run, its legend, a bounded budget), and the client's one reporter (`frontend/app/widgets/state-reporter.js`,
players through `lib/player-report.js`). `nucleo/circuit/reported.py` reads an act's end state from the report:
unconfirmed is never done. `widgets/background.py` runs a widget's declared cycle off-screen (§Widgets).

## The workers' briefs

- `nucleo/workers/prompts/` — the briefs a Brain Worker reads: `build` (generic) and `web` (browser) compose `context`
  (its moment), `surfaces` (where its result goes), `drawer` (the box it runs in) and `research`. The voice prompt never
  imports them (node 2.891).
- `nucleo/errands/task_recall.py` — a past errand he names: the ledger narrows (`circuit.ledger.search`), ONE chooser
  decides (a lone candidate, a word only one title has, else Jev); the results sheets are read by the same chooser.

## A request's life and the spoken rules

- `nucleo/circuit/spec.py` — a request is born with its END STATE (manifest `done_when`, the escalate call's
  `done_when`, the playbook's, the brief's `end_state`); RAM ledger + the task row's `spec` artifact.
- `nucleo/request/model.py` + `nucleo/circuit/ledger.py` (over `memory/tasks_store.py`) — every request that acts is ONE
  `tasks` row (`kind=inline` included), and the row is the task's state: `session_id`, `cwd`, `waiting_for`,
  `waiting_since`, `deadline`, `ask_id`/`ask`, `playbook`, the trace; a worker session maps onto that row.
- `nucleo/circuit/` — the pulse re-verifies every open spec; the bound is the operator's (genesis `circuit.retries`);
  the verdict is what the mouth says; **`settle` is the one writer of `done | failed | cancelled`** (event
  `task_state`). `circuit.not_the_deliverable` is the one licence of an errand's show: the canvas door asks it for every
  show that comes from an errand (`worker:<task>`, or `sheet:<sheet>` its search fills), and a show that is not the
  deliverable is emitted as a `step` event (family `worker`) instead of a card (CRIT-E21).
- `nucleo/circuit/asker.py` — THE asker: a worker's question, a door's consent ASK, a card's irreversible act waiting
  for his yes (`request/consent_ask.ask_consent`, V2-857) and the manager's own question about a door's act make the
  row wait with an `ask_id` and one `ask` event; a spoken answer reaches its row by the model's `task_say` over the
  board of open processes (`nucleo/switchboard/`), unread, `POST /api/tasks/{id}/answer` a screen one (criteria §4b);
  `nucleo/cli/worker_api_answer.py` is the answer door that decides what the question held.
  `nucleo/request/clarify_end.py` — a clarification ends with its conversation (moved on / expired), one `ask_closed`.
  `nucleo/request/send_errand.py` — the worker's method for ONE act that leaves (a message, a group act, an
  invitation): who each person is, the declared fields, one yes at the exit door. `nucleo/request/send_receipt.py` — the final line of a send is the connector's receipt, read off the order's own outbox row.
- `nucleo/request/inline_answer.py` — the one `rerun` door every bound answer crosses (split from `inline_ask.py`,
  which keeps the ask and `claim`).
- `nucleo/workers/prompts/playbook.py` + `catalog.py` — the worker's method (nine checkpoints), the playbook catalogue
  the WORKER chooses from (`errand | message | document | lista`; `which` only suggests) with `checkpoint_one`, and
  the two-layer bridge catalogue (headlines in the brief, a family's full set through the bridge).
- `nucleo/workers/exit_gate.py` — the harness at every exit that leaves (`leave`, over the acts declared in `EXITS`, V2-857): checkpoint 1 closed, the message door
  (`card.licence`, his recipient, the held row) and the taint, read on what leaves.
- `nucleo/workers/envelope.py` — the worker envelope (V2-867): a worker is admitted only above the floor
  (max(`admit_free_ratio`×total, `voice_reserve_mb`), `config/resources.default.json`), one at a time, with no deadline
  start; `reason()` names the wait (`waiting_room` · `waiting_voice` · `queued_behind`); `shed(seconds, source)` /
  `unshed(source)` hold and release per source; `relieve` pauses the newest worker under pressure.
  `nucleo/workers/room.py` — `async with room_for("browser")` around both Chromium launches (the owner's window,
  `search/browser.py` through `search.hooks.room`): pause the newest worker, launch, resume only its own pauses.
- `nucleo/runtime_ids.errand_key` — THE key of anything stored per errand (the row id, else the boot-stamped id),
  never the per-boot `task_id` (V2-868); the brief store stamps `brief["errand"]` and `circuit.breadth.brief_of`
  refuses a stranger's. `nucleo/request/sign_in_wait.py` — a sign-in the engine cannot do parks the errand as ONE
  question through the asker and resumes the same row on the confirmed sign-in. `widgets/results/provenance.py` — a
  worker's result row needs a url or a known source, else `rejected` with its reason.
- `widgets/directory.py` + `widgets/contactos/{model,groups,group_actions}.py` + `nucleo/memory_agent/contacts.py` +
  `memory/rem/contacts.py` — who he means: one ranking by sound and closeness, filtered by the act; groups as rows
  with ids; contacts as structured memory with `who(description)`; REM links one person's records (never deletes).
- `nucleo/events/` + `rules/subscriptions.py` — an event is routed by `nucleo/events/route.py`; a rule «when X
  arrives, do Y» is an `on_event` row served by one stream worker per stream; its topics, like every class a leaving
  act is decided by, are the event types `nucleo/events/vocabulary.py` declares once.
- `rules/` — every standing rule and preference is a scoped row; `rules.shape` writes it once from his words,
  `consent.decide` reads its gate, `rules.prompt` composes only the notes in play (`zaelar-rules.md`).

Architecture: `zaelar-architecture.md` §5h (the request) and §5i (the conversation manager's doors, in order).

## Pieces split out of larger files

Each one is a verbatim move with no behaviour change; the source module imports the names back, so callers and
monkeypatches keep working. Look here before grepping for a name that seems to have disappeared.

- `nucleo/llm/anthropic_sse.py` — the Anthropic SSE parser (out of `nucleo/llm/fast_client.py`).
- `nucleo/dispatch/listener.py` — the escalation listener; `dispatch.py` stays the facade.
- `nucleo/workers/session_notes.py` — the session's notes as a mixin; `nucleo/workers/tool_steps.py` — tool-step readers.
- `memory/routes_store.py` — the `playbook_routes` table (out of the memory facade).
- `server/canvas_api.py` — the canvas routes, on their own router (out of `voice_api.py`).
- `voice/interrupt_grammar.py` — the hard-interrupt grammar (out of `attention.py`).
- `voice/engine/pipeline/prewarm.py` — the worker prewarm (out of `pipeline/agent.py`).
- `i18n/langspec.py` — the `LangSpec` dataclass (out of `voice/engine/core/langs.py`).
- `connectors/email/headers.py` — header and sender-authentication readers (out of `mailbox.py`).
- `widgets/agenda/twins.py`, `widgets/youtube/helpers.py`, `widgets/mensajeria/{answers,timing}.py` — out of
  each card's `data.py`.

The size ratchet (`tests/infrastructure/unit/test_files_and_functions_only_shrink.py`, node 7.57) stops the split
files from growing back.

## Reference docs by mechanism (not listed in `CLAUDE.md`)

| Mechanism | Doc |
|---|---|
| One bounded-choice primitive and where it may sit | `.meshkore/docs/modules/zaelar-decision-model.md` |
| One canonical home per datum; what memory is not for | `.meshkore/docs/architecture/zaelar-domain-stores.md` |
| A commission's durable record | `.meshkore/docs/modules/zaelar-jobs.md` |
| The playbook routes (what serves this kind of errand) | `.meshkore/docs/modules/zaelar-playbook-routes.md` |
| The genome (identity, generation, heritable genes, `python -m genome diff`) | `.meshkore/docs/modules/zaelar-genome.md` |
| The agenda's numbered task lists | `.meshkore/docs/modules/zaelar-agenda-task-lists.md` |
| The agent's own filesystem (`library/`) | `.meshkore/docs/modules/zaelar-agent-filesystem.md` |
| Speaker identity | `.meshkore/docs/modules/zaelar-speaker-identity.md` |
| Directing a research errand | `.meshkore/docs/architecture/zaelar-research-direction.md` |
| The Google connector (one account, six doors) | `.meshkore/docs/modules/zaelar-google-connector.md` |
| Cloud files connectors + explorer | `.meshkore/docs/modules/zaelar-cloud-files.md` |
| Photos picker + gallery | `.meshkore/docs/modules/zaelar-fotos-connector-and-widget.md` |
| Video widget + video-account connector | `.meshkore/docs/modules/zaelar-video-widget-and-account-connector.md` |
| Embedded torrent add-on | `.meshkore/docs/modules/zaelar-torrent-addon.md` |
| Mobile shell (PWA) | `.meshkore/docs/modules/zaelar-mobile-shell.md` |
| Update channel | `.meshkore/docs/modules/zaelar-update-channel.md` |
| Local daemon: architecture, permission circuit, browser window, the outbound relay (frames, ops), session export | `.meshkore/docs/modules/zaelar-local-daemon.md` |
| Local daemon: build/release, threat model | `.meshkore/docs/ops/zaelar-daemon-build.md`, `.meshkore/docs/security/zaelar-daemon-security.md` |
| Where a browser window for him can open — a display here, a connected daemon that declares `browser.auth` (registered by its transport), or nowhere (a sign-in then BLOCKS the process and says why) | `nucleo/browser_window.py` (its docstring is the reference) |
| Config tabs + connector registry, widget naming | `.meshkore/docs/architecture/zaelar-config-connectors-v2083.md`, `.meshkore/docs/architecture/zaelar-widget-naming-v2082.md` |
| Memory re-verification cycle | `.meshkore/docs/ops/anexos/zaelar-memory-cycle-playbook.md` |
