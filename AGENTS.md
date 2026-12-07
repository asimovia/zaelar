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
   children's reports; if you WERE delegated, you write none. Each
   entry says what changed, the rule that now holds and the test that
   guards it, written to "Privacy & publication" below (v42).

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

## Privacy & publication (mandatory, §44–§45, v42)

These rules apply to everything you write into the project and to every
push. An operator block may add to them; it never relaxes them.

1. **Write records generically.** Diary, tasks, initiatives, context,
   docs, commit messages and code comments use plain technical language
   and record **the decision, the rule or invariant, and the test that
   guards it**. Vendor and service names are fine.
2. **No personal data, no attribution, no saga.** Never write people's
   names, emails, phones, home paths, machine or node ids, IPs or internal
   account ids; never who asked for or complained about what, or quoted
   feedback from named people; never incidents as narrative, struggles,
   costs and budgets, or launch pressure. Use roles ("the operator",
   "a user", "worker PC", "head-capable Mac") and placeholders
   (`<node-id>`, `<account-id>`).
3. **Secrets only in the private project repo.** Project state
   (`.meshkore/`: context, roadmap, team, log, credentials) lives in a
   private repo; a record names a credential file, never its value. Real
   allow-lists, keys and node lists go in gitignored files with a committed
   `*.example` twin.
4. **Public repos get sanitised content only.** Commit with a noreply
   author email, and run the pre-publish privacy check (§45.4, against
   `.meshkore/credentials/privacy-patterns.txt`) before every push to a
   public repo; any hit stops the push. On a leak: rotate the secret
   first, then mirror-backup, `git filter-repo`, and ask the host to purge
   `refs/pull/*` (§45.6).
5. **Keep a clean repo root.** No docs, plans, handoffs, reports or
   scratch files at the repo root; they go under `.meshkore/`
   (`context/`, `docs/`, `modules/`, `roadmap/`).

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
  project better than MeshKore does) — except for "Privacy &
  publication" and the other §17.7 required rules, which it can extend
  but never relax.

---

*Standard §17 — mandated as of v18, 2026-06-09. Updated alongside
every standard bump that touches agent-side conventions.*

<!-- MESHKORE_PREAMBLE_END -->

<!-- OPERATOR_CONTENT_BEGIN — this is your project. Edit freely. -->
# zaelar

A multilingual, always-on personal voice agent: STT → its own brain («Colmena», `nucleo/`) → TTS, on LiveKit
Agents. Brain, memory and proactivity are part of this repo; for the outside world it orchestrates external
services (agents on the MeshKore network, MCP servers, third-party APIs).

**Run it:** `make run` → http://localhost:43917. `make restart` picks up `.py` changes; `make status` says whether
it is up. Fresh clone: `README.md`.

## Rules

- **Any user, any request, any language.** The engine is generic. What depends on the speaker lives in data the
  engine reads (aliases, the rules table, memory), never in constants (`.meshkore/context/principles.md`).
- **Fix the CLASS, never the case.** Name the class and fix the piece that owns it; knowledge of one case never
  lives outside its owner, nothing decides by the user's words where an id or a verdict exists, and no text reacts
  to a recorded sentence. When in doubt it is a patch, and the failure stays open with its class written down. The
  rule, its three tests and the `Class:` / `Varied:` lines of a commit: `.meshkore/context/principles.md`.
- **Simplicity.** One kind of thing, few pieces. A new case is absorbed by making an existing piece general. A
  design fits in three lines.
- **Mechanisms, not rails.** A change that bounds a consequence stays; a sentence about how to behave goes
  (`.meshkore/context/principles.md`).
- **Say what was not verified.** A test that is green while the product is broken indicts the test.
- **English everywhere in this repo**; Spanish only as product data (`i18n/`, spoken lines, detector vocabulary).
- **Public repo, fair-code (SUL 1.0).** Describe the mechanism for someone who self-hosts. Nothing about how a
  hosted deployment is operated, billed or priced. Never «open source» or «MIT».
- **What is public here.** This repo and its `.meshkore/` are public by design: they hold the engine's mechanism
  (architecture, modules, criteria, roadmap of the engine). Business and hosted-deployment state lives in a separate
  private repo. The pre-publish privacy check of this project is the public-repo gate (`pre-commit`, `commit-msg` and
  `pre-push` hooks); every commit and push passes it.
- **The order of a change**, step by step, each step pointing at its rule: `.meshkore/context/method.md`.

## Limits: stop and ask

- The engine in use: no `make restart` while someone is talking (`.meshkore/logs/sessions/`) or a task runs
  (`curl -s localhost:43917/api/tasks`).
- The shared checkout: never `stash`, never switch its branch, never bring a remote version over the local tree.
  Work in a worktree. Commit with a pathspec (`git commit -- <paths>`), after `git diff --cached --name-only` is
  empty, and push.
- `main`: a branch lives for one PR and is deleted when it lands. Only the orchestrator merges, once the PR
  names its class and variant and has been read for patches. You open the PR; you do not merge it.
- Tests: per commit, the tests of the files you touched, their disarm (a test counts once seen red) and the
  ratchets listed in `tests/README.md` §«What runs for a commit». A wide pass runs once per release candidate,
  launched by the orchestrator, under `tests/watchdog.py`, never bare `pytest`.
- A test never touches the operator's real state (agenda, memory, `config/`, logs).
- Doctrine ratchets (product regexes and word tables, swallowed failures, dependency directions) only go down.
- Never commit `.env`, `.venv/`, `logs/`, `memory/_data/`, `config/settings.json`, `config/connectors.json`,
  `config/v2.json`.
- Nothing the end user configures goes in `.env`: connectors are set up from the UI.
- The voice path uses a non-reasoning model, chosen per invocation.
- The core needs no Docker. This repo starts no MeshKore daemon.
- Visual changes are agreed first.
- Commits end with a `Co-Authored-By:` trailer naming the agent that wrote the change. No other trailer is
  required here.

## If your task touches… read

Always loaded: `.meshkore/context/` (`_index.yaml` is the tree). The standing rules of the engine are
`.meshkore/docs/criteria/`, one file per section (`README.md` there lists them): read the section of the area you
touch, not all of it.

| Area | Criteria section | Doc |
|---|---|---|
| what the agent says, voice turn | 1 | `.meshkore/docs/modules/zaelar-conversation.md` |
| act or ask, confirmations | 2 | `.meshkore/docs/architecture/zaelar-rules.md` |
| widgets, which card an order reaches | 3 | `.meshkore/docs/ops/zaelar-widgets-workflow.md` |
| a new widget or connector | 3 | `.meshkore/docs/ops/zaelar-new-widget-or-connector-workflow.md` |
| errands, workers, tasks | 4, 4b | `.meshkore/docs/architecture/zaelar-brain-worker-doctrine.md` |
| memory, rules | 5 | `.meshkore/docs/architecture/zaelar-memory.md`, `.meshkore/docs/ops/zaelar-memory-workflow.md` |
| providers, fallbacks, resources | 6 | `config/models.default.json`, `.meshkore/docs/ops/zaelar-model-change.md` |
| search | 8 | `.meshkore/docs/modules/zaelar-search.md` |
| conversation and turn manager | 9 | `.meshkore/docs/modules/zaelar-conversation.md` |
| languages | — | `.meshkore/docs/architecture/zaelar-i18n.md` |
| MeshKore network, clusters | — | `.meshkore/docs/architecture/zaelar-meshkore-network.md` |
| the genome, what crosses between agents | — | `.meshkore/docs/modules/zaelar-genome.md` |
| a native surface | — | `.meshkore/docs/ops/zaelar-native-surface-workflow.md` |
| observability | — | `.meshkore/docs/ops/zaelar-observability.md` |
| security | — | `.meshkore/docs/security/zaelar-security.md` |
| structure or invariants | — | `.meshkore/docs/ops/zaelar-docs-sync.md` |
| testing | 7 | `tests/README.md`, then `.meshkore/docs/ops/zaelar-testing.md` |
| «run the protocol» (restart, verify, version, docs) | — | `.meshkore/docs/ops/zaelar-change-protocol.md` |
| «audit the system» | — | `.meshkore/docs/ops/zaelar-audit-workflow.md` |
| «run the alignment review» | — | `.meshkore/docs/ops/zaelar-alignment-review.md` |
| «run the battery» / the bot test | 7 | `.meshkore/docs/ops/zaelar-testing.md` |

Which piece owns what, what it emits and which flows cross it:
`.meshkore/docs/architecture/zaelar-architecture-map.json`. Every module, one page:
`.meshkore/docs/modules/zaelar-modules.md`.

## Modules

`voice/` the LiveKit voice process · `conversation/` the conversation and turn manager · `nucleo/` the brain:
tasks, workers, events, pulse · `search/` one door to search · `rules/` one scoped table of standing rules ·
`memory/` one SQLite · `bus/` events · `observability/` read-only views · `server/` FastAPI · `frontend/` ES
modules, no build · `widgets/` manifest + data + view per folder · `connectors/` the outside world · `config/`
runtime settings written by the UI · `tests/`. A new top-level module is declared in
`.meshkore/public/cluster.yaml` first. `widgets/_user/<id>/` shadows a built-in: check which file runs.

## Closing a change

The test has a node in `tests/run_testmap.py` (a test outside the map does not exist); a rule that changed has its
line in the criteria, and its reason in the local `.meshkore/docs/decisions.md` (gitignored; absent on a clone);
the map and the docs follow the code (`.meshkore/docs/ops/zaelar-docs-sync.md`). The unit of work gets one diary
entry in `.meshkore/log/<YYYY-MM-DD>.md`: what changed, the rule that now holds, the test that guards it.

<!-- OPERATOR_CONTENT_END -->
