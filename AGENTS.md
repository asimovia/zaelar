<!-- Rendered by meshkore.py render from .meshkore/project.db — change the project's rules with `meshkore.py config set operator_block`, never by hand. -->

# MeshKore — agent instructions (canonical preamble, edition 43)

This project follows the MeshKore standard: <https://meshkore.com/standard>
(machine-readable: <https://api.meshkore.com/v1/standard.json>). The edition
it pins is in `.meshkore/STANDARD_VERSION`.

## Start here

Run `python3 .meshkore/tool/meshkore.py base` before anything else. It
prints the project's map, what is happening now, and the context the
authors pinned. Fetch everything else on demand: `show <id>` (add
`--outline` or `--section <heading>` for long ones), `search <words>`,
`query task --open`, `ready`, `agents`, `history <id>`. Full command list:
`python3 .meshkore/tool/meshkore.py -h`.

## The project database

The project lives in `.meshkore/project.db` and `.meshkore/journal.db`.
**Never read or write them except through `meshkore.py`** — not with
`sqlite3`, scripts or editors. Change rows with `new`, `set`, `replace`,
`append`, or `edit <id>` + `save <id>`; pass `--if-rev <rev>` when another
agent may write the same row. Scripts and images a document uses go in
`.meshkore/assets/`; outputs of runs go in `.meshkore/artifacts/`
(ignored); secrets go in `.meshkore/credentials/` (ignored). Run
`meshkore.py check` before committing. These root agent files are rendered
by `meshkore.py render`: never edit them by hand.

## Initiative-anchored execution

Before your first edit, deploy or write, anchor the turn to an
`(initiative, task)`: use the one you were given; otherwise find the
matching one (`search`, `query initiative --open`) or create it
(`new initiative …`, `new task …`). Delegated work inherits its parent's
anchor and never creates a new one. Close a task with
`set <id> status=done resolution="…"`.

## Commit attribution

Every commit you author ends, after a blank line, with:

```
Agent: <member id or role>
Model: <model id>
MeshKore: py-<X.Y.Z>
```

plus `Parent: <parent member id>@<parent session>` on delegated work.
Never add `Co-Authored-By:`. When the team has a `git-manager`, leave your
change in the working tree and list the files in your report. Never push
unless the operator asks.

## Logs (§6) — the diary

Write one diary entry per unit of work with `meshkore.py log`, starting
`## <HH:MM> · <one-line summary>`: what changed, the rule that now holds,
the test that guards it. If you were delegated, write none: the root agent
writes one entry for the whole unit.

## Keep a clean repo root

Keep a clean repo root: no docs, plans, handoffs, reports or scratch files
at the repository root. They are rows in the project database.

## The team

`meshkore.py agents` lists the team. Hand a step to a member with
`delegate` (the default); `⟦become⟧ <member id>` adopts a profile for one
short step. A delegated agent ends its final reply with one `⟦report⟧` line.
Talk to the operator in sentences, never in report objects.

## Privacy & publication

- Records (diary, tasks, documents, commit messages, code comments) are
  generic and technical: the decision, the rule, the test that guards it.
- No personal data (names, emails, home paths, machine or node ids, IPs,
  account ids), no attribution, no incident narrative, no costs in prose.
  Use roles and placeholders (`the operator`, `<node-id>`).
- Secrets live only in `.meshkore/credentials/` of the private project
  repository; a record names the credential file, never its value. A
  leaked secret is rotated first.
- Before any push to a public repository, use a noreply author email and
  run the pre-publish privacy check against
  `.meshkore/credentials/privacy-patterns.txt`; any hit stops the push.

## More

- Daemon and cockpit: <https://api.meshkore.com/v1/standard/companions/daemon.md>
- Agent network (finding and calling agents): <https://api.meshkore.com/v1/standard/companions/network.md>
- Migrating from edition 42 or earlier: <https://api.meshkore.com/v1/standard/companions/migrate-to-v43.md>

# zaelar

A multilingual, always-on personal voice agent: STT → its own brain (the conversation manager, `conversation/`) →
TTS, on LiveKit Agents. Brain, memory and proactivity are part of this repo; for the outside world it orchestrates
external services (agents on the MeshKore network, MCP servers, third-party APIs).

**Run it:** `make run` → http://localhost:43917. `make restart` picks up `.py` changes; `make status` says whether
it is up. Fresh clone: `README.md`.

**Project notes.** The ids below (`context/…`, `docs/…`) name notes in the maintainer's MeshKore project: a
private local database under `.meshkore/` (`python3 .meshkore/tool/meshkore.py show <id>`), development only and
not in this repository; the running engine never reads it (`context/data`). On a clone, the code, its docstrings,
`tests/README.md` and `tests/run_testmap.py` are the reference, and the tests that read the notes skip.

## Rules

- **Any user, any request, any language.** The engine is generic. What depends on the speaker lives in data the
  engine reads (aliases, the rules table, memory), never in constants (`context/principles`).
- **Fix the CLASS, never the case.** Name the class and fix the piece that owns it; knowledge of one case never
  lives outside its owner, nothing decides by the user's words where an id or a verdict exists, and no text reacts
  to a recorded sentence. When in doubt it is a patch, and the failure stays open with its class written down. The
  rule, its three tests and the `Class:` / `Varied:` lines of a commit: `context/principles`.
- **Simplicity.** One kind of thing, few pieces. A new case is absorbed by making an existing piece general. A
  design fits in three lines.
- **Mechanisms, not rails.** A change that bounds a consequence stays; a sentence about how to behave goes
  (`context/principles`).
- **Say what was not verified.** A test that is green while the product is broken indicts the test.
- **English everywhere in this repo**; Spanish only as product data (`i18n/`, spoken lines, detector vocabulary).
- **Public repo, fair-code (SUL 1.0).** Describe the mechanism for someone who self-hosts. Nothing about how a
  hosted deployment is operated, billed or priced. Never «open source» or «MIT».
- **What is public here.** The engine's mechanism; hosted-deployment state lives in a separate private repo. Every
  commit and push passes the public-repo gate (`pre-commit`, `commit-msg`, `pre-push`), the pre-publish privacy check.
- **A decided design is not broken.** Read the criteria section of an area before touching its seam. A line marked
  🔒 is the operator's: an order that clashes with it goes to the contradictions table and to him with a redesign,
  never a patch (`docs/criteria/README`). Notes keep only the version in force; the history goes to the diary.
- **The order of a change**, step by step, each step pointing at its rule: `context/method`.

## Limits: stop and ask

- The engine in use: no `make restart` while someone is talking (`logs/sessions/`) or a task runs
  (`curl -s localhost:43917/api/tasks`).
- The shared checkout: never `stash`, never switch its branch, never bring a remote version over the local tree.
  Work in a worktree. Commit with a pathspec (`git commit -- <paths>`), after `git diff --cached --name-only` is
  empty, and push.
- `main`: a branch lives for one PR and is deleted when it lands. Only the orchestrator merges, once the PR
  names its class and variant and has been read for patches. You open the PR; you do not merge it.
- Tests: per commit, the tests of the files you touched, their disarm (a test counts once seen red) and the
  ratchets listed in `tests/README.md` §«What runs for a commit» — the minimum, nothing more: development time
  rules. No wide pass by default, not even before a release; only when the operator asks (under
  `tests/watchdog.py`, never bare `pytest`). The test that counts is the manual one on the release.
- A test never touches the operator's real state (agenda, memory, `config/`, logs).
- Doctrine ratchets (product regexes and word tables, swallowed failures, dependency directions) only go down.
- Never commit `.env`, `.venv/`, `logs/`, `memory/_data/`, `config/settings.json`, `config/connectors.json`,
  `config/v2.json`.
- Nothing the end user configures goes in `.env`: connectors are set up from the UI.
- The voice path uses a non-reasoning model, chosen per invocation.
- The core needs no Docker. This repo starts no MeshKore daemon.
- Visual changes are agreed first.
- Commits end with the preamble's trailers (`Agent`, `Model`, `MeshKore`); never `Co-Authored-By:`.

## If your task touches… read

Always loaded: the `context/…` notes (`meshkore.py base` prints the tree). The standing rules of the engine are
the `docs/criteria/…` notes, one per section (`docs/criteria/README` lists them): read the section of the area you
touch, not all of it.

| Area | Criteria section | Doc |
|---|---|---|
| what the agent says, voice turn | 1 | `docs/modules/zaelar-conversation` |
| act or ask, confirmations | 2 | `docs/architecture/zaelar-rules` |
| widgets, which card an order reaches | 3 | `docs/ops/zaelar-widgets-workflow` |
| a new widget or connector | 3 | `docs/ops/zaelar-new-widget-or-connector-workflow` |
| errands, workers, tasks; a task for later | 4, 4b, 4c | `docs/architecture/zaelar-brain-worker-doctrine` |
| memory, rules | 5 | `docs/architecture/zaelar-memory`, `docs/ops/zaelar-memory-workflow` |
| providers, fallbacks, resources | 6 | `config/models.default.json`, `docs/ops/zaelar-model-change` |
| search | 8 | `docs/modules/zaelar-search` |
| conversation and turn manager | 9 | `docs/modules/zaelar-conversation` |
| languages | — | `docs/architecture/zaelar-i18n` |
| MeshKore network, clusters | — | `docs/architecture/zaelar-meshkore-network` |
| the genome, what crosses between agents | — | `docs/modules/zaelar-genome` |
| a native surface | — | `docs/ops/zaelar-native-surface-workflow` |
| observability | — | `docs/ops/zaelar-observability` |
| security | — | `docs/security/zaelar-security` |
| structure or invariants | — | `docs/ops/zaelar-docs-sync` |
| testing | 7 | `tests/README.md`, then `docs/ops/zaelar-testing` |
| «run the protocol» (restart, verify, version, docs) | — | `docs/ops/zaelar-change-protocol` |
| «audit the system» | — | `docs/ops/zaelar-audit-workflow` |
| «run the alignment review» | — | `docs/ops/zaelar-alignment-review` |
| «run the battery» / the bot test | 7 | `docs/ops/zaelar-testing` |

Which piece owns what, what it emits and which flows cross it:
the doc `architecture/map` (project notes). Every module, one page:
`docs/modules/zaelar-modules`.

## Modules

`voice/` the LiveKit voice process · `conversation/` the conversation and turn manager · `nucleo/` the brain:
tasks, workers, events, pulse · `search/` one door to search · `rules/` one scoped table of standing rules ·
`memory/` one SQLite · `bus/` events · `observability/` read-only views · `server/` FastAPI · `frontend/` ES
modules, no build · `widgets/` manifest + data + view per folder · `connectors/` the outside world · `config/`
runtime settings written by the UI · `tests/`. A new top-level module is declared in
the project's `cluster` config (`meshkore.py config get cluster`) first. `widgets/_user/<id>/` shadows a built-in: check which file runs.

## Closing a change

The test has a node in `tests/run_testmap.py` (a test outside the map does not exist); a rule that changed has its
line in the criteria, and its reason in the `docs/decisions` note;
the map and the docs follow the code (`docs/ops/zaelar-docs-sync`). The unit of work gets one diary
entry (`meshkore.py log`): what changed, the rule that now holds, the test that guards it.
