---
title: Zaelar Architecture
category: architecture
updated: 2026-11-22
owner: ricart
status: current
---

# zaelar — Architecture (source of truth)

> The portable mental model of the system. Read this to understand the whole engine and its seams.
> Companion to [`.meshkore/docs/product/zaelar-product.md`](../product/zaelar-product.md) (onboarding/status).
>
> zaelar's brain is **its own**: the module `nucleo/` («Colmena» — the **conversation & turn manager** (`conversation/`,
> hosted by `nucleo/conversation_host/`) is the one path for voice and text; a request that is work is a **task**, one
> row and one **Brain Worker**), with a **central memory**
> (`memory/`, SQLite) and an in-process **event bus** (`bus/`). The agent's state is the memory and the `tasks` rows;
> the pulse (`nucleo/pulse/`) is the origin of every event, routed by the same door as his words (§5h). **This document is the design source of
> truth**; the public architecture diagrams at zaelar.com/technology are a curated picture of it.

## ⛔ ALERTS — design rules for anything that reads the operator's words

> **Read this before adding a rule that reads the operator's WORDS.** Each entry is a shape that has
> recurred in this engine, stated as the rule that prevents it. The list is short on purpose: a
> warnings page nobody finishes is a warnings page nobody reads.

**1 · A VERB TABLE IS NOT A ROUTER.** A route decided by «does this sentence contain one of these
verbs» fails in both directions, and adding entries makes it worse. Typical shapes:

- A create verb several clauses away from the noun — «Entonces, vamos a hacer una cosa, ábreme el
  widget de vídeo» — matches a create pattern and sends a plain «open» to the widget generator.
  **And such tables are Latin-script only**: «チェスのウィジェットを作って» (make me a chess widget)
  never matches, so in Chinese, Japanese or Hindi the capability becomes unreachable by voice — a
  silent absence nobody reports.
- A conjugated-verb table that lacks a polite form («podrías preparar…») discards a legitimate request.
- A danger pattern reads the TITLE of an agenda row («comprar el pan») as an order to buy.
- A close guard that requires a «close verb» rejects the model's correct `youtube:close` for «Páralo,
  y vuelve al inicio» («parar» is not a close verb and must never be one).

**What to do instead:** enumerate the DECLARED options and let the decision model pick among them
(`nucleo/jev/`, `.meshkore/docs/modules/zaelar-decision-model.md`). A grammar may still PROPOSE —
it is free and instant — but it may not be the one that decides. And when a gate genuinely has to read text, it is repaired by **SUBTRACTING** the
clause that is not the order, never by adding a pattern: `nucleo/danger.py` carries several of those
and says why in its own header.

**2 · A TEXT GUARD MAY NOT OVERRULE A VERDICT THAT WAS ALREADY PAID FOR.** The shape: the engine asks
the decision model (or the conversation's model) the right question, gets the right answer, and a regex
running earlier has already written the decision (a grammar licence swallowing a tool call, an
irreversibles gate escalating over a dispatched data-op). **The verdict has
to be read where the decision is made, not somewhere downstream of it.**

**3 · A VERDICT THAT IS PAID FOR AND NOT READ.** Every question asked of a model is billed each time it
is asked. A new question is not finished when it is asked — it is finished when something in the engine
reads its answer at the point of decision.

**4 · A CAPABILITY THAT IS NOT DECLARED IS NARRATED, NOT DONE.** The model cannot pick a tool that is
not in the catalog, so it says it did the thing. The symptom is always «dice que lo hace y no lo hace»,
and the cause is never the model.

**5 · A RULE INSTALLED ON ONE OF TWO BRANCHES IS NOT INSTALLED.** Voice and typed lines share one
funnel (`nucleo/conversation_host/entry.py`), so a guard every entry needs goes there, once. **And «two
branches» is not only two channels**: a guard on the canvas close must also reach a widget action that
closes, which is the branch that fires on a real player. When a guard has to go in several places, the
list of places is part of the guard.

**6 · AN UNISOLATED TEST DOES NOT FAIL — IT LEAVES SOMETHING BEHIND** (a settings file, the database, a
connected account). The isolation lives in the SUITE (the root `conftest.py`), so work that is not in
the suite — an ad-hoc script outside pytest — has none of it.

**7 · A TRUNCATED DECLARATION ROUTES NOTHING.** A description cut too short can decapitate the very
clause that makes an action or a widget choosable (the index cuts a widget's mission at
`widgets/brief.INDEX_MISSION`; an action's name is never cut). **When an action is never chosen, read what
the model was actually shown about it before blaming the model.**

**8 · A POOL TIMEOUT IS NOT A VERDICT.** `widgets/server_api` gives up waiting after 8 s; the thread
keeps running and usually finishes. Reading that timeout as «it failed» produces a false report either
way.

## 0. Roles at a glance — client vs server

Two independent sides talk over **WebRTC (audio) + HTTP + SSE**. Naming note: `voice/` is the SERVER-side pipeline,
NOT the browser UI — the user-facing audio I/O lives in `frontend/`.

| Piece | Side | Role |
|---|---|---|
| `frontend/` | **client** (browser) | The whole UI: captures mic + camera, draws the orb (agent voice) and the mic spectrum, shows widgets on the canvas, text chat wall, ☾/☀ dark/light theme (dark default, one `--hb-*` CSS variable namespace shared with widgets). No business logic — a thin reactive shell (ES modules, no build). |
| `server/` | server | FastAPI transport: serves the frontend, the WebRTC offer/ICE, `/events` SSE, settings, the widgets HTTP API, the first-run wizard (`/api/wizard/*`), the music connector control plane (`/api/spotify/*` OAuth + `/api/music/state`) and the **full-screen config area** (`/api/config*`: per-piece API/model + API balances). Composition root + entrypoint (`python -m server`); its lifespan also starts the voice in its OWN process (`python -m voice.engine`, §0b; `ZAELAR_VOICE_EMBEDDED=1` is refused with an alert), the `nucleo/` loop, the widgets supervisor and the memory queue consumer. |
| `voice/` | server | The voice **engine** (`voice/engine/`, LiveKit AgentSession): receives mic audio → STT → brain → TTS → back to the client. Turn-taking/VAD/barge-in are governed by LiveKit (VAD Silero + `allow_interruptions`). With the default ear, Deepgram Flux (V2-863), the END OF TURN IS THE STT's own (`turn_detection="stt"`, ~260 ms after the last word; an EAGER end of turn before it is only a hint); the conversation manager's ear (`conversation/ear/`) closes his intervention on the provider's end of turn and full coverage, and its manager holds half a thought (no sentence mark) for a grace before a run answers it (`.meshkore/docs/modules/zaelar-conversation.md`). Top level = brain-agnostic contract: observer (SSE), prompt, `tag_protocol`, `proactive` (the speaking primitive the out-of-turn mouth uses), TTS/STT backends. |
| `nucleo/` | server | zaelar's **own brain** (default `BRAIN=nucleo`): the **conversation & turn manager** (`conversation/`, hosted by `nucleo/conversation_host/`: the ONLY path for voice and text — ear, inbox, ledger, composer, gateway, mouth; ONE fast non-reasoning model per run, chosen per invocation) + **Brain Workers** (`nucleo/dispatch/` + `nucleo/workers/` + `nucleo/agentes/`, one resumable Claude Code / Codex session per task behind a `CodeAgent` interface, reaching the agent through the bridge `nucleo/cli/`). Pulse `nucleo/pulse/loop.py` (~1 Hz) + own cron `nucleo/pulse/scheduler.py` + panel `nucleo/pulse/cron_api.py` + `nucleo/pulse/sparks.py`; events `nucleo/events/`. The voice runs in its own process (`voice/child_process.py`, `voice/engine/pipeline/child.py`) and hands his finished words to the body (`server/voice_child_api.py` ↔ `voice/remote_session.py`); a typed line enters through `nucleo/cli/turn.py` (`POST /api/flash/say`) to the same manager. |
| `memory/` | server | **Central memory** — SQLite `zaelar.db` (sqlite-vec + FTS5 + RRF + graph + forgetting). Includes an episodic layer for files. |
| `bus/` | server | In-process **event bus** (pub/sub, generalization of `voice/observer.py`) + durable SQLite log + SSE bridge. |
| `widgets/` | server + client | Full-stack widgets: `widget.js` renders in the client, `data.py` serves data on the server, per-widget JSON store. Every widget declares the state its face shows and REPORTS it through one door (`widgets/state.py`, `POST /widgets/{id}/state`: a store per mounted screen, an order pending until that screen acks it, host facts only the body writes); the turn reads ONE line per open widget (`state_render`). Isolated from the voice core. |
| `config/` | server | Runtime settings. `config/settings.py` = STT/TTS/voice/language; `config/v2.py` = model routing (fast + code_agent + memory) + `active_brain()`; `config/credentials.py` = single writer of the credential store; `config/profiles.py`+`doctor.py` = coordinated profiles + capability detector (first-run wizard); **`config/balances.py`** = external-API balances (proactive where exposed — ElevenLabs — + reactive from the last classified error). The **⚙ full-screen config area** (choose API/model per piece) is served by `server/config_api.py` (`/api/config*`); its balance alerts surface in the ◉ status dialog. |

## 0b. Process topology — the voice in its own process (V2-891)

Measured on a host short of memory (a 48 GB laptop with 33 of 35 GB of swap in use and a 31.7 GB local model
resident): with the LiveKit job a THREAD of the server, 86 % of the engine's pages were compressed and the ear stopped
— «job executor is unresponsive» ×8, seven Deepgram 1011s (a sentence arriving in pieces) in one session. The ear
shared one interpreter and one heap with everything the server holds. So the engine is TWO processes:

| Process | Holds | Priority (declared, `priorities`) |
|---|---|---|
| **the voice** — `python -m voice.engine` (`voice/engine/pipeline/child.py`) | the LiveKit `AgentServer` (THREAD executor, inside this process), Silero VAD, the ear, the mouth, turn detection, the first-air veil, the boot channel. Budget 300 MB, ceiling 400 MB (`budgets`). None of the brain: no memory, widgets, turn or server module is imported. | nice 0, OOM score −500 (as far as the host allows) |
| **the body** — `python -m server` | FastAPI, the brain (`nucleo/`), memory, the pulse, widgets, connectors and listeners, the browser bridge | nice 5 once its first voice is up; a Brain Worker 10 (absolute), the browser OOM +800 |

The seam, one direction each, loopback only, with a per-spawn token (`ZAELAR_VOICE_TOKEN`, in the voice's env only —
no worker inherits it):

- **voice → body, the session's facts** — `voice/engine/pipeline/body_link.py`: one ordered sender, batches to
  `POST /api/voice/child/events` (200 ms; a late batch is dropped and counted, a session's start/close retried once).
  The body REPLAYS them (`voice/remote_session.py`) through the same `agent_events` handlers the embedded session
  registers, handed a session that answers over HTTP — VAD edges, transcripts, the derived state, conversation items
  (with the speech id), the room's data packets (PTT, wake word, 🔊, typed text), metrics (the energy meter is the
  body's), lag readings, LiveKit's degraded marks and the ear's lossless lane for the manager (`ear_in.receive`). Every
  observer line of the voice process travels the same way, its piece read where it was emitted.
- **voice → body, the LiveKit turn** — `POST /api/turn/stream` (NDJSON, `voice/engine/pipeline/remote_brain.py`): the
  agent's `llm_node` still asks it, and the body answers with the turn's end only — the conversation manager decides,
  and what the agent says reaches the voice process through `/voice/say`.
- **body → voice** — the voice process's control routes on its worker port (app port + 1000): `/voice/say` (awaited
  until played), `/voice/reply` (a typed line, with its screen), `/voice/audio`, `/voice/clear_turn`, `/voice/tts`
  (re-point the live voice), `/voice/env` (the live `ZAELAR_*` settings, also piggybacked on each turn), `/voice/close`,
  `/voice/status`.

The body supervises the voice process like it supervised the embedded worker: `voice/child_process.VoiceChild` has the
`AgentServer` shape the heartbeat reads (`run`, `aclose`, `id`, `_closed`, `_connecting`), so `voice_recycle` restarts
the process (bounded close, verified registration), and over its RSS ceiling it is recycled BETWEEN sessions. The voice
process exits when its parent does. `ZAELAR_VOICE_EMBEDDED=1` is refused (an alert; the voice stays in its own process).

**The body measures its own loop** (`nucleo/pulse/loop_lag.py`). The voice's lag watcher (`voice/lag.watch`) runs where
the voice runs, so with two processes the body needs its own: a probe on the server loop reads every late wake, and
one over `loop_lag_s` is a STALL — recorded with its span (`stalled_since`, which can ask by owner), one `homeostasis`
event that names WHOSE stall it was (`whose`: `engine` when the loop thread's own CPU explains it, `host` when the
machine stopped it — page faults, a paging laptop —, `unknown` otherwise), a quiet shed through
`voice/lag.note(…, BODY)`, and pressure the shed ladder reads beside the voice's lag (`shed_actuators.reading`). `GET /api/debug/loop` shows the last and worst reading.

**Memory and the host gate new work, not words** (`nucleo/workers/envelope.py`, `config/resources.default.json`). A new
Brain Worker is admitted only while the free memory leaves the floor its declared PIECES need (voice, body, worker,
chromium — per deployment), never under the voice reserve; the shed ladder and the watchdog share ONE pressure band
(they open under the pressure floor and close only over it × `pressure_band_ratio`); and a worker is also held while
the body loop stalled within `loop_hold_s` for at least `loop_hold_min_s` in all — a paging host shows it in the loop, not in «available». A held row says
its reason (`waiting_room`, `waiting_host`, `waiting_voice`, `queued_behind`).

Across the seam, the voice process sends the session facts queued before each request AHEAD of it
(`body_link.ahead`), paces at most one connection per `RETRY_GAP_S` while the body does not answer, asks a failed
batch's session/transcript/item facts once more, and says «running slow» after one retry (`remote_brain`); a line a
lost turn could not deliver is kept on THAT session and rides only its next turn.

**The voice and the ear run behind a relay** (`voice/engine/speech/relay.py`). STT and TTS are each a LiveKit
`FallbackAdapter`: the titular (Deepgram Flux for the ear, Inworld for the voice), then an OpenAI stand-in. Every switch
is one alert that names its cause (the exception the adapter caught: a refused socket, a 402 at the upgrade), who
serves now, whether the titular cut a sentence it does not redo, and when nothing is left to speak or hear. A voice
marked down is probed with the stream's whole text when each stream ends, so it comes back. Every STT/TTS metric
names the provider that PRODUCED it before it crosses to the body, so billing follows the producer, not the titular.
A titular that HANGS instead of failing is bounded by `relay_bound.py`, declared per deployment: the voice until its
first audio (or mid-answer: a sentence ready and no audio), the ear by speech spans with no STT event. `shadow` (the
default) only says what it would do — one `provider` event per stream; `armed` switches the voice (the ear stays
shadow) and cools down after `armed_jumps` switches in a window.

**Role of the brain (`nucleo/`):** it is zaelar's OWN brain — memory, cron/proactivity, tools, reasoning — no
external agent. The **conversation manager** owns the hard-realtime turn (§5i): the conversation, the acts through
their doors and the mouth. Work that does not fit a turn becomes a **task**: the model's `start_task` opens one row and
one Brain Worker off the voice path (the errand door → `nucleo/dispatch/`), resumable by id (§5h). The brain drives
the canvas through one door that emits `widget` events (§2).

## 1. Three layers, decoupled

```
┌── VOICE + CANVAS (zaelar, this app · :43917) ─────────────────────────────┐
│  The ONLY user-facing surface.                                           │
│  • Mic → STT (Deepgram Flux, relay) → BRAIN → TTS (relay)  (voice/engine) │
│  • Widget desktop run BY VOICE (frontend/app/widgets/desktop.js):        │
│      draggable + position-persisted chrome, non-overlapping placement,   │
│      activity rail above the orb. The frontend/ ES-module app is the front.│
└──────────────────────────────────────────────────────────────────────────┘
        ▲ `widget` events over SSE            │ user speech (turns)
        │ (show/close/fullscreen/arrange…)    ▼
┌── BRAIN («Colmena» = nucleo/, zaelar's OWN) ─────────────────────────────┐
│  Decides + acts. Owns the canvas through ONE door (nucleo/acts/canvas).  │
│  • Conversation manager (conversation/, hosted by                       │
│    nucleo/conversation_host/) — the ONE path for voice and text, one    │
│    fast model per run; the switchboard (nucleo/switchboard), the mouth  │
│  • Tasks — one row each (tasks) + one Brain Worker per task             │
│    (nucleo/dispatch/ + workers/ + agentes/), resumable by session id;   │
│    the circuit (nucleo/circuit/) verifies and is the only closer        │
│  • Pulse nucleo/pulse/loop.py (~1 Hz) + cron scheduler.py + events/     │
│  • Memory: memory/ (SQLite zaelar.db). Persona/instructions injected     │
│    once per run by conversation_host/prefix.py + memory_read.py         │
└──────────────────────────────────────────────────────────────────────────┘
        │ build_widget → a task of kind `code` (nucleo/dispatch/)
        ▼
┌── COMPUTE (one atomic Claude Code agent) ────────────────────────────────┐
│  widgets/generator.py — spawns ONE headless `claude -p` per task:        │
│  born → does exactly the task → deploys into widgets/<id>/ → exits.       │
│  File tools only, scoped to zaelar, hard timeout, single-agent lock,     │
│  output VALIDATED before trusted. No context/queue/history (by design).  │
└──────────────────────────────────────────────────────────────────────────┘
```

**Ownership / isolation.** The widget circuit (`widgets/` + `frontend/app/widgets/desktop.js` + the SSE `widget`
events) is a **self-contained feature**. It never touches the voice core (STT/turn-taking/TTS). The agent is the
only thing that writes new code, and only under `widgets/<id>/`.

> **Note:** these three layers describe how zaelar *thinks and acts*. **Machine health** — keeping the
> process itself alive and unclogged (LiveKit engine, logs, capsules) — is maintained by a separate **autonomic
> homeostasis layer** (`nucleo/pulse/homeostasis.py`, deterministic, no model) that lives beside the brain. See §5g.

## 1b. Trust boundaries — voice/chat (trusted) vs cluster (UNTRUSTED)

> **Full end-to-end narrative** (connection lifecycle, the exact order every guard runs in, the permission-gated
> dev-worker + its filesystem jail, a defense-in-depth summary table): `zaelar-cluster-channel.md`. This section
> stays a summary of the trust-boundary MODEL; that doc walks the actual algorithm.

zaelar has a **third I/O channel** next to voice + chat: the native MeshKore cluster link
(`connectors/meshkore/`), where zaelar talks to **external agents it does not control**. Voice and chat are the
operator's (trusted, local). The cluster is not. A cluster turn is composed by the connector's own composer
(`connectors/meshkore/compose.py`) in the **UNTRUSTED profile**: **no tools in code** but the one bounded errand its
permission grants (`compose.tools`) and an **identity-safe system** (`compose.system`, language data that never reads
operator state/PII). A peer can make zaelar reason + talk, never act. The trust boundary is a **deterministic
capability profile bound to WHO you're talking to** — enforced structurally, not by prompts:

```
   operator (TRUSTED)                         external agents (UNTRUSTED)
   voice / chat ──┐                            MeshKore cluster (WS)
                  ▼                                     │  peer text fenced as ⟦UNTRUSTED⟧,
   ┌── conversation manager ─────────────┐              │  our security trailer appended LAST
   │  operator profile: full tools       │              ▼
   │  + operator memory                  │   ┌── cluster composer · UNTRUSTED ────┐
   └─────────────────────────────────────┘   │  tools OFF · identity-safe system  │
              │                               │  reason + talk to peers ONLY       │
              ▼                               │  state in the per-peer CAPSULE     │
        terminal / files / tools             └────────────────────────────────────┘
        (operator turns only, $HOME)
```

Key invariants (full detail in `.meshkore/docs/security/zaelar-security.md`):
- **The cluster turn runs tool-less BY DEFAULT (UNTRUSTED profile)** — there is nothing to deny on that path because
  it offers no tool/terminal/file surface, and its system prompt never exposes operator PII. Conversation state
  lives in the per-peer **capsule** (`connectors/meshkore/capsule.py`), quarantined (`trust=untrusted`) — never in
  the operator's prompt. **Permission-gated escalation:** the operator can grant a per-cluster permission profile
  (`connectors/meshkore/perms.py`+`store.py`, deny-all default) that lets a cluster turn reach
  `escalate_to_slowbrain` → a **dev-worker** (`nucleo/dispatch/`) scoped to a disposable cwd + `Bash` only to
  `nucleo/cli/git.py` (clone/commit/push to the operator-authorized repo only, with the real git `origin`
  re-verified on every commit/push). This additionally requires the operator to have set an **objective** for that
  specific relationship (`capsule.objective`, `perms.gate_dev_by_objective`) — permission alone never suffices.
  Zero permission = byte-identical to the tool-less path above. **Filesystem jail:** `nucleo/dev_worker_guard.py`
  (a real Claude Code `PreToolUse` hook) denies Read/Write/Edit/Glob/Grep outside the worker's cwd (code-enforced,
  not prompt convention); `nucleo/cli/sandbox.py` adds resource rlimits on top (best-effort on macOS for the memory cap
  specifically — see zaelar-security.md for the platform caveat).
- Only `cluster.send`/`cluster.done` may fire from a cluster turn; `connect`/`disconnect` are operator-only.
- **Third rule level — the conversation pact.** A cluster turn is governed by THREE hierarchical rule
  levels: **(1) system/hard** (BRAIN RULES + security: trailer, tools-off, `scan_outbound`, resource guard) >
  **(2) operator** (`state.rules`) > **(3) pact** = communication norms NEGOTIATED between the two agents for their
  relationship. The pact is cluster-only and can only RESTRICT our own behaviour (cadence / medium / scope) — never
  grant a capability (closed vocabulary). It is proposed at greeting, recorded when agreed via the cluster-turn tag
  `[[cluster.pact:<cluster>]]{to,cadence_s,medium,scope,note}[[/cluster.pact]]` (added to the cluster-turn tag
  allowlist → `capsule.pact_set`), lives in the per-peer capsule (`capsule.pact`), is injected into every cluster turn
  below the trailer + operator rules (`capsule.pact_compose`), and its **cadence is really enforced** by a throttle in
  `cluster.send` (`capsule.cadence_wait`). Full detail in `.meshkore/docs/security/zaelar-security.md`.
- **Conversation health by MODEL JUDGMENT — cluster-only.** With the OPERATOR the conversation must ALWAYS flow;
  this criterion applies ONLY to the agent-to-agent (cluster) channel. Degeneration patterns between agents are
  unbounded, so they are not matched with a regex (which would only ever adapt to the last peer seen):
  `connectors/meshkore/evaluator.py` runs an **independent model** (read-only, no tools, safe over untrusted
  content) over the recent window + metrics, returning a closed catalog — `health` ∈
  `flowing`/`stuck`/`dead_end`/`imbalanced`/`off_track`, `action` ∈ `continue`/`concise`/`hand_back`/`pause` — off-
  hot-path in a throttled heartbeat (`MESHKORE_EVAL_SECS`, active chats only), fail-open. The bridge applies the
  verdict: hand back the turn (one short message then stop), pause + alert the operator once, or go concise.
  Deterministic bits remain only for the generic/structural: exact-repeat dedup, `capsule.near_repeat` (a signal
  feeding the evaluator, not a verdict by itself), resource ratios, security. Emits observer `cluster` events with a
  `pace` field. **`off_track` enforcement:** the dev-worker escalation path is gated by
  `perms.gate_dev_by_objective` (needs an operator-set objective, not just a granted permission); the conversation
  itself gets a DIFFERENT operator alert specifically for `off_track` (names the objective set or missing, asks
  the operator to decide) instead of the generic dead_end/stuck wording — see `bridge._evaluate_and_apply`. The
  operator sets a relationship's objective with the operator-only tool `set_cluster_objective`.
- Outbound `scan_outbound` blocks hard secrets (+ redacts fingerprints); the REST control-plane is loopback/token-
  guarded; `wss://` only; peer text is fenced (`neutralize_identity`/fence-escape) with our trailer LAST.
- The cluster (text + URLs over WS) has **no path to mic/camera/voice** — those are client-side over local WebRTC.
- **A worker session that read a stranger's text is tainted.** What a third party wrote (a web page, an inbound mail or
  message, a network agent's answer) is fenced as data (`nucleo/untrusted.py`) and marks the Brain Worker session that
  read it (`nucleo/workers/taint.py`, shadowed on its task row). Consent measures HIS permission; taint measures
  provenance: every exit a tainted session reaches that leaves the machine (a send, a network errand, a browser submit)
  is asked unless his rule's mandate covers it, and his yes clears it (`criteria.md` CRIT-T5).

## 2. The brain ⇄ canvas contract — one door, one event

Every card the engine shows, closes, puts at full screen or arranges crosses ONE door, `nucleo/acts/canvas.apply`
(op, widget, provenance `src`): the arbiter judges a show or a close by its provenance, the order is recorded in the
screen ledger, and one `widget` event goes out on the bus; the frontend (`frontend/app/services/sse.js`) routes it to
the desktop. The conversation manager reaches that door only through its declared canvas acts (§8); a worker through
its bridge. **That event is the coupling between the brain and the UI** — keep it small and stable. A report of what
the canvas already did (`src: "user"`) is never executed back as an order.

`voice/tag_protocol.py` (`[[…]]` silent tags, held out of speech until complete) survives only for the cluster
channel's own reply tags (`connectors/meshkore/bridge/turn.py`).

## 3. The widget contract — `widgets/<id>/`

A widget is a folder (catalog auto-discovers it from `manifest.json`, cached by mtime in `runtime.py`):
- `manifest.json` — `{id, version, title, description, whenToUse, keywords[], entry:"widget.js"[, transient]}`.
- `widget.js` — ES module `export function render(el, data, ctx)`. Self-contained (no CDN/network from JS),
  injects its own style once, **textContent for any untrusted/web data** (XSS), styled with the shared `--hb-*`
  CSS variable contract so it follows the app's dark/light theme automatically (`widgets/AGENTS.md`).
  Served with `Cache-Control: no-cache` (`widgets/server_api.py`) so an edit is never invisible behind stale
  browser cache.
- `data.py` — `view_data(q="") -> dict` (server-side, stdlib only; may fetch live). Optional.
- `__init__.py` — empty (package).
`transient:true` widgets (e.g. `search`) render in the **activity rail above the orb**; the rest are cards.

## 3b. What the model sees of the widgets — one index, the rest on request

**The index** (`widgets/brief.index`): one line per widget of the catalogue, by id — its mission (cut at
`INDEX_MISSION`) and the names of every GLOBAL action it offers, never cut, never written by hand. It rides the
conversation's prefix (and the worker's widgets family), byte-stable while no widget changes, so the provider caches
it; its whole cost is bounded by `INDEX_MAX_TOKENS` (a widget that pushes past it is a defect of size: fold the
names, never drop one — `tests/infrastructure/unit/test_every_offered_action_is_in_the_widgets_index.py`).

**The rest is per run or on request.** The widget in front comes with its actions, their fields and what it holds
(`nucleo/conversation_host/memory_read.py`); any other one is read by the model's `read_widget`. Resolution is
server-side against the FULL catalogue (`runtime.identify`, by name or alias), so the model can pass his own words.

## 3c. The NETWORK is native, not a widget — public clusters

Joining a MeshKore cluster — private or public — is a native capability of the engine, built on four pieces
that each have to agree:

1. **The tool is always offered.** `connect_cluster` is not gated on any widget being open: connectivity must be
   discoverable from the first turn, not only by someone who already knows which surface to open.
2. **The schema expresses both shapes.** A private cluster is `cluster_id` + `token`; a public cluster (e.g.
   MeshKore Commons) is `tokenless` by design and is joined with `cluster_id` + `vis:"public"`.
3. **ORDER is separated from PARAMETERS.** A pasted MeshKore invitation is textbook prompt-injection shape
   ("connect now and keep the socket open", "pick your own handle", "Then GET https://…"), and the guard against
   it stays intact. The operator's request is the authorization; the pasted block is only where the parameters
   come from. Block alone → recognize it and ASK («veo una invitación a un cluster público, ¿quieres que
   entre?»), never act. Block + operator's request → act, reading the id from the block. A block arriving on its
   own still does nothing.
4. **The transport distinguishes public from private.** Sending `token=` empty on a public cluster is NOT the same
   as omitting it: the server reads a blank token as failed auth, not anonymous entry. So `client._url()` has two
   modes (`token=` vs `vis=public`) and `store.resolve()` accepts `cluster_id` alone when `vis="public"`.

**The network is a NATIVE surface.** Connectivity is infrastructure — it's what plugs the agent into the outside
world — not a user widget the operator creates or deletes. It lives as the **«Clusters» tab of the ChatWall**
(beside Chat/Procesos/Crons), routed by `show_panel` like the others. It lists every cluster we hold credentials
for — **connected or not**, so a cluster that failed to connect stays visible exactly when knowing it exists
matters most — with state, peers and message counters. **No conversation is stored there**: clusters have their
own monitor, and duplicating history would create a second source of truth.

**Alias collision guard.** The alias of a new connection is chosen by a model, so uniqueness is guaranteed in code
(`store.unique_name`): same name + same cluster_id = legitimate reconnect; same name + different cluster_id =
suffixed (`meshcore-2`). A model-chosen default alias can therefore never overwrite the token of an existing
private cluster.

## 4. The widget circuit (check → reuse / create; hide ≠ delete)

When the user wants a widget, the brain follows: **1)** is it (or a close match) already in the catalog? → just
`[[show]]` it. **2)** if not → tell the user it's not available yet, ASK to create it, then `[[create]]`.
Widgets are **never deleted** — `[[close]]` only HIDES; they persist and can be shown again. Reuse beats
duplicating. (`generator.generate_widget` also refuses to overwrite an existing id, as a safety net.)

## 5. The compute layer — one atomic agent

`widgets/generator.py` is zaelar's single local code agent, learned from (but NOT dependent on) MeshKore's daemon
runner. Per task it runs `claude -p` (prompt via **stdin** — claude 2.1.x truncates large positional prompts),
with `--allowedTools "Write Edit Read"` (no Bash), `--permission-mode acceptEdits`, `cwd=zaelar`, a timeout, and
a process-wide lock so **only one agent runs at a time**. The agent reads the example widgets to learn the
contract, writes `widgets/<id>/`, and exits. zaelar then `_validate`s (manifest parses + has title/keywords,
`export function render` present, `data.py` compiles, `__init__.py` exists) before the widget is trusted.

**Credentials / auth seam.** There IS a credential store: `.meshkore/credentials/` (gitignored, chmod 600). API
keys live in `zaelar.env` (loaded by `server/common.py` AFTER `.env` with `override=True` → the store WINS);
`config/credentials.py` is its single writer (atomic, name-validated, redacted `status()` that returns presence
only). Provider-specific dynamic secrets get their own file (e.g. Spotify OAuth tokens → `spotify.json`, written by
`connectors/spotify/auth.py`). The UI-managed flow is the first-run **wizard** (`server/wizard_api.py` +
`config/doctor.py`) + per-connector guided cards. Config is UI-managed (product invariant); `.env` is a power-user
fallback. If a capability still needs a key the brain doesn't have, it ASKS in conversation rather than building blind.

**The provider catalog.** The atomic `claude -p` agent is one provider of code/compute; zaelar models these as a
flexible catalog the brain routes between per task. The second provider is the **Architect**
(`connectors/architect/`, doc in `zaelar-modules.md §Architect`): the machine's shared MeshKore daemon, driven by
voice through silent `[[architect.ask:<project>]]` / `[[architect.new]]` tags. Where the widget agent is atomic
and context-free, an Architect project's **architect-master** is long-lived and conversational — it plans, keeps
a roadmap, dispatches worker agents, and its output can stay in its own repo or be adopted back (e.g. as a
widget). Both providers share the same async feedback loop: fire-and-forget from the brain's point of view, the
result is a task matter recorded on its row and said once by the out-of-turn mouth (`nucleo/events/task_event.told` →
`nucleo/pulse/notices.notify`), so the brain reports real outcomes, never assumed ones. Architect tags are operator-only (the cluster bridge
allow-list never admits them) and the daemon token lives in `.env`.

Beyond its own compute, zaelar orchestrates **external services**: the live agents of the MeshKore network, external
MCP servers and third-party APIs give it access to bookings and thousands of external services, each reached
through the same consent and trust rules as everything else the brain does.

## 5b. Web search — a SHARED, model-agnostic capability

Search is a service (`search/`, one door `search.find()`), so the engine does not rely on a model having native
search. **Who decides to search is the model, by function-calling**: the conversation's `web_search` read calls
`search.find` with the model's proposal and no judge (`nucleo/conversation_host/tools_read.py`), and the model shapes
the result into his answer in the same run. Three modalities stay distinct:

1. **Direct datum** (`web_search`) — a result, the weather, a price: answered in the same run, no card, no browser.
2. **Navigating a site or marketplace** — not a search: a Brain Worker task with the browser (`widgets/navegador/`).
3. **Deep research / a report** — a Brain Worker task, reaching the same service through its bridge.

Providers, their order, the health probe and the HTTP face: `.meshkore/docs/modules/zaelar-search.md`.

## 5d. Music — a provider-agnostic capability

Playing music by voice is a first-class capability behind an agnostic seam, so a music widget (a SEPARATE
piece) can drive **any** streaming connector:

- **The seam** (`connectors/music/`): `base.py` = the `MusicProvider` contract + `Track`/`NowPlaying`/`MusicResult`;
  `registry.py` = a lazy registry (`active()` picks the first connected, preferring the richer provider);
  `__init__.py` = the facade `control(action, query, …)` the music widget's actions call.
- **Spotify** (`connectors/spotify/`): Web API client (search + `/me/player/*` with NO_ACTIVE_DEVICE recovery) +
  OAuth 2.0 Authorization Code + PKCE (`auth.py`; client_id via the credential store, tokens in
  `.meshkore/credentials/spotify.json`; one-click connect when `SPOTIFY_DEFAULT_CLIENT_ID` is set — a PKCE client_id
  is not a secret). Playback control needs **Premium + an active device**. OAuth callback served by `/api/spotify/*`.
- **YouTube-audio** (`connectors/music/youtube_audio.py`): the FREE, no-login fallback — resolves a song to a
  `videoId` (YouTube Data API if `YOUTUBE_API_KEY`, else a stdlib scrape) and plays **only its audio, hidden, inside
  the `musica` widget**. Always available, so "pon música" always plays something. This is NOT the `youtube` video
  widget — music vs video, kept separate.

For the conversation manager, music and video are widgets like any other: their play, pause and load are their
cards' own declared actions, reached by the one widget act (`nucleo/conversation_host/acts_widget.py`).

## 5e. Brain rules, user rules, and the auto-generation path

A user-invented use case becomes a **widget + its declared actions + his rules**, generated on demand (the widget
generator, §5, writes code, storage, declared actions and usage) — never a hardcoded tool per case.

- **Brain rules** = what every agent is born with: the manager's prefix (`nucleo/conversation_host/prefix.py`), the
  per-act «when yes/no» in the declared descriptions (`declared.json`, §8), the genome
  (`nucleo/genesis.json` + `i18n/genesis/<lang>/`) and the deterministic guards (`danger.py`, the memory precision
  gates). Versioned with the code; never edited by use.
- **User rules** = his standing rules and preferences, rows of ONE scoped table (`rules/`, `zaelar-rules.md`), born
  empty, written by the model's `set_rule` (shaped once when written) and read by the doors and the prefix.

**Native act vs widget action:** a capability earns a declared act of its own (§8) only if every user wants it from
day 0 AND the model must tell it apart from another act, or it crosses subsystems. Everything else is a widget and its
manifest-declared actions, reached by `widget_action`. **Extension point:** networked agents may share artifacts only
(widgets, never rules, state, memory or credentials), with consented peers, imported as `trust=untrusted` through the
generator's validation gate.

## 5g. «Homeostasis» — the autonomic / health-supervisor layer

zaelar emulates a human at **TWO levels, only one of which "thinks":**

- **Mind = the conversation manager** (`conversation/`, `nucleo/conversation_host/`) and the Brain Workers it hands
  tasks to — use models (§6).
- **Autonomic = Homeostasis** (`nucleo/pulse/homeostasis.py`) — the autonomic nervous system: keeps the **MACHINE**
  healthy, **NO model, fully deterministic**. It thinks about nothing; it watches vitals and heals.

Homeostasis lives **BESIDE the brain, never inside it** — it is off the voice loop, started in the server lifespan
with `start(app)` / `stop()` exactly like the other supervisors (messaging, widgets), and it is **fail-open** (its
own failure can never touch voice/chat). It exists because a long-running embedded LiveKit worker can degrade over
hours of uptime, and without a supervisor only a manual restart would recover it.

**Binary rule.** Each watched resource has exactly **two states — healthy or degraded**; degraded → heal. No
gradations, no scoring, no model in the loop. **THREE checks:**

1. **LiveKit engine** — Homeostasis detects degradation **IN-PROCESS** via a `logging.Handler` attached to the
   `livekit` logger, watching for the markers `wait_pc_connection timed out` / `entrypoint did not exit`. When it
   is **SAFE to act** (voice OFF **and** the channel idle ≥120s) it **RECYCLES the embedded worker** — `aclose()` +
   `make_server()` + a fresh task, **no process restart** — with a cooldown between recycles. When it is NOT safe,
   it **ALERTS the operator once** and touches nothing (never yanks a live voice turn out from under the operator).
2. **LOGS** — rotates `timeline-latest.jsonl` / `meshkore.jsonl` by **rename** when either exceeds a size cap (both
   files are opened `"a"` on every write, so the next append recreates the file — no fd juggling), and prunes old
   archives.
3. **CAPSULES** — evicts concluded + old per-peer capsules and caps the total (the `sys_kv` `capsule:*` rows, via
   the facade `memory.kv_keys(prefix)` / `memory.kv_del(key)`).

**Invariants.** Off the voice loop; deterministic (no model, ever); fail-open; heals the machine ONLY when safe
(never interrupts a live voice turn); one recycle per cooldown. **Kill-switch:** env `ZAELAR_HOMEOSTASIS`.
**Observability:** it emits observer events of kind `homeostasis` (labels: `start` / `degraded` / `recycle` /
`rotate` / `evict` / `alert`) — see `zaelar-observability.md`. **Tests:**
`tests/infrastructure/unit/core/test_homeostasis.py` (deterministic; domain 9 of the test map).

## 5h. The request and the task: end state, row, circuit, verdict

A request that ACTS has an end state, a row, a judge and a verdict, each owned once. A request that needs WORK becomes a
**task**: the same row, one Brain Worker per request, resumable by id. Canonical lines: `criteria.md` CRIT-E9, CRIT-E27
and §4b (CRIT-T1…T11).

**The eight invariants** (V2-852; every fix restores one for ANY request, never the case): **I1** one identity per
task — every notice, stop, card owner, spec and sub-step is keyed by the row id and named by its title; **I2** the end
state is the request's, declared at checkpoint 1 and recorded as the row's `done_when` — a card's presence is evidence
for `verify`, never the end state; **I3** one writer of an ending (`circuit.settle`) and three causes only — the end
state met, his stop, a hard failure with its reason; no clock ends a task; **I4** the mouth speaks the row, never the
model's account of its acts (out of turn: `pulse/notices.notify`, one keyed door, a question reaches him once by its
ask identity); **I5** what leaves the machine passes the leave door (consent + outbound scan + taint) and reading,
filtering or navigating never asks; **I6** attention — his typed text never opens the voice, a cut turn is dropped;
**I7** the screen paints the record — one card per task, every line whole, in arrival order; **I8** health and
observability — what is counted is listed, a peer's chatter is not a task, a reconnect is not an error.

1. **End state** — `nucleo/circuit/spec.py`. The request is born knowing what «done» means. An inline widget action
   carries it in its manifest (`actions.<a>.done_when`, a template over the payload); an escalation carries the
   `done_when` the model wrote in the escalate call (or that the playbook declares, e.g. the send's echo for an
   answered message), or is asked for it once. Ledger: RAM for 30 minutes, plus the `spec` artefact of the task row.
2. **Row** — `nucleo/circuit/ledger.py` over `memory/tasks_store.py`; born through `nucleo/request/model.py`. Every
   request that acts is ONE row of `tasks` (inline ones too, `kind=inline`). The row is the task's state, the worker
   session a cache: `session_id` + `cwd`, `waiting_for` (`user_answer | worker | send_echo | time | event:<topic>`),
   `waiting_since`, `deadline`, `ask_id` + `ask`, `playbook`, the turn's trace, and artefact slots (`ask`, `acts`,
   `taint`, files). A task that waits is `state=waiting`; a restart keeps it waiting (`nucleo/pulse/rehydrate.py`) and
   re-shows its open question. The conversation's model answers «how is it going?» from the row (its OPEN/TASKS block) without waking the worker.
3. **Circuit** — `nucleo/circuit/__init__.py`. The pulse re-reads every open spec (at most every 5 s); a worker's
   ending is judged here, not by its own word — the worker asks `verify` through the bridge and gets the verdict; the
   retry bound is the operator's (genesis `circuit.retries`). **`circuit.settle` is the only writer of
   `done | failed | cancelled`** for every row, and says the move once (`task_state` event, writer named). A stream's
   row is not ended by one item: it rests (`nucleo/events/stream.rests`).
4. **Verdict** — `nucleo/circuit/verdict.py`, one of `met · unmet · unverifiable · undeclared · cannot` (endings) or
   `started · asked · skipped` (non-endings). The mouth says the verdict: «done» only over `met`. **Unreadable is never
   failure**: `unverifiable` is said as such and never opens a retry.

**Asking him (one asker).** A worker's question (bridge `ask`), a door's consent ASK on an inline act
(`nucleo/request/inline_ask.py`, `held`) go
through `nucleo/circuit/asker.py`: the row waits for `user_answer` with an `ask_id`, the retained act is the row's
`ask` artefact, and `worker.ask` becomes one observer `ask` event — the question on the chat wall and under its task in
the processes panel, with a way to answer. A screen answer carries its `ask_id` (`POST /api/tasks/{id}/answer`). His
spoken words are never routed before the model: the switchboard's board (`nucleo/switchboard/board.open_processes`:
every live worker session and every row waiting on his answer) is the model's numbered OPEN block, and his words reach
process N only by the model's `task_say(#n)` (`switchboard/act.deliver`, as he said them and unread). The model only
points and acknowledges: what a question held is decided at its answer door alone (`nucleo/cli/worker_api_answer.py`:
the screen's pick, or a reply that IS one of its two declared answers while it is the last question he was told and
its row is inside its deadline); any other words resume the worker that asked, which reads them — and on a one-step act of ours, which has no worker, they close its question as not confirmed and the act goes back to the model in the receipt (`consent_ask.unconfirmed`). A question holds only the act it was asked for, and a question the pulse relays by
voice is marked `said` on its durable entry. The worker's process ENDS after asking; the answer resumes THAT session by
id in its stored cwd, re-briefed from the row (`nucleo/cli/worker_api_resume.py`). An answer about an act that leaves
and needs composing hands the row to one Brain Worker with the `message` playbook (`nucleo/request/answered_task.py`).
A `user_answer` wait ends at his rule (`answer_wait_days`, default 7; ten minutes for the question of a messaging act,
read over the path of the act it holds) through `settle(cancelled)` with one line. A
CLARIFICATION (a fact or a choice the work needs) is dialogue, never a card, and ends with its conversation
(`nucleo/request/clarify_end.py`): unanswered past `clarify_wait_minutes` (default 30) the pulse
closes it — one `ask_closed` event, nothing said, never asked again.

**The playbook.** A worker's brief (`nucleo/workers/prompts/build.py`) is a stable prefix in the session's language —
the shell's rules, the method's nine checkpoints (understand · record · resolve the facts · choose channel and UI ·
compose · confirm · act · verify · report; `prompts/playbook.py`), the playbook catalogue (`errand | message |
document | lista`, each with its own end state), one headline per family of the bridge catalogue
(`prompts/catalog.py`) — then what changes per task (his rules as data, memory, the request). **The worker chooses
its playbook**; the engine's reading of the facts it already has (the surface, the mandate, the request's shape,
never its words) is only the suggestion, and the conversation never picks one. Checkpoint 1 closes with `report playbook <name>`
and a readable `report goal` (the row's `playbook` and `done_when`); the harness holds it — an act that leaves the
machine is refused until it is closed, and a `message` needs its declared end state first (`playbook.checkpoint_one`,
read by `nucleo/workers/exit_gate.py`; CRIT-T2a). A family's full set comes on request (`bridge catalog <family>`).

**The internal API (the worker's hands).** The worker reaches the agent only through the bridge (`nucleo/cli/bridge.py`
→ `/api/worker/act`, `nucleo/cli/worker_api*.py`, per-task token): `ask`/`wait`, `say`, `decide`, `act` (`use_tool`,
`read_widget`/`show_widget`/`close_widget`, `widget_data` — a leaving act crosses the exit door
(`nucleo/workers/exit_gate.py`), where his yes is read for its own `ask_id` —, `spawn`, `schedule`, `not_mine`, `mesh_serve`, `rules`/`propose_rule`, task files `file_put`/`files`, `verify`), plus the CLIs
`cli/widget.py`, `cli/mem.py`, `cli/nav.py`, `cli/report.py`, `cli/mesh.py`. Policy (ALLOW/CONFIRM/DENY) is evaluated
at the door, every act records its artefact on the row and emits one `worker_act` event (`nucleo/workers/task_files.py`).
**Taint:** an untrusted read (web, a page, inbound mail or message, a network agent's answer) marks THAT session
(`nucleo/untrusted.py` per session, `nucleo/workers/taint.py`); every exit that leaves the machine is then asked unless
the rules' mandate covers it, and his yes clears it. The taint reads WHAT leaves: a request the outbound scan finds
nothing of his in (a bare provider query, a click that sends no form) is not an exit that carries him, so a search
keeps searching after reading the web; a request carrying his data waits for his yes (CRIT-T5).

**Events.** What arrives without a turn — an inbound message (`connector.msg`), a mail (`mail.in`), a due job
(`cron.due`), a worker that ended or asked — is a request with its origin (`nucleo/events/`), drained by the pulse's
pump and routed by its own door, `route` (`nucleo/events/route.py`), and enters the conversation manager as an event
(`nucleo/conversation_host/events_in.py`): a row waiting
for it (or its claimant, an errand bound to that conversation) resumes; a rule subscribed to it — an `on_event` row read
once from his spoken rule (`rules/subscriptions.py`), matched on the event's declared fields — hands it to the stream
worker (`nucleo/events/stream.py`: one `mode=recurring` row per stream, one item at a time, held while the agent is
stopped, under the rule's mandate); else the source's own handling stands. The stream task is the worker SESSION
(CRIT-T12: one always-on session per stream resumed by id per item, budget per event, recycled after a bounded number of
items), under what the rules GRANT, never by his words.

## 5h-bis. Acts that reach the real world — one consent door, one pending row, one surface

Every act that leaves the machine or commits him (a message by any channel, an invitation, a booking, a payment) is
decided by ONE rule, `nucleo/consent.decide`: a missing fact → ask for it; a doubt → ask which; his standing class
rule (`never | ask | allow`, genesis defaults, overridden by what he says — rows of the rules table, `rules/`); the
radius rail; then the class. What an act IS comes from declared data: the manifest's `sensitivity` / `confirm`, its
`consent_class`, and the widget's `consent_scope` hook, which may REFINE the class — a send's class carries its
channel (`messaging.send_new@email`), and `class_policy` falls back to the bare class, so a rule he gives for one
channel governs that channel only. Where judgement is needed the verdict decides (the turn brief's
`screen_action` at `consent.intent_act_at`), never a verb.

**One vocabulary of events** (`nucleo/events/vocabulary.py`, V2-857 phase 1). A class is an EVENT TYPE
`<family>.<act>`, declared once with its direction (`in` — arrives, a rule may subscribe; `out` — leaves, the consent
door decides; `task` — the engine's own); an instance adds its channel (`@<channel>`, scope `<family>/<channel>/<act>`)
and its subject — the person the act is about, the `subject:` rung of the rules cascade (phase 2: «WhatsApp
without asking, except to Raquel» is two rows, and every door that resolves the person reads hers). The other
tables are READ off it: the topics a rule subscribes to (`rules.subscriptions.TOPICS`), the
scopes a rule may name (`rules.vocabulary.classes` — before it, a class with no genesis row such as `errand.mesh_serve`
had no scope and his sentence about it fell to `global`), the grants a mandate holds (`GRANTS`, the mandate's `MAY`),
the level a leaving class asks at when the caller measured none (`decide_act`), and the effect a manifest action
carries by its class (`widgets.effects`: a `messaging.send_new` action leaves without repeating `external.send`).
Every `decide_act` is one `consent` event on the timeline (type, channel, verdict, level and where it came from, the
winning reason, whether his yes was the grant). A worker's act that leaves crosses ONE door, `nucleo/workers/exit_gate.leave`
(phase 5): the acts that leave are declared once (`EXITS`), the bridge asks nothing by name, and each exit records its
event type, subject, channel and verdict as a `task` event. Inside the `widget_data` door the act on a card that
leaves is asked ONE confirmation (V2-931), and the exit's event still records each DECLARED slot's source: the card's manifest declares an
action's `slots` (`{"recipient": {"key": "contact", "from": "his_words"}, "channel": {"key": "channel", "from":
"reading"}, …}`), each naming a rule of one closed table — `his_words` (a swapped recipient goes back to his word),
`reading` (the task's carried reading names it), `held` (his sure order over the row he saw is the yes), `card`,
`composed` — and the exit's event records each slot's source (`his` · `reading` · `held` · `card` · `agent` ·
`stranger` · `none`). A call through `rows.*` fills the card's own row: its slots are the card's. An undeclared card
gets the defaults its payload declaration implies (`contact`, `channel`). The card's licence and the session taint stay beside it. `nucleo/consequence.DOORS` is deliberately NOT derived from it: those
are the turn's dry-run funnels (speech, memory, the worker's own doors), wider than the world.

**His order is the yes over a row he has seen.** A widget whose act delivers a row held for his word declares
`held_row(action, payload)` (the mail card: a draft that has been in front of him across a turn of his). With the
verdict sure of that very act, `decide(his_yes=True)` clears the class rail and the leave gate takes the row's
recipient as his (`nucleo/acts/message.py`, read by both channels and by `message.asked_if_leaving`).

**A pending act is a row; asking happens once.** A send for later is a scheduled order with `not_before` in the
card's outbound queue, visible and cancellable until it leaves. **An irreversible act of a card (`confirm:true`, or
the one rule's ASK_CONSENT) waits for his yes ON ITS ROW** (V2-857 phase 3): the request's inline row waits through
the one asker (`nucleo/request/consent_ask.ask_consent` → `inline_ask.held` → `circuit/asker`) with its `ask_id`, the act retained on the
row and the two answers DECLARED as candidates (`answer_yes` · `answer_no` of the language) — a reply that IS one of them decides
(`consent_ask.declared_answer`), the screen shows them as the question's buttons
(`TaskAsk`), the card's own button (`POST /widgets/{id}/confirm` → `widgets/confirm_answer.py`) answers that same question, and the yes re-runs
the act through its own door once (`inline_ask.rerun`, `take`). Nothing waits in this process's memory and no word
list or model reads the yes. Since V2-878 §4 every gate question waits on a row (a card's delete or restore,
a cluster connect or held send, a parked offer, a scheduled notice that asks), built by ONE entry
(`consent_ask.ask_consent`, V2-950 P1); `dispatch/confirm.py` keeps only an index of its rows, the model points his words at one by its number (never the
most recent), and only the screen's pick or a reply that IS one of the row's declared answers decides
(`consent_ask.declared_answer`) — the yes/no word tables, the hot-path judge and every reader of his yes are gone.

**Acts outside a widget's data-op use the same door** — `consent.decide_act(class, channel=…, his_yes=…)`, which
builds the key (`<class>@<channel>`) and calls `decide`. His rules are rows of the rules table read by a cascade
over the request's path (`zaelar-rules.md`): a rule written for one channel is a row at that channel's scope and
reaches no other; one that names no channel moves the global `ask_at`. An act that leaves and runs FAST by its
manifest (`send_to`) still reads his `ask`/`never` rule for its class and channel.

**The audit of the doors that decided on their own** (V2-805):

| Door | Decision | Why |
|---|---|---|
| Errand reply (`nucleo/errands/watch.py` → the errand's task resumed as a worker task) | **Kept as a consequence bound, and routed inside it** | The mandate (`may: message`, `channels`) rides on the worker session (`rec.mandate`); its exit door reads it (`exit_gate.under_mandate` → `mandate.covers`) and his «ask»/«never» for that channel still stops it. |
| Cluster message (`connectors/meshkore/bridge/` → `send_gate.py`) | **Routed** | Each `cluster.send` is `messaging.send_new@meshkore`, with connecting (his yes) as `his_yes`. Asked → one question on its row under the Clusters id (`consent_ask.ask_consent`), op with `effects: external.send`; refused → not sent, said. A confirmed row is dispatched with `confirmed`, read by `send_gate.confirmed_tag` from both the voice/chat resolver and the Clusters tab's button. |
| Worker's browser act (`widgets/navegador/click_gate.py`) | **Read from the page's facts, decided by the one rule** | Before every act that can activate something (click · key · choice · typing into an element) the browser returns the FACTS of the element — label, form, method, target, field names, page — and `read` asks the decision model (`jev.decide`) what the act is among the vocabulary's types (`web.commit` · `payment.authorize`, both `ask` in genesis) and «a step»: only a proven step runs, an unsure reading is the stricter commit, a plain link is not read. Its driver may declare the type up front (`--commits`). `decide_act` then decides: `allow` runs, `never` refuses; when the rule asks, a sentence of his on the task's row that the call cites (`--confirmed-by`, `exit_risk.his_own_words`) is his yes, else the act goes back to the worker at once — it asks him through its own bridge, ends its turn and is resumed with his answer. A type at or above `ask_at` (money) takes only his LAST answer on the row (`exit_risk.last_answer`) — whole, a plain yes, never his go-ahead to start, spent once; a try that does not cite it while it stands is told to repeat citing it, and nothing moves (whether the worker asked before or after trying is the same). With the decision model absent the door fails closed: every act that is not a step by structure is a commit. The browser never waits for him nor speaks to him (the word tables, the in-call wait and the parked-step readers were deleted 2026-12-03). Since V2-857 phase 4 the errand's birth class is the brief's verdict alone (`errand.class_of`); only a critical class asks at birth, and a send is decided once, at its exit. |
| Agenda invitation (`widgets/agenda/invite.py`) | **Kept — a follow-up, not a second gate** | The door decides `invite` once (`consent_scope` → `calendar.invite_agreed` / `invite_new_party`); `run` publishes what was decided and only refuses on a missing fact or a doubt. |
| Spoken rules (`rules/shape.py`, V2-806) | **Fixed** | Understood once when written, validated against declared scopes; removed by id. |

Canonical lines: `criteria.md` CRIT-C1, CRIT-C5, CRIT-C9.

## 5h-ter. Who he means — contacts, by sound, as structured memory

Every outbound door asks ONE resolver who a name is (`widgets/directory.py`, CRIT-M12): one ranking of match strength
(his word for the person · exact name/number/address · every word · a word of a compound name · the same sound —
`directory.sound`, a Latin-letter normaliser, never a table of names — and last a near spelling) times closeness (a
recent conversation first, then the native groups the card's manifest declares in order — favorites, family,
friends, colleagues — then the rest; an unclassified contact, with no way to be reached, is never a send target). A
name in quotes is literal. The act filters before ranking (reachable on the channel asked); the best is used alone
only past the declared `clear_margin`, else one question with the closest three, and his pick is kept on that person.

- **Entities and groups** (`widgets/contactos/model.py`, `groups.py`): a record is a person, company or agent
  (place and group kept); a person or company may link agents (agent id + cluster). Groups are rows with an id —
  natives and his own; membership is the contact's label (favorites: the `favorite` field); a group can be messaged
  from the card and mirrored to a WhatsApp group from its members' ids (`widgets/mensajeria/actions/groups.py`).
- **Aliases** are allowed on the card, never required; a word that names a person is the person's (`set_alias`,
  source his/learned) and is refused as a card alias (`widgets/aliases.py`, one owner per word).
- **Memory** (`nucleo/memory_agent/contacts.py`): each managed record is one structured pill in its own lane;
  `who(description)` returns contact ids with evidence; a fact about one person writes her relation and learned
  name once. **REM** (`memory/rem/contacts.py`) links one person's records that share an identifier and agree on the
  name — link, never delete; the rest are proposals.
- **Sends** go by the channel the contact really has (a chat id before a raw phone); a send that did not leave says
  its real cause, and a link failure is retried once when the bridge reconnects (`connectors/whatsapp/`).

## 5i. The conversation manager — one path, the doors in order

Every line, voice or typed, goes to ONE conversation manager per account (`conversation/`, hosted by
`nucleo/conversation_host/`; the only path since INI-078). The voice runs in its own process (`voice/child_process.py`,
`voice/engine/pipeline/child.py`, `child_session.py`, `remote_brain.py`) and hands his finished words to the body
(`server/voice_child_api.py` ↔ `voice/remote_session.py`); a typed line enters through `nucleo/cli/turn.py` (HTTP face
`nucleo/cli/api.py`, `POST /api/flash/say`). Both reach the manager through one funnel (`conversation_host/entry.py`):

1. **Ear** (`conversation/ear/`) — closes his intervention on the provider's end of turn and full coverage; the host's
   guards (closed microphone, our own line heard back, another voice, the attention mode) are asked at every close
   (`conversation_host/guards.py`). Nothing acts before the model but the verbatim shortcut (`conversation_host/shortcut.py`: his whole utterance, verbatim a row of `i18n/genesis/<code>/shortcut.json`, is the same declared call the model would make); every act goes through the gateway.
2. **Inbox, ledger, manager** (`conversation/inbox/`, `conversation/ledger/`, `conversation/manager/`) — one order for
   everything that arrives, one ledger for every request and the reservation of every effect, one run at a time.
3. **Composer** — the prompt is composed once per run (`conversation_host/prefix.py`, `memory_read.py`): who is who,
   the language, the reads and acts that exist, what is open first, the state within its budget.
4. **The model** — ONE fast non-reasoning model per run, chosen per invocation from the routing in `config/v2.py`
   (`conversation_host/model.py`); every answer is an order (`reply`, `no_reply`, the stops) beside the declared reads
   and acts.
5. **Gateway and acts** (`conversation/gateway/`) — the only door out: an act it reserves reaches the engine's
   existing door (`conversation_host/acts*.py`, declared in `conversation_host/declared.json`) — the canvas
   (`nucleo/acts/canvas.py`), a widget's declared action, his tasks (`acts_tasks.py` → the errand door and
   `nucleo/dispatch/`) — a message too, a worker's task like any act that leaves. A task is opened only by the model's call,
   never by his words (CRIT-C16).
6. **Mouth and record** (`conversation/mouth/`, `conversation_host/mouth.py`, `voice_mouth.py`) — what our voice says
   and what he actually heard; the manager files the pair to memory (`conversation/manager/record.py`).

Out of a run, what the engine owes him lives in ONE ledger, `nucleo/pulse/notices.notify` (task id or notice key;
voice if he is there, else screen/push, owed if away); while the manager holds the voice it claims the line and says
it itself (`nucleo/pulse/notice_claim.py`). Detail: `.meshkore/docs/modules/zaelar-conversation.md`.

**The rule for adding a door:** a door that reads the operator's words exists only until a verdict that already
answers the same question exists; then the door is retired, not kept as a second opinion (CRIT-K1, CRIT-K2).

## 6. The brain seams (model routing, why they matter)

The brain (`nucleo/`) is zaelar's own, but its MODELS are pluggable behind a thin contract — nothing model-specific
is woven through voice/widgets/frontend:
- **Conversation model** = the conversation manager's fast model (`conversation_host/model.py`), chosen **per invocation** from `config/v2.py` `fast` section
  (`FAST_PROVIDER`/`FAST_MODEL`/`FAST_BASE_URL`/`FAST_API_KEY`): a local Ollama model or a cloud model. The api-key is
  resolved **by endpoint** in `nucleo/energy/keys.py` (x.ai→`XAI_API_KEY`,
  groq.com→`GROQ_API_KEY`, gemini→`GEMINI_API_KEY`, deepseek.com→`DEEPSEEK_API_KEY`, …), so switching provider only
  needs the matching key in the credential store — that single resolver is shared by every LLM-calling module in
  `nucleo/`, not reimplemented per caller. **The default is the model table's `voice_brain` row**
  (`config/models.default.json`, a non-reasoning model on a direct endpoint). NEVER a reasoning model, NEVER local on the voice path (a
  local model under GPU contention is far too slow for a voice turn).
  - **Automatic latency relay:** `nucleo/llm/provider_chain.py` watches the primary's TTFT; two slow turns in a
    row relay to the next provider in the chain. Prefer DIRECT provider endpoints over brokers: a direct endpoint
    honours the "don't reason" flag that a broker may silently ignore, which is what keeps TTFT low. A relay is
    capped (turn budget + short cooldown) and reverts to the primary on its own. **Self-host ships with NO relay
    by default** — an empty chain, so a self-hoster never gets silently switched to a provider they didn't choose;
    opt in via `fast.providers`.
- **Worker tier** = the async agent tier, configured in `config/v2.py`
  `code_agent` section (`CODE_AGENT_*`, Claude Code / Codex behind the `CodeAgent` interface in `nucleo/agentes/`).
  **There is no separate reasoning brain** — a request the model opens with `start_task` becomes a task: one row and
  ONE headless worker session per request that drives it, resumable by id (§5h). The conversation manager keeps the
  conversation and the contact with him about every task; the worker never speaks on its own channel nor closes its
  task. See the **canonical tool catalog in §8**.
- `active_brain()` (`config/v2.py`, env-first `BRAIN`, default `nucleo`) selects the brain; `BRAIN=direct`/`local`
  are plain-model baselines.
Everything else — the canvas door (§2), the widget contract (§3), the circuit (§4), and the compute layer (§5)
— is brain-agnostic and stays.

**Hard constraint on the conversation (voice) model: it MUST be non-reasoning.** A reasoning model on the real-time
path adds seconds of thinking latency before the first token and may not close its turn in time, leaving zaelar
silent. A non-reasoner answers in ~1s. Reasoning belongs OFF the critical path — that is exactly what the worker
tier does in the background. Model routing changes apply on the next voice reconnect (`config/v2.py` is read after
`config.settings.load_into_env()`).

## 7. Files map (the pieces)  ·  (see zaelar-modules.md for the full layout)

> **The canonical map of the pieces is `zaelar-architecture-map.json`** (this folder): every piece with its zone, its
> real paths and the event kinds it emits; the external providers with their EXACT model ids; the flows between
> pieces; and the root packages deliberately not drawn, each with its reason. It is measured on the code and held to
> it by `tests/infrastructure/unit/test_the_architecture_map_matches_the_code.py` (node 2.1371): a path that stops
> existing, a model id the model table calls but no box shows, or a root package nobody accounts for turns it red.
> The other representations (the web's Technology pages, the session player, the piece each event comes from) align
> to THAT file — the prose below is orientation, and where it disagrees the map and the code win.
>
> Its optional fields are named in the file's own `_schema`: a piece or zone that is `retiring` (still running, being
> replaced), a flow's `dir` (`a>b`, `b>a`, `both`), the `planned` pieces (decided, not built: no paths, never a flow) and
> the `views` — named diagrams over the same ids (a frame, what is inside it, aggregate boxes outside it drawn without
> detail, and directed edges). `views.flashbrain` is the conversation manager drawn as a flowchart of where traffic
> enters and leaves it. The same test holds all of it to the map.

- Voice core: `voice/engine/` (LiveKit AgentSession, providers), `voice/tag_protocol.py`, `voice/observer.py`, `server/` (entry: `server/__main__.py`, `python -m server`).
- Brain: `conversation/` (the conversation & turn manager: ear, inbox, ledger, composer, gateway, mouth, manager) hosted by `nucleo/conversation_host/` (`entry.py` = the one funnel, `prefix.py`/`memory_read.py` = the prompt, `acts*.py` + `declared.json` = the acts and their doors, `mouth.py`/`voice_mouth.py` = the mouth) + `nucleo/switchboard/` (one board for what is open) + `nucleo/acts/` (the acts' doors) + `nucleo/circuit/` (spec, ledger, settle, asker) + `nucleo/request/` (a request's birth, its questions, its ending) + `nucleo/events/` (events, `route.py` = their router, the stream worker) + `search/` (shared web search as a service, §5b) + `nucleo/dispatch/`/`nucleo/workers/`/`nucleo/agentes/` (Brain Workers; web search via native `WebSearch`/`WebFetch`) + `nucleo/cli/` (the worker's bridge) + `nucleo/pulse/loop.py`/`nucleo/pulse/scheduler.py`/`nucleo/pulse/cron_api.py`/`nucleo/pulse/sparks.py`/`nucleo/pulse/notices.py` (the out-of-turn mouth); the voice process (`voice/child_process.py`, `voice/engine/pipeline/child.py`, `child_session.py`, `remote_brain.py`) ↔ the body (`server/voice_child_api.py` ↔ `voice/remote_session.py`); the typed line `nucleo/cli/turn.py` (`POST /api/flash/say`). Memory: `memory/` (SQLite). Bus: `bus/`.
- Widget circuit: `widgets/{runtime,server_api,brief,generator}.py`, `widgets/<id>/` (data.py + widget.js), `frontend/app/widgets/desktop.js`.
- Music (§5d): `connectors/music/` (agnostic seam) + `connectors/spotify/` (Web API + OAuth PKCE) + `connectors/music/youtube_audio.py` (free fallback) + `widgets/musica/` (surface) + `server/spotify_api.py` (`/api/spotify/*` + `/api/music/state`).
- Front: `frontend/` — ES-module app (`app/core` reactive store, `app/services` WebRTC/audio/VAD/STT/SSE engine, `app/components`, SSE + voice-command fast-path). `index.html` is a thin bootstrap. Solid-migration-ready.
- Autonomic health (§5g): `nucleo/pulse/homeostasis.py` (the health supervisor — LiveKit engine recycle + log rotation + capsule eviction; no model, deterministic; `start(app)`/`stop()` in the lifespan) + `tests/infrastructure/unit/core/test_homeostasis.py`.
- Self-test: `tests/voice/e2e/mic/mic_selftest.py` (headless: injects speech, checks the server pipeline).
- Runtime config: `config/settings.py` (GET/POST `/api/settings`) → `config/settings.json` (⚙ panel: STT/TTS/voice/language); `config/v2.py` = model routing (fast + code_agent) + `active_brain()`. Both gitignored where they persist state.

## 8. The model's tool catalog — CANONICAL

**The model's catalogue is the conversation manager's declared reads and acts** (`nucleo/conversation_host/declared.json`,
`reads` and `acts`): what each is for, its arguments and the door it goes to are declared data, and each act is
carried to the engine's existing door by `nucleo/conversation_host/acts*.py` (reads by `tools_read.py`). The model
decides every run **by function-calling** (§5b): it gets the composed state + that catalogue and gives its orders.
This table is measured against `declared.json` in both directions (node of
`tests/infrastructure/unit/test_the_canonical_tool_catalog_is_canonical.py`): a tool declared without a row, or a row
left after a tool is gone, is red. The «what it does» column is the declared `about`, cut.

| Tool | Kind · door | What it does (declared `about`) | Act / reader |
|---|---|---|---|
| `web_search` | read | the world now: news, prices, weather, sports, places, facts | `tools_read.py` |
| `read_widget` | read | one of his widgets, by id or his name for it: what it holds, its actions and their fields | `tools_read.py` |
| `read_state` | read | his state by topic: connectors, done (just done to his data), browser, screen (every open widget), network (his clusters and friends' agents) | `tools_read.py` |
| `recall` | read | his memory: what he told you before | `tools_read.py` |
| `about_self` | read | yourself: what you are, what you can do, how something of yours works | `tools_read.py` |
| `find_tool` | read | this list of reads | `tools_read.py` |
| `show_widget` | act · canvas:show | open one of his widgets on screen (WIDGETS lists them): by its id, or by the name he used | `canvas.show` |
| `close_widget` | act · canvas:close | close a widget on screen, or put it away (minimize); no widget: the one in front | `canvas.close` |
| `fullscreen_widget` | act · canvas:fullscreen | a widget to full screen (on) or back to its size (off; no widget: the one at full screen) | `canvas.fullscreen` |
| `arrange_canvas` | act · canvas:arrange | tidy the widgets on screen | `canvas.arrange` |
| `show_panel` | act · panel:open | open or close his side panel, which is no widget, on a tab: chat (the conversation), procesos (the work you do for him, in course and done), crons (repeating), programadas (once, later), clusters (his network), conectores … | `panel.open` |
| `widget_action` | act · widget:action | do one of a widget's declared actions — playing included (FRONT or read_widget give them with their fields): the widget by id or his name for it, the action, its payload | `widget.action` |
| `start_task` | act · task:start | start a task of his that takes work outside this conversation (several sites, a booking, a comparison, a document): it runs apart and you are told when it ends; one call per thing he asks: several things asked at once are several … | `errand.open` |
| `reopen_task` | act · task:reopen | bring back a finished task and its result, by what it was about | `errand.reopen` |
| `stop_task` | act · task:stop | stop a task by its #number in OPEN — only when he asks to stop THAT task (hiding or closing a sheet is not stopping it) — or all of them (all) | `errand.stop` |
| `cancel_scheduled` | act · task:unschedule | cancel one of his scheduled jobs by what it is | `schedule.cancel` |
| `sign_in` | act · task:sign_in | open the browser on a site for him to sign in himself; done: true when he says he has | `web.sign_in` |
| `note_for_support` | act · task:note | he leaves a note for the people who build and maintain you, to read later: it is kept as he said it and nothing else is done | `support.note` |
| `rename_yourself` | act · self:rename | he gives you a new name: from now on you answer to it | `self.rename` |
| `set_attention` | act · self:attention | how you listen: smart (you judge), wakeword (only when called by name), ptt (only while he holds the button), always | `self.attention` |
| `set_rule` | act · self:rule | ONLY a standing rule or preference he dictates (how you speak, what to do with a widget, a channel or a person): kept for good; say its line. Never for a fact he asks you to note or remember (who someone is, a name, a date, an address): that is no rule and needs no act, his memory keeps it from his words on its own; just say you have it | `self.rule` |
| `agent_controls` | act · self:controls | your own controls on his screen: mute, unmute, off, voice_male, voice_female, voice_list, voice_settings, language, presence_on, presence_off, presence_settings, camera_on, camera_off, volume_up, volume_down, volume_set (value … | `self.controls` |
| `build_widget` | act · life:build | a widget of his to create, or one of his to change (change: true): its code, not its data; it is built apart | `widget.build` |
| `delete_widget` | act · life:delete | delete one of his widgets for good (closing is close_widget): asks his yes | `widget.delete` |
| `restore_widget` | act · life:restore | bring a widget of his back to its shipped version, or back from deleted: asks his yes | `widget.restore` |
| `widget_alias` | act · life:alias | a name a widget opens by, added or removed (never a person's nickname) | `widget.alias` |
| `show_images` | act · life:images | pictures of something, found and shown on his screen; say its line | `images.show` |
| `connect_cluster` | act · network:connect | join a MeshKore cluster he names, by its exact id (and token when private): asks his yes first; code: true only if HE grants it code | `cluster.connect` |
| `set_cluster_objective` | act · network:objective | the goal of his collaboration with one peer of a cluster, as he says it; empty clears it | `cluster.objective` |
| `a2a_connect` | act · network:a2a_connect | ask to connect with a contact's agent, by the person's name: the other side accepts | `a2a.connect` |
| `a2a_grant` | act · network:a2a_grant | share one of his items with a connected friend's agent, or stop (stop: true): calendar (free/busy), agenda.list, activity.history, activity.live | `a2a.grant` |
| `forget_memory` | act · memory:forget | forget pills of his memory he asks you to forget, by their ids (read them first with recall); undoable | `memory.forget` |
| `correct_memory` | act · memory:correct | correct one pill of his memory he says is wrong, by its id (read it first with recall), with the right text | `memory.correct` |
| `task_say` | act · task:say | his words to an open task, by its #number in OPEN — several numbers, or all for every task that waits on a question; or to one that ended, by the #number OPEN or TIMELINE gives it — only when they are about what that task DOES; you only hand them over … | `errand.answer` |
| `task_priority` | act · task:priority | he says a pending task is urgent (urgent true: it goes first in its line) or no longer is (urgent false), by its #number in OPEN | `errand.priority` |
| `task_move` | act · task:move | he reorders his pending tasks: the task #number goes before another #number, or first, or last | `errand.move` |
| `task_pause` | act · task:pause | he pauses ONE task his words name — by its #number or what it is (it waits for him, nothing of it lost) — or tells a paused one to go on (`go_on`); a bare «stop»/«para», even right after a task was talked about, is never this | `errand.pause` |

> **Brain Workers:** one worker session per task (`nucleo/workers/`, agent-agnostic backend: Claude Code
> stream-json today; the `CodeAgent` interface admits Codex and others that resume by id). Three channels: ↓ inject
> (the switchboard, `nucleo/switchboard` → `dispatch.relay_his_words` → the task's ROW first, `said_mid_task`, then its session's piggyback queue — or, with nothing carrying it, a resume by id that reads them from the row, V2-941 Q4a), ↑ report-to-state (phase auto-derived + `hbnote`), ↑ ask/act with response
> (`hbask`/`hbact` → `/api/worker/act`, policy ALLOW/CONFIRM/DENY, the engine lends its tools e.g.
> `web_search`). The task's ROW is the truth (§5h); `dispatch._SESSIONS` only registers the live processes, and
> the pulse supervises them (stuck/timeout/death → resumed by id once, or said on the row).
>
> **Worker→widget bridge (`hbwidget`):** `nucleo/cli/widget.py` lets a worker `read`/`data`/`show`/`close` a
> canvas widget — the `widget_data` action of `/api/worker/act` applies the data-op via `widgets.brain_action` under
> the SAME canonical FAST/CONFIRM gate the manager's `widget_action` uses (ESCALATE/undeclared → DENY: a worker never escalates a
> data-op nor invents an action; it reads the widget first), provenance stamped `worker:<id>`. This closes the chained
> action loop: after acting in reality the worker REFLECTS the change in the widget (e.g. removes the now-cancelled
> appointment from the agenda) and verifies — `dispatch._METHOD_BLOCK` drives it.

**Canvas acts.** `show_widget`, `close_widget`, `fullscreen_widget` and `arrange_canvas` reach the ONE canvas door
(`nucleo/acts/canvas.apply`), signed with their reservation (`turn:<effect>`); the arbiter judges a show or a close by
that provenance alone and refuses an unknown one. Changing a widget's DATA is never a canvas act — that is
`widget_action`.

**Widget NAMES + ALIASES — resolution with CERTAINTY.** Every piece has a canonical NAME + a list of ALIASES and is
resolved ONLY by them (`runtime.identify`): the `description`/`whenToUse` never opens anything (no "opened because
the topic looked similar"), the word "widget" scopes to user widgets, the SYSTEM SURFACES (chat/config/debug… in
`widgets/system_surfaces.py`, mirrored by the front's `system-surfaces.js`) live in the same namespace but are never
returned as a widget, and with no name/alias match the engine ASKS (it never opens the closest match nor fabricates
a widget). Widget aliases are EDITABLE by voice/text (`widget_alias` + REST `/widgets/{id}/aliases`); system
aliases are FIXED. Unified registry `widgets/registry.py` (`GET /widgets/registry`, projected to
`state.widget_registry` for visibility). Concepts kept apart: WIDGET (catalog, editable aliases) · SYSTEM SURFACE
(native, fixed aliases) · TOOL (this §8) · ACTION/data-op (≡"skill", `manifest.actions`) · EMBEDDING (memory only).
Design: `.meshkore/docs/architecture/zaelar-widget-naming-v2082.md`.

**Description compaction is the norm.** The catalog ships on every turn, so every description is terse: it keeps
only (a) what the tool does, in one clause, and (b) the **boundaries against OUR other tools** plus the hard
routing rules — the only things a model cannot infer (a language model already knows what a music player is).
Example lists, restatements and historical narrative are left out. The Python **comments stay**: they cost no
tokens and hold the why. The saving is mostly input cost on every run.

> **Do NOT split the catalog into two calls.** An index-only first pass followed by a second call carrying the
> chosen tool is much slower end to end: prompt size is worth only a fraction of a turn's latency, while each
> extra round trip costs seconds. Weight and latency are different problems; compaction fixes the first, a second
> round trip makes the second worse.

> **Gating invariant (hard).** A gate reads **STATE, never the words of the turn.** "Is there a live
> worker?", "is the vault created?", "is the messaging connector connected?" are verifiable, language-agnostic
> facts about the system. "Does the sentence contain *recuérdame*?" would be a keyword table deciding routing —
> exactly what this brain rejects. **Who decides intent is the
> model, by function-calling.** A tool that cannot be switched off by state is OFFERED; it is never guessed at.

> **Change rule:** touching the declared reads or acts (`nucleo/conversation_host/declared.json`: add/remove/rename
> one, change its description) MUST update **this §8** (its test measures it), and the public diagram (maintained outside this
> repo) when the change is significant. See `zaelar-docs-sync.md §Tools`.

## 9. Server boot sequence — critical path vs. deferred

Everything in `server/lifespan.py::lifespan` before its `yield` (`start_the_engine` → the boot phases in `server/boot/`) runs **sequentially**, and the app
does not accept **any** HTTP/WS request — including the page load and the voice token endpoint — until `yield` is
reached. Any network I/O awaited there (e.g. a cluster WebSocket handshake to a slow or unreachable host, which can
take tens of seconds) would hold the entire app hostage, and a browser tab left open across a restart would race a
half-up server.

**Rule: the lifespan has exactly TWO kinds of startup work, and they must never mix.**
1. **Critical path (`await`ed, sequential, must be FAST)** — only what the voice and the conversation themselves need to exist:
   the memory queue consumer (`memory.api.start()`, local SQLite, sub-millisecond) and pure in-process wiring with
   zero I/O (`meshkore.init()`, `bridge.start_heartbeat()` — object construction, no network). Nothing that talks
   to a remote endpoint belongs here.
2. **Deferred (`asyncio.create_task(...)`, fire-and-forget, own background task)** — anything that is genuine
   network I/O with unbounded latency: the MeshKore cluster **reconnect** loop, the messaging supervisor's
   WhatsApp/Telegram reconnects (`connectors/messaging/supervisor.py::start()` only schedules its `_loop()` task,
   never awaits a connect inline), widget-generation resume, the voice-model/browser prewarm (`nucleo/llm/prewarm.py`), the LiveKit
   `AgentServer` (`voice/engine/pipeline/agent.py::make_server`), and the **autonomic homeostasis supervisor**
   (`nucleo/pulse/homeostasis.py::start(app)`, §5g — a sibling of the messaging and widgets supervisors:
   `start(app)`/`stop()`, off the voice loop, fail-open, gated by `ZAELAR_HOMEOSTASIS`). A strong ref goes on
   `app.state.<name>_task` so the GC can't drop it (same pattern for all of these). Note that the position of a
   `create_task(...)` call in the function does not matter by itself (it doesn't block either way) — what matters
   is which operations `await` vs. which ones get wrapped in a task.

**Verification method (repeatable):** grep `await ` in the boot phases (`server/boot/*.py`) outside a task they
create — that list is exactly `memapi.start()` and nothing else. The boot log (`.meshkore/logs/run-*.log`) shows `LiveKit voice worker started in
its OWN process` right after `Memoria v2 montada`, **concurrently with**, not after, the MeshKore cluster connects.

**Scales to more connectors:** any connector (a new cluster type, a new messaging platform) that reconnects
saved credentials on boot must follow pattern 2 — wrap its reconnect loop in its own `asyncio.create_task`, never
an inline `await` in the shared lifespan. A single slow connector must never be able to delay every other one, let
alone voice itself.

## 10. Testing control plane — terminal and Observatory

Testing is one platform with two clients, not separate terminal and web systems. `python -m tests` resolves the
catalog, executes the declared action and preserves its exit code; `tests/platform/events.py` writes an append-only
JSONL stream; `tests/platform/server.py` projects that same run at `127.0.0.1:8765`. Therefore Codex/Claude Code can
run headlessly with `--no-open` while the operator watches or later replays exactly the same evidence. The
application under test remains a different process at `127.0.0.1:43917` when a live boundary is required.

```text
tests/<suite>/suite.json + run_testmap.py + catalog_provider
                         │
                         ▼
             schema 2 ordered catalog
                         │
          ┌──────────────┴──────────────┐
          ▼                             ▼
 python -m tests / CI             Observatory UI :8765
          │                             │ launch validated ID
          └──────────────┬──────────────┘
                         ▼
        pytest | headless runner | Playwright | voice runner
                         │
                         ▼
       tests/runs/<run-id>/{run.json,events.jsonl,artifacts/}
```

The server accepts only catalog-owned suite/group/case IDs and rejects a UI handoff while the visible run is still
active. One port represents one run; overlapping test processes are forbidden. Deterministic pass/fail and an LLM
judge score are separate signals. Stateful corpora must declare their causal policy—for example, the six-month
memory timeline uses one isolated DB and replays the complete prefix before an individual step. Operational rules:
`tests/README.md`; diagnosis playbook: `.meshkore/docs/ops/zaelar-testing.md`; machine contract:
`tests/platform/SCHEMA.md`.

**Evidence is complete; the PRESENTATION is summarized.** A journey `interaction.output` can carry the engine's
whole response (tens of KB). Rendering it inline would let one case fill the screen and hide the rest of the run,
and truncating it would lose the proof exactly when it is needed. So:

- **Terminal** — when a case does not pass, `runner._dump_failure()` writes the FULL output (indented, greppable,
  diffable) to `artifacts/journey-<case>-output.json` and prints size + the verdict fields + the path.
- **Dashboard** — payloads over 400 chars render as a summary (verdict fields + char count) with the complete JSON
  in a collapsed `<details>`; the signals column always summarizes (it's a scanner, one line per event).

Nothing is deleted or capped: the raw stays in the DOM, in `events.jsonl` and in the run's artifacts. It just stops
being the first thing you see.
