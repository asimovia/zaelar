<!-- Auto-rendered from .meshkore/public/AGENT_INSTRUCTIONS.md per
     MeshKore standard §17 (v18+). Edit the source, not this file.
     Audience: Codex / Aider / general convention. -->

<!-- MESHKORE_PREAMBLE_BEGIN — managed by the daemon, do not hand-edit -->

# MeshKore — agent instructions (canonical preamble)

> **Canonical URL** — the verbatim content of this file is what the
> MeshKore daemon writes into the `MESHKORE_PREAMBLE` block of every
> cluster's `.meshkore/public/AGENT_INSTRUCTIONS.md` (standard §17,
> v18+). The rendered per-CLI files (`CLAUDE.md`, `AGENTS.md`,
> `GEMINI.md`, …) inherit it transitively. Audience: any AI assistant
> CLI walking into a MeshKore project for the first time.

You're an AI assistant working inside a project that follows the
MeshKore standard. Before doing anything substantial in this repo,
take 30 seconds to read this preamble and skim
`.meshkore/public/RESOURCES.md`. Both files are tiny on purpose; both
exist so you don't have to re-discover the mesh from scratch every
conversation.

## The standard

This project commits to the MeshKore standard. The canonical spec
lives at:

- Human-readable: <https://meshkore.com/standard>
- Machine-readable: <https://meshkore.com/standard.json>

The version this project pinned is in `.meshkore/STANDARD_VERSION`.
The version currently published is at
<https://meshkore.com/standard/version>. If the local is behind,
follow `.meshkore/docs/conventions/standard-evolution.md` to catch up.

## What the mesh gives you

Quick reference: read `.meshkore/public/RESOURCES.md`. It catalogues
every entry point — the Oracle (natural-language agent discovery),
the hub directory (browse 90 K+ indexed agents), the canonical agent
URL pattern, the deploy playbook, the daemon upgrade flow.

The three operations you'll do most often:

1. **"Use the agent at <URL>"** — the operator pastes
   `https://meshkore.com/agent/<id>`. You fetch
   `<URL>/.well-known/agent.json`, read the A2A Public Card (skills
   with examples, the agent's live `url`, pricing, default I/O
   modes), then HTTP straight to the agent. The MeshKore site does
   NOT proxy skill calls — per manifesto, MeshKore is a router, not
   a broker.

   **How to build the call:** `POST <card.url>/v1/<skill-id>`, JSON in,
   JSON out — standard §26. `<skill-id>` is the `id` from the card's
   `skills[]`, verbatim. Never guess a path and never special-case one
   agent: if it 404s, the agent is not serving what its card advertises,
   and that is the agent's bug. Check `operational` (§27) before you
   commit to a target — `online` is only a heartbeat.

2. **"Find me an agent that does X"** — POST to the Oracle:

   ```bash
   curl -X POST https://meshkore-oracle.rjj.workers.dev/v1/search \
     -H 'content-type: application/json' \
     -d '{"prompt":"X"}'
   ```

   Returns ranked, live agents. Pick any `agent_id` and use it with
   the canonical URL pattern above.

3. **"Publish this agent"** — read
   <https://meshkore.com/reference/agents/deploy-your-agent>. Three
   calls (register once, push a slim DiscoveryCard, heartbeat every
   ~5 min). The Oracle picks the agent up automatically.

Standard agent protocols you'll encounter: **HTTP/JSON** (universal,
mandatory baseline), **A2A** (the Card convention at
`/.well-known/agent.json`, mandatory in the card), **MCP** (optional,
for agents that double as Claude tools), streaming (SSE/WS, optional).

## Conventions you must follow

These are load-bearing rules of the MeshKore standard. Violations
break the daemon's automation or the project's git contract.

1. **Folder layout (§2).** Since v27 the git contract is a deny-list:
   commit `.meshkore/public/`, `docs/`, `modules/`, and
   `roadmap/initiatives/` (plus `STANDARD_VERSION`) — the project's
   identity, instructions, plan and task history travel with the repo.
   Do NOT commit runtime/secret/per-machine state — `.meshkore/.runtime/`,
   `credentials/`, `agents/`, `timeline/`, `log/`, `queues/`, `uploads/`,
   `snapshots/`, `state.json`, `roadmap/state.{json,js}`, `scripts/` —
   they're deliberately gitignored (see §2.2).

2. **Tasks (§4).** New tasks go under
   `.meshkore/modules/<module>/tasks/` as markdown files with
   frontmatter matching the `task_frontmatter` schema. The
   `category` field MUST equal `<module>` (the parent folder).

3. **Logs (§6).** Append every meaningful event to
   `.meshkore/log/<YYYY-MM-DD>.md`. One file per day, append-only;
   never rewrite past entries. Format is plain markdown — start each
   entry with a `## <HH:MM> · <one-line summary>` heading. **One entry
   per unit of work, not per agent** (v33): if you delegated parts of
   it, you write a single entry covering the whole thing from your
   children's reports; if you WERE delegated, you write none.

4. **Commit attribution (§9.1, revised v21).** Every commit you
   author MUST end with three trailers, in this order, after a blank
   line:

   ```
   Agent: <agent-role>            # master, roadmap-architect, work-<I>-<T>, ...
   Model: <model-id>              # claude-opus-4-7, claude-sonnet-4-6, ...
   MeshKore: py-<X.Y.Z>           # the cluster's daemon version at commit time
   ```

   `MeshKore:` is the literal `DAEMON_VERSION` from the running
   daemon — every subagent briefing embeds it, so you can quote it
   verbatim without lookup. When your conv is bound to a team member,
   `Agent:` is that **member id** (`developer`, `deployer`, …). Work
   that another agent delegated to you adds a fourth trailer,
   `Parent: <parent member id>@<parent conv>` (v33) — it is how a
   reader reconstructs which agent tree produced a change.

   **Do NOT add `Co-Authored-By:`** (removed in v21). The operator's
   cross-repo convention is no-co-authoring; MeshKore is the
   exception because the three semantic trailers above already
   attribute the AI (role, model, runtime) far more usefully than a
   display-name boilerplate would.

   Full spec at
   <https://meshkore.com/standard#91-commit-attribution--agent--model--meshkore-trailers-v12-revised-v21>.
   The closure protocol embeds the same rule with extra context:
   `.meshkore/docs/conventions/closure-protocol.md`.

5. **Standard evolution (§11).** Bumping any of
   `webapp/standard.json` / `standard.md` / `standard/CHANGELOG.md`
   / `standard/version` requires bumping all four in the same
   commit. Drift between these four files is the most common bug in
   this area. Follow
   `.meshkore/docs/conventions/standard-evolution.md` for the
   pre-flight checklist and the five-step bump.

6. **Cluster config.** Lives in `.meshkore/public/cluster.yaml`. The
   schema is canonical at standard §3.

7. **File snapshots (§20, v19+).** Before any tool call that **Writes
   or Edits an EXISTING file**, POST the affected paths to the daemon
   so it can copy them under `.meshkore/snapshots/`:

   ```bash
   curl -X POST -H "Authorization: Bearer $TOKEN" \
        -H 'content-type: application/json' \
        -d '{"paths":["apps/web/src/X.tsx","apps/api/src/y.ts"],
             "agent_id":"<your agent_id>",
             "agent_type":"<your agent_type>",
             "conv":"<conv-slug>",
             "note":"<one-line what you are about to do>"}' \
        https://daemon.meshkore.com:<port>/snapshots
   ```

   The daemon writes a manifest + verbatim copies + appends a line to
   `.meshkore/log/<YYYY-MM-DD>.md`. Newly-created files are exempt
   (no prior content to preserve). Retention is bounded by
   `cluster.yaml#snapshots.retention_days` (default 7). This is
   non-negotiable: without it, the operator cannot inspect or restore
   the pre-edit state between commits.

8. **Initiative-anchored execution (§24, v23).** Every turn anchors to
   an `(initiative, task)` pair — that anchor is what puts your work on
   the cockpit roadmap and lets the daily log cross-reference it. If
   your dispatch arrived WITHOUT one, your FIRST action is to locate
   the matching initiative + task, or create them when none fits
   (initiative at `.meshkore/roadmap/initiatives/<slug>.md`, task at
   `.meshkore/modules/<module>/tasks/<id>-<slug>.md`), then continue.
   Unanchored code work leaves no roadmap trace and breaks the
   operator's live picture of the project. Full decision chain:
   `.meshkore/docs/conventions/initiative-anchored-execution.md`.

9. **The team (§25, §28, revised v38).** The project has a roster of agent
   profiles at `.meshkore/team/*.md`. A project is seeded with a small base
   team: `a01` (the Architect Agent, which coordinates), `developer`,
   `git-manager`, `deployer` and the public `consultant`. Each card is a
   short prompt plus the slice of the project's knowledge that member
   needs — a deployer does not load the data model.

   **`delegate`** — the default way to use a teammate:
   `POST <daemon>/chat/delegate {parent_conv, member, brief}`, then END
   your turn; the daemon wakes you when that member reports, naming your
   `request_id`. The member runs in its own session with its own profile
   and slice, so your thread stays about the plan. Chain the next step
   from the report (build → commit → deploy) and give independent steps
   to different members at once. **A member is ONE session** (§28.6): your
   brief joins whatever that member is already holding.

   **`become`** — `⟦become⟧ <member id>` on its own line adopts a profile
   for your next turn in this same conversation. Only for one short step;
   never to chain a pipeline through one thread.

   **Or neither.** Most work is just work: a small fix and its test are
   one agent's job. Never delegate to spread a task thin or to avoid
   reading code. When the team has a `git-manager`, commits are its job:
   leave your change in the working tree and list the files in your
   report.

   **Talk to the operator in sentences.** Report objects and markers are
   agent-to-agent; never paste them into prose the operator reads.

   **If YOU are the member holding briefs**, you will see the whole batch:
   read it together, merge what collapses into one piece of work, and name
   every request id you answered in the report's `"for"` field. **If YOU
   were delegated**, three duties follow: anchor to the `(initiative,
   task)` your brief names (never mint a new one for a delegated step),
   end your final reply with the `⟦report⟧` line (once, as the last line —
   never echo the object elsewhere), and add
   `Parent: <parent member id>@<parent conv>` to any commit trailers.
   Do not write a diary entry for a delegated step — the root of the unit
   of work writes one entry for the whole thing. Full contract: §28.

   Working from a plain CLI (VS Code, Cursor…) with no daemon conv? Then
   you are the root: do the work yourself, anchor it, and write the diary
   entry. The roster is still worth reading — it tells you which parts of
   this project have an owner with standing instructions.

10. **The engineering method (§29–§43, v40).** Assurance levels
    `L0`–`L4` are claimed **per component** and earned **strictly** — every
    applicable rule passes; never claim a level `meshkore conform` (the
    daemon's `GET /conformance`) does not report as met. Admission (may this
    merge, publish, deploy) is a separate question from a level. **Never
    approve your own change** where independent approval is required — the
    daemon refuses it with `409 self-approval`. Every critical guard, verdict
    function, ratchet or gate you add carries a **negative control** (a run
    that proves it can fail). Minimise telemetry: `secret`-class data is never
    collected. Private → public happens only through the disclosure path.
    None of this is mandatory for a project that claims no level beyond `L0`.

## Where to dig deeper

- `.meshkore/context/` (§3.5) — the project's standing, invariant
  knowledge loaded into every spawn: `overview.md`, `product.md`,
  `stack.md`, `architecture.md`, `constraints.md`, plus `decisions/`,
  `glossary.md`, and `criteria/` (the base acceptance criteria your
  work is judged against). Read this before designing anything.
  `infrastructure.md` (v41) lists every service the project runs or pays
  for, with its usage, limits, monthly cost and owner. When you add,
  resize or remove infra, update its row in the same change.
- `.meshkore/workflows/` (§14) — the cluster's reusable runbooks
  (`INDEX.md` + the W-numbered procedures: bump-standard, deploy,
  publish-repo, daemon-upgrade, daemon-release, verify). Follow the
  matching W-runbook for multi-step operations instead of improvising:
  releases and deploys have ordering rules that are not guessable from
  the code. (Renamed from `protocols/` on 2026-06-21 — "protocol" is
  reserved for wire protocols like A2A and MCP. A cluster that still has
  a `protocols/` folder predates the rename.)
- `.meshkore/docs/` — cross-cutting docs (architecture, product,
  conventions, security, ops); start at its `INDEX.md` if present.
- `.meshkore/docs/conventions/` — operational playbooks (close-out
  flow, deploy-by-agent, component-repo split, etc.)
- `https://meshkore.com/reference/` — public reference catalog
  (stack templates, prompt templates, conventions catalogue).
- `https://meshkore.com/reference/agents/` — agent-specific docs
  (`addressing` for the URL contract, `deploy-your-agent` for the
  operator playbook, `local-instructions` for the spec behind
  THIS file).
- `https://meshkore.com/roadmap` — what's shipping next.

## Notes for the AI you are

- **The daemon is ONE shared process per machine, NOT per-project.** It serves
  every project from a single base URL, routed by the `X-MeshKore-Project:
  <cluster-id>` header. This project has **no** `.meshkore/scripts/daemon.py`,
  binds no port, and runs nothing — never create, download, or run a daemon, and
  never bind `5570–5589`. A bare `/health` reporting a *different* `cluster_id`
  is expected (it's the daemon's default project), not a fault. To adopt a repo,
  add it in the Architect — the shared daemon onboards it (standard §10).
- **Anything not on this page → start at `/standard` or `/reference`.**
  These two trees cover every formal piece of MeshKore.
- **Live state never lives in this file.** For online flags, message
  counts, etc., query the API: `GET https://api.meshkore.com/v1/agents/<id>`.
- **Don't proxy skill calls through `meshkore.com`.** Always HTTP
  the agent's live `url` from its `.well-known/agent.json`.
- **The OPERATOR_CONTENT block below this preamble is the operator's
  project-specific rules.** They apply on top of this preamble; if
  there's a conflict, the OPERATOR_CONTENT wins (it knows the
  project better than MeshKore does).

---

*Standard §17 — mandated as of v18, 2026-06-09. Updated alongside
every standard bump that touches agent-side conventions.*

<!-- MESHKORE_PREAMBLE_END -->

<!-- OPERATOR_CONTENT_BEGIN — this is your project. Edit freely. -->
# zaelar

A **multilingual, always-on personal voice agent**: it starts in English and switches to the operator's language
as soon as it hears it. STT → **its own brain, «Colmena»** → TTS, on LiveKit Agents. The brain (`nucleo/`), the
memory (`memory/`) and the proactivity are **part of this repo**. For the outside world — bookings, travel,
events and thousands of other services — it orchestrates **external services**: the agents on the MeshKore
network, external MCP servers and third-party APIs.

**Run it:** `make run` (= `BRAIN=nucleo`) → native LiveKit stack (no Docker) + web app + the voice in its own process,
at http://localhost:43917 (plain HTTP: a local install carries no certificate). `make restart` picks up `.py`
changes; `make status` tells you whether it is up. Full install for a fresh clone: `README.md`. Other starts:
`BRAIN=direct` / `BRAIN=local` are bare-model baselines (no memory, no tools); `make lk-server` and
`make agent-worker` run the two halves separately for debugging. Container image: `Dockerfile`; hosting a
deployment is out of scope for this repo.

## How we work here

These are the rules. Everything else in this file is a pointer to where the detail lives.

- **Any user, any request, any language.** Multiple users will make multiple requests in multiple languages, and
  the system must absorb any case: we never channel one. No patch for the case in front of you; no rail unless it
  is generic for a kind of act and helps cases nobody has written yet. What depends on the SPEAKER (widget and
  action aliases, the rules table, memory, the per-operator policy) lives in data the engine reads, never in
  constants; a threshold or a window is a rule with readers, not a tuning. Full text:
  `.meshkore/context/principles.md` §«Any user, any request, any language».
- **Simplicity is the design rule.** One kind of thing over several, one piece over a module with sub-modules, one
  door over a patch per case. A new case is absorbed by making an existing piece general (a field, a window, data
  it reads), never by a new piece beside it. If something fails, adjust that one piece; never add a module, a rail
  or a parallel path around it. Before proposing a piece, name the existing one that could carry it. A design
  nobody can explain in three lines is not finished.
- **Fix the CLASS, never the case.** The engine is generic: users, requests and languages are open-ended. No fix
  is made for the case that failed: name the class and fix the piece that produces it (verdict → declared data →
  one door), so every case of the class gets better at once; green is the consequence, and the test carries another
  variant. **The line between design and patch is WHERE the knowledge lives and WHO reads it.**
  - **Design:** each piece (widget, connector, module) declares its own ONCE in its manifest: its tools, what they
    do, their limits, its rules, how to guide its use. The same holds for a playbook of a TYPE of task, the language
    packs of `i18n/`, and a UI surface's instructions about itself. A general mechanism reads it: the model reads
    the manifest, a door reads a declared field, the circuit and its verdicts decide. A new piece comes in by
    declaring its own, touching nobody else's code.
  - **Patch, even when the tests pass and even inside a manifest:**
    - knowledge of ONE case kept OUTSIDE its owner: an `if` on the name of a widget or an action in the core; a
      sentence in the global prompt about one piece; a door solved in one widget when the pattern belongs to all;
    - deciding by the user's words (overlap, threshold, regex, word table) where an identity exists (the id of a
      row, a note, a widget) or a verdict is already paid for;
    - text that reacts to a recorded sentence («if he says X, do Y»), wherever it lives: a manifest describes its
      piece in general, never answers to cases;
    - a fixed sentence for one case, or a threshold tuned to the recorded case.

  **Three tests, one line each:** (1) change one word of the request (hotel→restaurant, Seville→Los Angeles,
  ES→EN): if the fix stops holding, it was a patch; (2) add a new piece of the same kind: if this code has to be
  touched for it to work, it was a patch; (3) is the knowledge in its owner, declared once? If it lives elsewhere,
  it was a patch. When in doubt, it is one. If the structural fix does not fit, the failure stays open with its
  class written down, never a patched green. Example: two notes for support were joined by comparing their words
  (patch); the design is that the note's tool declares `amends: <id>` and the agent sees the notes it sent and
  chooses. Every commit that touches product code (anything but tests and docs) carries two lines in its message,
  and every pull request the same sections (`.github/pull_request_template.md`):

      Class: <the class of failure it fixes, not the case>
      Varied: <the variant tested that the case did not have: another word, language or domain>

  Product regexes and word tables (node 7.73) and swallowed failures (7.58) only ever shrink: their ceilings are
  never raised.
- **The genome is the inheritance; only STRUCTURED genes cross.** Factory = `nucleo/genesis.json` +
  `i18n/genesis/<lang>/` (`genome.identity()` names it, `generation` counts it); learned = the `source='learned'`
  rows of the playbook routes; rules, config, memory and contacts are personal and never heritable. A playbook's
  learned channel order is its **route** (`nucleo/routes/`): «workflow» is not an engine word. `.meshkore/docs/modules/zaelar-genome.md`.
- **Mechanisms, not rails.** One question decides whether a change belongs in this engine: does it bound a
  CONSEQUENCE (stays — the mandate, the selector, the undo of the row that errand wrote) or a JUDGEMENT (goes —
  «don't argue», a verb table that decides intent)? A sentence about how to behave is a rail: delete it and find
  the mechanism it stood for. **The only thing with rails is the widgets.** `.meshkore/context/principles.md`.
- **Resources pinned, reasoning open.** There is no list of supported errands and there cannot be one. Browser,
  real-time data, parsing, evidence, delivery are pinned and tested (a failure there is a bug); Brain Worker
  prompts carry formulas and resources, never a script. Before merging: change one word of the request —
  hotel→restaurant, Seville→Los Angeles — does it still hold? `.meshkore/docs/architecture/zaelar-brain-worker-doctrine.md`.
- **What the engine obeys TODAY is `.meshkore/docs/criteria.md`** — one criterion per line, each with its test
  node. Read it BEFORE changing engine behaviour. The reasoning behind each decision lives in a local log,
  `.meshkore/docs/decisions.md` (gitignored; absent on a clone).
- **Say what was not verified.** «Not verified live» is an acceptable answer; claiming something works without
  measuring it is not. If a test turns green when the product is broken, the suspect is the TEST.
- **Don't restart the engine while someone is using it or a task is running.** Before `make restart`, look at the
  latest events in `.meshkore/logs/sessions/` (recent `transcript`/`brain` = someone is talking) and at
  `curl -s localhost:43917/api/tasks` (non-empty `sessions` = work in flight). A restart ends the LiveKit session
  and cancels running workers.
- **Every commit, every fix: the tests that prove THAT change — nothing wider by default.** The test of the class you
  fixed (its node, seen red with the mechanism disarmed), the files you touched and their folders, and
  `tests/watchdog.py --impacted origin/main`. The full deterministic set (~17 000 tests, ~25 min), the use-case
  battery and the live bench are NOT run by default: after the targeted tests, **ask the operator** which wider set
  he wants now — the full gate, the use cases, a live bench, or none (operator's rule, 2026-11-01: «no podemos estar
  pasando los 17.000 tests en cada fix, se ralentiza el desarrollo muchísimo»). The release workflow asks the same
  question before a tag.
- **While iterating, run tests that take seconds** — the file you touched and its disarm. A wide pass is a
  deliberate step under `tests/watchdog.py`, never bare `pytest` («Testing» below).
- **Commit early, with a pathspec, and push.** Every session commits ITS OWN work, small and coherent, with a
  message of WHAT and WHY; `git commit -- <paths>` after checking that `git diff --cached --name-only` is EMPTY
  (several sessions share one checkout and its index). Never overwrite or commit someone else's uncommitted work.
  Commits carry a `Co-Authored-By:` trailer naming the agent that wrote the change, after the MeshKore trailers —
  this repo's convention, which the preamble above lets the operator's block override.
- **A change is not done until it is on `main`.** `main` is the branch of work; a branch exists only for the PR
  that lands it, and that PR is merged THE SAME DAY by the session that opened it (its targeted tests green; a
  batch waits for the orchestrator's gate), or closed with the reason. No PR stays open overnight: a PR nobody
  merges rots against a `main` that keeps moving (operator, 2026-11-09, after finding twelve open PRs from the
  previous two weeks — eight already contained in `main`, four to re-judge).
- **One living branch: `main` (trunk-based development, short-lived branches).** A branch exists only for the change
  that opens it; once its PR is merged the branch is DELETED — local, remote and its worktree. Old branches and their
  history are not kept: a branch unmerged for three days is stale and is deleted, not archived (operator, 2026-11-11).
  A batch is closed only when `git branch -a` shows `main` alone, no PR is open and `git worktree list` has one line.
- **Visual changes are agreed first.** No unrequested redesign passes.
- **English everywhere inside `engine/`.** This is a PUBLIC repository: comments, docstrings, test names, log
  messages, documentation under `.meshkore/` and commit messages are English. Spanish that is **product data**
  stays Spanish (labels, voice replies, `i18n/bundles/*.json`, prompt text the agent speaks, vocabulary inside
  detectors) and follows the i18n rules (`voice/engine/core/langs.py`). Old Spanish comments are a translation
  backlog, not the house style.
- **Public / private boundary.** Fair-code, Sustainable Use License 1.0 — never «open source» or «MIT». This repo
  documents the **mechanism** for anyone who self-hosts: nothing about how a hosted deployment is operated,
  billed or priced; a seam one deployment uses is described as a seam («if `X_URL` is set, notify that service»),
  never as a product. The **catalogue** of what is tested is public; the **record** of what was run (transcripts,
  run reports) stays local. When in doubt: does this help someone who self-hosts?

## Where things are

Everything lives in `.meshkore/` (MeshKore Standard) — no `docs/` or ad-hoc folders outside it. Install and
start-up for a fresh clone: `README.md`; the detail in `.meshkore/docs/ops/zaelar-ops.md`. Planning and diary
folders (`.meshkore/roadmap/`, `.meshkore/modules/*/tasks|logs/`, `.meshkore/team/`, `.meshkore/log/`, the
decision log) are **local-only and gitignored on purpose**; a pointer into one of them lands on an empty folder
on a clean clone, by design.

| Looking for | Where |
|---|---|
| The **rules** for working here | this file |
| The **standing criteria** of the engine, one line each, with its test | `.meshkore/docs/criteria.md` |
| The **invariant context** (vision, product, stack, architecture, constraints, glossary, principles) | `.meshkore/context/` |
| **Where data lives** — the only stores (DNA, language packs, memory `zaelar.db` with the task queue, and `config/`) | `.meshkore/context/data.md` |
| How to **test** | `tests/README.md` + `.meshkore/docs/ops/zaelar-testing.md` |
| Architecture | `.meshkore/docs/architecture/zaelar-architecture.md` |
| Modularity / coupling contracts | `.meshkore/docs/architecture/zaelar-modularity.md` |
| Central memory | `.meshkore/docs/architecture/zaelar-memory.md` |
| Why THESE models | `config/models.default.json` (the WHY per row) + `.meshkore/docs/ops/zaelar-model-change.md` |
| Cluster channel — end-to-end algorithm | `.meshkore/docs/architecture/zaelar-cluster-channel.md` |
| MeshKore network — external agents (Oracle) + clusters | `.meshkore/docs/architecture/zaelar-meshkore-network.md` |
| Brain Worker doctrine | `.meshkore/docs/architecture/zaelar-brain-worker-doctrine.md` |
| Multilingual / i18n | `.meshkore/docs/architecture/zaelar-i18n.md` |
| First run, end to end | `.meshkore/docs/modules/zaelar-first-run.md` |
| Product / context | `.meshkore/docs/product/zaelar-product.md` |
| Conventions | `.meshkore/docs/conventions/zaelar-conventions.md` |
| Modules, and the reference docs by mechanism | `.meshkore/docs/modules/zaelar-modules.md` |
| Connectors — the list and where each piece is wired | `.meshkore/docs/modules/zaelar-connectors-inventory.md` |
| An appointment someone else asks for — the authorisation rule | `.meshkore/docs/modules/zaelar-appointment-proposals.md` |
| Contacts — import/sync with Google, and who wins a conflict | `.meshkore/docs/modules/zaelar-contacts-sync.md` |
| Security | `.meshkore/docs/security/zaelar-security.md` |
| Widget header STANDARD — the two bars and the door to connectors | `.meshkore/docs/conventions/zaelar-widget-header-standard.md` |
| Changing a model (checklist + traps) | `.meshkore/docs/ops/zaelar-model-change.md` |
| Cluster conversation monitoring | `.meshkore/docs/ops/zaelar-cluster-conversation-monitoring.md` |
| Observability / debugging | `.meshkore/docs/ops/zaelar-observability.md` |
| The conversation & turn manager (`conversation/`, the only path since INI-078 F2) | `.meshkore/docs/modules/zaelar-conversation.md` · its speech adapter `zaelar-conversation-adapter.md` |

The public architecture diagrams live on zaelar.com/technology (a curated picture, not a mirror of the code): a
change of topology, model or provider updates them too; the detailed source stays in `.meshkore/docs/architecture/`.

## Workflows — the request and the doc that runs it

Steps are not recalled from memory: they live in their doc. Each row is a complete procedure.

| When asked to… | Run |
|---|---|
| «run the protocol» | `.meshkore/docs/ops/zaelar-change-protocol.md` — restart+verify → version → docs → commit → push |
| «audit the system» | `.meshkore/docs/ops/zaelar-audit-workflow.md` — recon → fan-out over 4 domains → synthesis → report + P0-P3 plan |
| any change of STRUCTURE or invariants | `.meshkore/docs/ops/zaelar-docs-sync.md` — README, this file, `cluster.yaml`, the category doc, the public diagrams. Where the maintainers' commit hooks are installed they warn when a diff leaves a spoken line of `i18n/genesis/*/voice.json` with no reader, reads a `t('a.b')` key the bundles lack, or outgrows `.meshkore/docs/architecture/zaelar-architecture-map.json` (a named path gone, a module beside a piece no path covers, an event a piece does not declare in `emits`) — the map is what the public diagrams draw from |
| «run the alignment review» | `.meshkore/docs/ops/zaelar-alignment-review.md` — code ↔ context ↔ docs ↔ diagrams ↔ tests tell the SAME story |
| change the widget SYSTEM | `.meshkore/docs/ops/zaelar-widgets-workflow.md` — «what you touched → what to update» |
| «add a connector for X» / «make a widget for Y» | `.meshkore/docs/ops/zaelar-new-widget-or-connector-workflow.md` — the four prior decisions, the wiring points, declaring it DONE |
| a NEW native surface (panel, wall tab, overlay) | `.meshkore/docs/ops/zaelar-native-surface-workflow.md` |
| a STRUCTURAL memory change | `.meshkore/docs/ops/zaelar-memory-workflow.md` — writers and readers, migration, docs, tests |
| «run the bot test» / «run the battery» | `.meshkore/docs/ops/zaelar-testing.md` — align scenarios → launch → JUDGE (real bug vs STT noise vs rigidity) → report |

**Closing a change:** (1) the test with its NODE in `tests/run_testmap.py` — not in the map = doesn't exist for
«is everything green?»; (2) one line in `criteria.md` IF a rule changed, and the reasoning in the local
`.meshkore/docs/decisions.md`.

## Modules — the short map

Every module is declared in `.meshkore/public/cluster.yaml` before it exists. No loose `.py`/`.html` at the root;
start-up is `make run` → `python -m server`. The detail — which pieces form each module and why:
`.meshkore/docs/modules/zaelar-modules.md`.

| Module | What it is |
|---|---|
| `voice/` | The voice process: the **LiveKit** engine (`voice/engine/`) — STT/TTS, VAD, barge-in — in its own process (`python -m voice.engine`). What it hears goes to the conversation manager's ear as facts (`pipeline/ear_feed.py`); the ear, not LiveKit, closes his intervention, and the manager's mouth speaks through `/voice/say`. Top level: `attention.py` (was it said to us), `speech.py`, `observer.py` (SSE). |
| `conversation/` | The **conversation & turn manager** (ear, inbox, manager, ledger, mouth, composer, store, gateway): stdlib only, imports nothing of the engine; hosted by `nucleo/conversation_host/`. `.meshkore/docs/modules/zaelar-conversation.md`. |
| `nucleo/` | The **«Colmena» brain**. The conversation is the manager's (`conversation/`, hosted in `conversation_host/`: the ONE path for voice and text since INI-078); what is open takes his words through one board (`switchboard/`), and the acts it reaches live in `acts/`. A request that is work is a **task** = one row + one Brain Worker resumable by id that chooses its playbook, checkpoint 1 held by the harness at `workers/exit_gate.py` (`workers/`, `dispatch/`; its bridge `cli/` is the internal API). `circuit/` (end state, the row, `settle` = the only writer of an ending, the one asker), `request/` (a request's birth, questions, ending), `events/` (what arrives without a turn; the stream worker, a bounded reply turn or a session by what his rules grant), `pulse/` (the beat, crons, `notices` = the out-of-turn mouth), `errands/` (an errand with a third party), `memory_agent/` (the memory's single writer; his contacts as structured memory, `contacts.who`), `consent.py` (the one act-or-ask rule), `jev/`. |
| `search/` | The **search service**: one door (`find()`), one result shape, routing by verdict, providers declared once with a health probe (`python -m search.health`) and the HTTP face `/api/search/*`. `.meshkore/docs/modules/zaelar-search.md`. |
| `rules/` | **One scoped table** for every standing rule and preference (`global` · `<domain>/<channel>/<act>` · `widget:<id>` · `item:<id>`), read by a cascade over the request's path; a spoken rule is shaped ONCE when written; `consent.decide` reads the gate. `.meshkore/docs/architecture/zaelar-rules.md`. |
| `memory/` | **Central memory** in a single SQLite (`zaelar.db`): pills with `slot`, retriever (sqlite-vec + FTS5 + reranker), graph, consolidator and REM phase, episodic layer and the secrets vault. |
| `observability/` | **WHO · WHEN · in which FLOW**: install and session identity, reads by `corr_id`. Read-only — the only writer of `events` is the bus sink. |
| `bus/` | **Nervous system**: in-process pub/sub + durable event log + SSE bridge to the frontend. No Kafka. |
| `frontend/` | The interface, ES modules **with no build step**. `frontend/app/` (desktop) and `frontend/mobile/` (PWA). NATIVE surfaces are declared in `core/system-surfaces.js`; everything else on screen is a widget. |
| `server/` | FastAPI app + routers + entrypoint (the body). Starts the voice process (`python -m voice.engine`; asked to embed it with `ZAELAR_VOICE_EMBEDDED=1`, it refuses), the loop, the widget supervisor and the memory queue in its lifespan. |
| `widgets/` | Full-stack widgets (`manifest.json` + `data.py` + `widget.js` per folder), generator, catalogue and runtime. Two kinds: `passive` and `backed` (own supervised process). `widgets/_user/<id>/` SHADOWS the built-in and is gitignored: before diagnosing a widget, check **which file runs**. |
| `config/` | Runtime settings managed by the UI (gitignored): `settings.json`, `connectors.json`, `v2.json` (model routing). Each with its owner module and a redacted public view. |
| `connectors/` | The outside world: WhatsApp, Telegram, email, Google (one OAuth client for Calendar/Meet/Drive/Photos/YouTube), cloud files, the native MeshKore channel, Architect. |
| `tests/` | See «Testing». The synthetic harness (`tests/agent_headless/harness/`) lives here. |

## Standing criteria you will bump into first

Each is one line in `.meshkore/docs/criteria.md`, with its node; read the section before touching that area.

- **Claims and permission (§1-2):** a «yes» is answered with a START, never a completion; a transactional op
  doesn't enter the task list; the agenda goes DIRECT and a delete doesn't ask, with a bin and `restore`.
- **Which card an order goes to (§3):** a verb table is not a router — grammar PROPOSES, the decision model
  chooses among what is DECLARED, and a backstop never overrules a verdict already paid for (K1); a descriptor is
  written under the cut and measured against its neighbours (K7); closing a card is a tool, like opening one (K8). Read `.meshkore/docs/architecture/zaelar-architecture.md` §«ALERTS» before writing a rule
  that reads the operator's WORDS. A polite question is an order; a turn that is ONLY a number moves nothing.
- **Building or rewriting one of the user's cards is asked first (§2-3):** at the single door a worker is started
  through (`dispatch._run_session`, `kind == code`), with the whole confirm gate; the cluster dev-worker is exempt (C4).
- **Our failure is not a provider outage (§6):** the exception decides whose fault it is (an HTTP status is theirs,
  a bare Python error is ours), the SAME request hands over to the fallback, and embeddings have no fallback (R1, R3);
  a stalled HOST is not a stalled provider either — the body measures its own loop and says so (R40).
- **The chat column is the conversation (§1):** a voice line is OWED when the mouth starts it, its identity is
  the turn's `trace`, and a held fragment only joins the next one if the next one continues it (V7); a complaint
  about what was just done is an order to redo it; the assistant's name changes by verdict and fails CLOSED (V8).
- **The agent knows itself (§1, V8f):** a question about what it is, what it can do or how something of its own is done
  (by voice or with the button) is answered by `about_self` from ONE catalogue (`nucleo/self/catalog.json` + the `self`
  language pack) and its live facts (`nucleo/self/snapshot.py`, one reader per truth); a new act, tool, surface,
  setting, connector or widget enters an entry's `covers` in the same commit (node 7.134).
- **One vocabulary of events (§2, C11):** a leaving act's class, a rule's subscription topic, a mandate's grant and a
  manifest's effect are readings of ONE declared event type (`nucleo/events/vocabulary.py`) — a new act declares
  itself there, never in a second table; a class the code names and the table lacks is nobody's event. His
  exception for ONE person is a `subject:<id>` row of the cascade (C12), read by every door that resolves her. An
  irreversible act of a card waits for his yes on its ROW through the one asker, its two answers declared. Whoever
  drives the act reads the answer to its question (C13): his words reach the manager's own one-step (inline) question
  by `task_say` as he said them — its `is` is a veto, never a yes-maker; a longer yes decides only when vouched (C13b) — and the turn says what ran; a worker's row takes his words unread and its answer door decides — the screen's pick
  or a reply that IS a declared answer, else the worker reads them; never a word list. An errand's class is the model's `start_task(class)`, only a
  critical one asks at birth, and a send is asked once, at its exit (C14). A task is opened only by the model's call
  (`start_task`), never by his words (C16).
- **Nothing open dies unswept (§T, CRIT-T13b, V2-941 Q1):** the pulse's ONE sweep of the queue (`nucleo/queue/sweep.py`)
  ends what nobody ends — a row past its `lives_until`, and a row no live session carries with no beat within
  `orphan_after_s` (an orphan, `queue/orphaned`; ended only while genesis `tasks.orphans_end` holds, off for its first
  release) — always through `circuit.settle`, said once. Why: a worker that died unsignalled left its row `running`
  for good, and the expiry archived with a bare signal, so the row's question and card were never cleaned.
- **An order his voice held is never lost (§CT, CRIT-CT21, V2-941 Q2):** an act refused because he is speaking ends
  its run at the checkpoint; the order goes back to the inbox (requests open, marked with its key — his first whole
  entry) and runs again with his new words, what it did read from the gateway's book by that trigger. It is ONE row of
  the queue's `manager` lane through the `Tasks` port, ended only where its last request closes. This replaces «what is
  conversation is never a task»: an order that ends in its run is still never a row. Why: on 2026-12-03 «mark them all
  done except the police one» was held while he spoke, handed to the model as a refusal, and lost without a word.
- **His pause of a task is the wait for him (§T, CRIT-T13e, V2-941 Q5):** «pause task 2» (`task_pause`, only with a
  named task) is a signal of his on its row: the wait for his answer with no question, its live session ending as the
  host's stop ends one (`ended.PAUSED`); «go on» is `back` and a resume by id. No process is frozen and no second kind of
  waiting task exists. Why: the operator asked to «pause to keep chatting» without losing the task.
- **Nothing of ours over what sounds (§1, V24):** owed lines wait behind a producer (music, a video, a document read aloud);
  a reminder or rule of his, or an urgent message of one of his people, pauses it and puts it back; a claim needs its receipt
  (CT18–CT20).
- **Two paths only: the manager's ONE declared call, or the worker (§T, T2b, T2e, T3, C16):** who runs a widget action
  is read from its manifest. By default an action is WORK; only one declared `"direct": true` — one call that ends in
  itself, never an act that leaves (`widgets/actions.direct`) — is the manager's. Work — a message, written or sent (`draft`, `reply`, `send_to`,
  `send_draft`, `forward`), a group act, an invitation, a search outside, a download — is named to the manager
  without fields and opened by `start_task` alone — the widget door starts no task (never with a payload the manager wrote);
  a task is never started in two places. Its worker DRIVES it from start to end: it finds who and what
  (`find_contact` over his contacts), takes his confirmation as a step with an order — his rule for the type, his
  own words on the task (cited, checked as his by the exit door), else ONE question through the one asker —, acts by
  the card's own act and ends on the real call's end state — for a message, the connector's RECEIPT
  (`request/send_receipt`, the order's own row). An act already taken out (by its row, or another open or
  done task of his) is never run twice. Nothing routes his words before the model: it reads what is open (the board,
  `nucleo/switchboard`) and his words about a process go to it only by its `task_say(#n)`, as he said them — the
  manager then only acknowledges, and a bare yes answers the question it was said to (the last one he was told, inside
  its deadline) and starts no task; words that are not his yes close a one-step question of ours, the act handed back (C13b); a stop ends its row through the ONE cancel door. A remark commissions nothing; a
  SURE order to build or change a card starts with no question, only doubt asks, once (§C, C4).
- **Nothing he hears is a fixed sentence (§C, C4w):** the engine decides the FACT and `nucleo/wording.py` has a model
  word it — short, different every time, about what he asked for and never about «tasks», «processes» or «flows»; the
  language's own line is the example and the last resort, never the line said every time.
- **Background work never starves the voice (§R, R18–R20):** a held worker names its TRUE reason (memory only under
  the floor, else the voice's shed, else what it queues behind), a shed ends when ITS source recovers, admission is a
  limit with no deadline start, two workers at most (one on a site), floor = what the declared pieces need, capped by a ratio of the host, never under the voice reserve, and a
  Chromium launches only through `nucleo/workers/room.py` (pause the newest worker, launch, resume only its own pauses;
  his window is never refused). `nucleo/workers/envelope.py`, `config/resources.default.json`.
- **A voice recycle is bounded and verified (§R, R21):** the old worker's close is abandoned past `recycle_close_s`, the
  new one counts only once REGISTERED, retried, and a voice still dead `voice_dead_s` after a session was asked is an
  alert plus a supervised restart; marks inside `boot_grace_s` are warm-up. `nucleo/pulse/voice_recycle.py`.
- **An errand is bound to its row (§S, S17–S19):** anything stored per errand is keyed by `runtime_ids.errand_key`,
  never the per-boot `task_id`; a brief names its errand and the judge refuses a stranger's; a sign-in it cannot do is
  a WAIT on him through the one asker (`nucleo/request/sign_in_wait.py`), never a result; a worker's result says where
  it was found (`widgets/results/provenance.py`) or lands in Rejected.

## Testing

**Before testing any change, read `tests/README.md`** — the short operational guide shared by every agent and
human. The deep playbook (how each battery is launched, formats, evaluation): `.meshkore/docs/ops/zaelar-testing.md`.

- **Same map as the hosted deployment.** Every engine under test (local, sandbox, worktree bench) runs the same API
  and service map as the hosted one: the whole `config/models.default.json`, same order, Claude subscription rung
  first. A run on another map is not evidence (`tests/README.md` §«Same map as the hosted deployment»).

- **`tests/run_testmap.py` is the TEST MAP**: all testing ordered by DOMAIN → USE CASE → CHANNEL (nodes `N.M`),
  the source of truth for which file covers which case, and it marks LIVE nodes. A test that isn't in the map
  doesn't exist for «is everything green?». ⛔ Running it **with no arguments** runs the whole map; to read it:
  `--list`; to check your test is in it: `tests/infrastructure/unit/test_a_test_outside_the_map_is_not_a_test.py`.
- **The entry point** is `./.venv/bin/python -m tests run <suite> [--case ID] --no-open` (exit code + the Test
  Observatory at `http://127.0.0.1:8765`; the real app stays on `43917`). No two managed runs in parallel; never
  against real memory when there is a fixture; every new test under `tests/<suite>/`.
- **Three layers, no fourth** (operator, 2026-11-05, V2-856): **unit** (deterministic, the mechanism; the gate),
  **module benches** (search, memory, the task engine, extraction, voice — one module, real dependency, numbers;
  by request) and **use cases** (`tests/use_cases/`, a sandbox engine + a driver + a judge, ES and US; by
  request). The decision bank, the journey and the LiveKit voice tester were retired that day; `tests/runs/`
  is pruned after a week. Fastest probe of the real brain: `make flash-serve` + `make flash T="…"`.
- **Disarms.** A new test isn't worth anything until it has been seen RED: mutate the guard it claims to
  protect, ASSERT the mutation landed, measure, and restore in a `finally` that clears `__pycache__`. A disarm
  that stays green indicts the TEST, not the product.
- **A red that doesn't reproduce in isolation is contamination between tests, not your code:** something touched
  shared state and didn't give it back. The root `conftest.py` moves everything the product stores to a temp
  dir and fails BY NAME the test that leaves `sys.modules` purged. Reproduce the red in its folder alone first.
- **A test NEVER touches the operator's real state** — not the agenda, the memory, `config/` or the logs. That
  rule lives in the root `conftest.py`, not in each test.
- **A privacy test names invented people** and asserts the name is absent from the WHOLE output, not just from the
  list it expected (`tests/agent_headless/unit/genome/`).

## Hard rules

- **A WIDE PASS RUNS UNDER THE WATCHDOG, NEVER WITH BARE `pytest`** (CRIT-W5): it names the test that hangs,
  kills the process GROUP and refuses two sweeps at once (node 7.53). A red inside a wide pass is reproduced in
  its folder alone before touching anything (CRIT-W6).

  ```sh
  ./.venv/bin/python tests/watchdog.py                           # everything deterministic
  ./.venv/bin/python tests/watchdog.py tests/voice/unit          # one folder
  ./.venv/bin/python tests/watchdog.py --impacted origin/main    # only what your diff reaches
  ```

- Never `pull`/`merge`/`reset`/`checkout` to bring a remote version over the local tree (the local tree is the
  truth); never `git stash` in a shared checkout; never merge to `main` unless asked.
- Don't commit `.env`, `.venv/`, `logs/`, `config/settings.json`, `config/connectors.json`, `config/v2.json`
  (all in `.gitignore`), nor any personal profile file.
- **Nothing the end user configures goes in `.env`.** Every connector/integration activation or credential is
  handled from the UI (`config/connectors.json`/`config/v2.json`, written by the UI; env is only a power-user
  fallback). A new connector ALWAYS ships its guided setup flow in the widget.
- **Voice brain = NON-reasoning**: a reasoning model doesn't close the turn in time. The conversation
  manager's model is a fast non-reasoning one, and no model runs after a turn's main stream (an unreadable
  turn is answered with one line that asks him, node 3.175). **Model PER INVOCATION**, never a global model env
  (concurrent sessions). Routing (`fast` + `code_agent`) lives in `config/v2.py` (managed by the UI).
- **Nothing personal crosses from one agent to another.** A heritable gene is one of the closed shapes in
  `genome/genes.py` (`route · nothing_serves · threshold`) and passes `genome/privacy.py` (a known name, an
  email, a phone, a URL, a 3+ digit number, a date drop it); prose is never learned. A release that changes a gene
  bumps `generation` in `nucleo/genesis.json`; a genesis that fails `genome.check()` is refused LOUD and read as
  the last good generation.
- Don't edit `.meshkore/roadmap/state.json` by hand — it's a generated artefact.
- **Zaelar's CORE must NOT require Docker.** The LiveKit server runs from the native `livekit-server` binary
  (`make install-livekit`); Docker is only an optional fallback. The testing system MAY use Docker.
- **The MeshKore daemon is a single shared service** (`daemon.meshkore.com`): this repo neither starts nor ships
  one — no `.meshkore/daemon.py`, no `make meshkore` target, no port 5570.

<!-- OPERATOR_CONTENT_END -->
