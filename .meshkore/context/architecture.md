---
title: Architecture
updated: 2026-11-22
status: stable
---

# Architecture — mental model

**Three layers, decoupled** (full model: `docs/architecture/zaelar-architecture.md`):

1. **Voice + canvas** — the ONLY user surface (`:43917`). Mic → STT → brain → TTS, the voice in its own process (`python -m voice.engine`), STT and TTS each behind a relay (titular → OpenAI stand-in, a hung titular bounded in shadow, each metric billed to its producer); widget desktop driven BY VOICE via silent tags over SSE. Every widget REPORTS the state its face shows through one door (`widgets/state.py`) and the conversation reads that report, never its order. `frontend/` is a thin ES-module shell (no build), no business logic. **Presence** (`frontend/app/presence/`, V2-928): the agent's face; with the camera on, «look at me» runs on the device (detectors in a Web Worker, nothing leaves the machine) and the humanity layer answers his gestures (`docs/modules/zaelar-humanity.md`) — zero tokens; the agent knows what its face just did (`nucleo/self/face_recent.py`).
2. **Brain («Colmena» = `nucleo/`)** — decides + acts. **The conversation manager is the interface; the Worker does the work; the agent's memory is the state.**
   - **The conversation & turn manager** (`conversation/`, hosted by `nucleo/conversation_host/`; `docs/modules/zaelar-conversation.md`) is the ONLY path for voice and text: ear, inbox, ledger, composer, gateway, mouth, with ONE fast non-reasoning model per run, chosen per invocation; what that model reads, in what order and how it stays cached is the composer's (`docs/modules/zaelar-prompt-composer.md`). Every act is the model's order through the gateway to an existing door; only a verbatim shortcut (`conversation_host/shortcut.py`) acts before it.
   - **What is open** (`nucleo/switchboard/`): one board (`board.open_processes`) of every running Brain Worker and every row waiting on his answer, read by the model as its numbered OPEN block; his words reach process N only by the model's `task_say(#n)`, and a stop ends its row through the one cancel door (`dispatch.control.cancel_row`). Events (an inbound message or mail, a due job, a worker that ended or asked) are routed by `nucleo/events/route.py` and enter the manager as events (`conversation_host/events_in.py`).
   - **Two paths only.** A widget action declared `"direct": true` (one call that ends in itself, never an act that leaves) is the manager's; everything else — a message, a group act, an invitation, a search outside — is a worker's TASK, named to the manager without fields and opened with his words. Its worker follows the method for an act that leaves (`nucleo/request/send_errand.py`): finds who and what, asks ONCE at the exit door (`nucleo/workers/exit_gate.py`; his yes counts only for the question he heard, by its `ask_id`), acts by the card's own act and ends on the real call's end state — for a message, the connector's receipt (`nucleo/request/send_receipt.py`). The worker lane runs two tasks at once, at most one on a site (`lane_width`, `browser_width`).
   - **The agent knows itself**: a question about what it is or how something of its own is done is answered by `about_self` from one catalogue (`nucleo/self/catalog.json`) plus its live facts (`nucleo/self/snapshot.py`).
   - **A task** = one row of `tasks` + one Brain Worker session per request (Claude Code / Codex), resumable by id, following the **playbook the worker chooses** from its catalogue; checkpoint 1 (playbook + declared end state) is held by the harness before anything leaves. The row is the truth (what it waits for, its open question, its session id); the session is a cache, re-briefed from the row. The worker asks him through the one asker (`nucleo/circuit/asker.py`) and ends; his answer resumes that session. A task is opened only by the model's `start_task`, never by his words; a clarification ends with its conversation.
   - **The circuit** verifies against the task's end state and is the only writer of its ending; an act on a card is done when the app REPORTS it. **One mouth** in a run (the manager's `conversation/mouth/`) and one ledger out of it (`nucleo/pulse/notices`), claimed by the manager while it holds the voice.
   - **The internal API**: the worker's hands are the agent's doors, reached through the bridge (`nucleo/cli/`) with a per-task token; consent lives in each door, and a session that read a stranger's text is tainted — its exits ask.
   - **One vocabulary of events** (`nucleo/events/vocabulary.py`): what arrives and what leaves is an event type `<family>.<act>` declared once (channel and subject on the instance); the topics a rule subscribes to, the consent class and level of a leaving act, the grants of a mandate and the effect a manifest action carries are read off that one table — a new act declares itself there and nothing else is written.
   - **Contacts**: one resolver (`widgets/directory.py`) ranks who a name is by sound and closeness, filtered by the act; contacts are structured memory (`nucleo/memory_agent/contacts.py`), groups are rows with ids, REM links one person's records.
   - The pulse (~1 Hz) + own cron + sparks own proactivity. Drives the canvas through a thin tag contract.
3. **Compute** — one atomic headless agent per widget task: born → builds `widgets/<id>/` → exits. File tools only, scoped, hard timeout, output validated.

**The MeshKore network** (`docs/architecture/zaelar-meshkore-network.md`): live agents found through the Oracle; a declared skill is CALLED by id (`nucleo/mesh_call.py` — one order, one thread, one key; its jobs followed by the pulse under a `remote_job` row).

**Where data lives** (`context/data.md`): the DNA, the language packs and the memory (`zaelar.db`, everything dynamic — the task queue included) are the only content stores, plus `config/` for settings; one home and one writer per datum.

**Ownership**: `memory/` (SQLite `zaelar.db`: vec + FTS5 + graph + forgetting) is the central memory; `bus/` is the in-process event bus; `server/` (FastAPI) is transport + composition root; `config/v2.py` owns model routing. Layers are independent — widgets never touch the voice core. Beside the brain sits a deterministic autonomic homeostasis layer (`nucleo/pulse/homeostasis.py`, no model) for machine health.

**The A2A network** (`docs/architecture/zaelar-a2a-network.md`, V2-866, planned): a third mesh surface — the agent of a
PERSON you know. A store-and-forward mailbox on the server (never a 24 h socket), discovery by mutual email/phone hash
through three triggers (daily · contact saved · the owner asks) where the automatic ones PROPOSE and only his yes sends,
a `contact` trust class (data, never an order), per-contact scopes as rules rows, and one observability row per step
carrying the relationship id `rel` on both machines. Code in `a2a/` only.
