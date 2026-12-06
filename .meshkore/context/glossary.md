---
title: Glossary
updated: 2026-11-22
status: stable
---

# Glossary — one line per term

- **Colmena**: the brain, implemented by `nucleo/` — the conversation manager plus one Brain Worker per task.
- **Conversation manager** (`conversation/`, hosted by `nucleo/conversation_host/`): the ONLY path for voice and text — ear, inbox, ledger, composer, gateway, mouth; one fast non-reasoning model per run, chosen per invocation; every act is the model's order through the gateway (`docs/modules/zaelar-conversation.md`).
- **Switchboard** (`nucleo/switchboard/`): the one board of what is open (running workers, rows waiting on him), read by the model as its numbered OPEN block, and the door (`act.deliver`) of the model's `task_say(#n)`, which hands his words over unread. Nothing routes his words before the model, and nothing reads his yes but the question's answer door. Events are routed by `nucleo/events/route.py`.
- **Send** (`nucleo/request/send_errand.py`, the worker's method for any act that leaves): a worker's task — the worker finds the person and the text, its confirmation at the exit door (`nucleo/workers/exit_gate.py`: his rule, his own words on the task, else one question), answered at its answer door by its declared answer or the screen's pick (anything else goes back to the worker); the final line is the connector's receipt, the order's own row by its `ref` (`nucleo/request/send_receipt.py`).
- **Direct** (`widgets/actions.direct`): a manifest action declared `"direct": true` — one call that ends in itself — is the manager's; every other action is a worker's task.
- **Self catalogue** (`nucleo/self/`): what the agent is and can do, read by `about_self` — one catalogue plus a live snapshot.
- **Event type** (`nucleo/events/vocabulary.py`): `<family>.<act>`, declared once with its direction (in · out · task); an instance adds its channel (`@<channel>`) and its subject. The consent class of a leaving act, a rule's subscription topic, a mandate's grant and a manifest's effect are readings of it.
- **Request**: what the operator asks in one turn. It may need zero, one or several acts; when it is work it becomes a task.
- **Order**: a request whose kind is `order` — he asks the agent to DO something (as opposed to asking, answering or chatting).
- **Act** (`<app>:<action>` + payload, e.g. `musica:next`, `mensajeria:send_to`, `agenda:create`): ONE declared action of an app run through its door — the unit that has an effect. Not the request (which may need several acts) and not the task (a worker's work, with its row). A **leaving act** has an effect outside the machine (a send, a booking) and cannot be undone; the model calls acts as tools, and the consent door (`nucleo/consent.py`) decides whether they run or ask.
- **Clarification** (`nucleo/request/clarify_end.py`): a question for a fact or a choice the work needs; dialogue, never a card, it ends with its conversation (moved on, or expired after `clarify_wait_minutes`) in one `ask_closed` event.
- **Reported state** (`widgets/state.py`, V2-884): what a widget's face shows, reported by the screen through one door — per mounted screen, an order pending until that screen acks its revision, host facts (`by: host`) only the body writes, a `static` face for an app no order moves. The conversation reads the report, never the order; his hand on a player is adopted as his order (`widgets/state_adopt.py`).
- **Relay** (`voice/engine/speech/relay.py`): STT and TTS each run titular → OpenAI stand-in; `voice/engine/speech/relay_bound.py` bounds a titular that hangs (shadow by default); every metric is billed to the provider that produced it.
- **Mesh call** (`nucleo/mesh_call.py`, V2-895): asking a network agent's declared skill by its id — one order, one thread, one engine-made key; its questions reach him through the asker; a job it opens is followed by the pulse (`mesh_jobs`) under a `remote_job` row until its final.
- **Task**: a request that is work. One row, one Brain Worker, one writer of its ending (`circuit.settle`).
- **Task row** (`tasks`, `nucleo/circuit/ledger.py`): the task's state — `state`, `waiting_for`, `waiting_since`, `deadline`, `ask_id`/`ask`, `session_id`, `cwd`, `playbook`, trace, artefacts. The row is the truth; the worker session is a cache.
- **Session id**: the harness's resumable id of a worker session, kept on the row with its cwd; an answer or an event resumes that session by id, re-briefed from the row.
- **Playbook** (`nucleo/workers/prompts/playbook.py`): the worker's method — nine checkpoints (understand, record, resolve the facts, choose channel and UI, compose, confirm, act, verify, report). The WORKER chooses one of `errand`, `message`, `document`, `lista`, `meeting`, `booking` from the catalogue in its brief (the engine only suggests from facts); the conversation never picks one. An errand with a third party inherits the playbook its task recorded — never a reading of its words (V2-859 T562).
- **Genome** (V2-859): what an agent is born with and may pass on — `nucleo/genesis.json` (universal knobs and playbook ids) + `i18n/genesis/<lang>/` (culture: playbook prose, small talk, voice). Three layers decided by WHERE a value lives: **factory** (the genome files, read-only), **learned** (`source='learned'` rows of the playbook routes — the only heritable candidates) and **personal** (rules, config, memory, contacts — never heritable). Every write to the learned or factory layer emits one `gene` event with its before/after.
- **Checkpoint 1**: closed by `report playbook` + a readable `report goal` (the row's `playbook` and `done_when`); the harness (`nucleo/workers/exit_gate.py`) refuses any act that leaves the machine until it is closed.
- **Invariants I1–I8**: one identity per task (the row); the end state is the request's, never a card's presence; one writer of an ending, three causes, no clock; the mouth speaks the row; what leaves passes the leave door; his text never opens the voice; the screen paints the record; health and observability. See `docs/architecture/zaelar-architecture.md` §5h.
- **Directory** (`widgets/directory.py`): who a name is — one ranking of match strength (phonetic by default, literal in quotes) × closeness (recent conversation, then favorites → family → friends → colleagues → the rest); unclassified contacts are never send targets.
- **Record entry** (`nucleo/memory_agent/records.py`, `memory/record_kinds.py`): one memory line per row a piece declares as its `record`, slot `<kind>:<id>`, in its lane `record:<kind>`, no vector, never in his recall.
- **Contact pill** (`widgets/contactos/record.py`, `nucleo/memory_agent/contacts.py`): the contacts card's record entry; `who(description)` returns contact ids with evidence. REM links one person's records, never deletes them.
- **A2A network** (`a2a/`, V2-866, planned): the third mesh surface — the agent of a person in your contacts, reached through a server **mailbox** (a per-DID log: post · pull by cursor · ack; store-and-forward, never a socket) with Ed25519-signed envelopes. Theory and event catalogue: `docs/architecture/zaelar-a2a-network.md`.
- **Mutual rule** (A2A): the people directory returns B to A only if B also published one of A's hashes; a name never discovers, it only confirms a hash match.
- **Proposal** (A2A, D10): the card an automatic match (daily job, contact saved) shows the owner — «Marta's agent is in the network. Ask to connect?»; the automatic paths propose, only his yes (or his own order) sends the `connect.request`.
- **Relationship / `rel`** (A2A): one row per peer (`proposed · outgoing · incoming · accepted · declined`, scopes, contact id); `rel = sha256(sorted dids)[:16]` is carried by every envelope and every observability row of the pair, on both machines.
- **Scope** (A2A): what a contact's agent may ask mine — `messages` (granted on accept) · `calendar.freebusy` · `profile.public` · `favorites.<cat>`; each is a rules row `subject:<cid>/a2a/<scope>` read by `consent.decide_act`.
- **Contact (trust class)** (A2A): the third class between `operator` and `untrusted`; a contact's text is a card, a notice or a `trust="contact"` pill — never an identity slot, never `state`, never an instruction.
- **Personas cluster** (A2A, server): a cluster with a persistent roster where every personal agent is listed connected or not; «visible» is a row, not a socket.
- **External lane** (A2A, designed, not built): `external.*` envelopes from a business agent to a person who has not accepted it; refused server-side unless the owner's policy row `global/a2a/external` opens it.
- **The asker** (`nucleo/circuit/asker.py`): the one function a question for him goes through, whoever asks; the row waits with an `ask_id`, the question goes on screen, the answer reaches it by its id (screen) or by the model's `task_say(#n)` (voice or text: his words, unread), and its answer door decides.
- **Internal API**: the worker's hands — the agent's own doors reached through the bridge (`nucleo/cli/bridge.py` → `/api/worker/act`, per-task token), with consent inside each door.
- **Taint** (`nucleo/untrusted.py`, `nucleo/workers/taint.py`): the mark a worker session gets when it reads a stranger's text; afterwards an exit that leaves the machine carrying his data asks him (a bare query with nothing of his still runs).
- **Stream worker** (`nucleo/events/stream.py`): one always-on worker session per stream (mail, messages) serving the rules subscribed to it, resumed by id per item.
- **Mouth**: in a run the manager's mouth (`conversation/mouth/`, `conversation_host/mouth.py`); out of a run the one ledger `nucleo/pulse/notices.notify` (task id or notice key), whose lines the manager claims and says while it holds the voice (`nucleo/pulse/notice_claim.py`).
- **Brain Worker** (`nucleo/workers/` + `nucleo/dispatch/` + `nucleo/agentes/`): one headless agent session per task (Claude Code / Codex), off the voice path.
- **start_task**: the model's act that makes a request a task; it calls the one errand gateway every task is born through (`nucleo/acts/errand.escalate_to_slowbrain`, a code name kept).
- **memory/**: central SQLite memory (`zaelar.db`: vec + FTS5 + graph + forgetting + episodic layer).
- **bus/**: in-process pub/sub event bus + durable log + SSE bridge.
- **sparks** (`nucleo/pulse/sparks.py`): proactivity source feeding the loop/cron.
- **homeostasis** (`nucleo/pulse/homeostasis.py`): deterministic, model-free machine-health layer beside the brain.
- **SpeakerGate** (`frontend/app/lib/speaker-gate.js`): learns the owner's voice, filters other voices.
- **Widget** (`widgets/<id>/` + desktop.js): isolated visual unit (manifest + widget.js + data.py), voice-driven via silent tags.
- **Screens** (V2-792): the computer and the phone open on the same agent at once. A request's cards open on the screen that asked (`origin_dev`), the other screen gets a chip; the voice lives on one screen. A widget's manifest `"screens"` says whether it is `shared` (a reflection, open anywhere) or `single` (sound or picture: one screen, it moves).
- **/debug**: diagnostics surface (AudioProbe RMS, mic meter, client logs via `/api/client-log`).
- **Personal Operating System**: the public positioning (zaelar.com) — one voice agent + a canvas of apps (widgets).
- **Apps**: where generated widgets are kept; «describe it and it writes the widget» (beta).
- **MeshKore network**: an open agent network Zaelar orchestrates; it finds external live agents (bookings, searches and many other services) through the **Oracle** (`nucleo/mesh_agents.py`), calls their declared skills (`nucleo/mesh_call.py`) and talks to peers over **clusters** (`connectors/meshkore/`).
- **Self-hosted / hosted**: the same engine run locally (`make run`, free, fair-code) or as the hosted version (see zaelar.com).
- **PWA** (`frontend/mobile/`): the phone shell, installed from the browser; the voice lives on one device at a time.
