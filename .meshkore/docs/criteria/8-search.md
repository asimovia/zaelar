# Criteria 8 · Search — the service

One section of the standing rules of the engine. How to read and change a line: `README.md` in this folder.

- **CRIT-S1 · A row on the results sheet is a CANDIDATE or the PAGE that lists candidates, never both.** A
 candidate names one thing and carries a datum of its own (price, rating, its own phone, a fact); a row without one
 whose title counts or ranks a category, or whose url is an article/policy page, goes to Sources with its reason
 and the reply says so. Applied once, at `present`/`append`. — since 2026-10-10 · nodes 12.1 · `search/candidacy.py`.
- **CRIT-S2 · A criterion NO row can show is said missing, never implied met.** When every row carries only a name
 and a link, the sheet's digest and `find.unshown` name the asked criteria (rating, availability, price) as not
 found. — since 2026-10-10 · nodes 12.2.
- **CRIT-S3 · The number the operator said is his; none said is undeclared.** «Las tres mejores» is three, «ponme
 veinte» twenty, «el mejor» one; an article («un piso», «a flat») and a vague quantity («a couple», «some») are no
 number, so the route carries `n_final: None` and its consumer names no number. No floor, no default, nothing about
 how many to evaluate; the research brief's breadth is the composer's (CRIT-S11). — since 2026-10-10, narrowed
 2026-11-02 · nodes 12.3, 12.8, 12.840 · `search/criteria.py`.
- **CRIT-S4 · ONE place says which search module a request goes to, and no verb table decides it.** In the
 conversation the model picks it among its DECLARED tools (`web_search` for a fact, `show_images`, `start_task` for
 listings and a deep search — a listings hunt is a worker's task whose first resource is the search service's listing
 route, `use_tool`, operator 2026-11-22: `conversation_host/declared.json`). `search/route.search_route` keeps
 the precedence for a caller that hands it answers (a sure `search_module` answer → the model's named tool → an unsure
 answer → escalate + surface → default fact), pure and without network; nothing in the product calls it today, and the
 routing bank measures it. — since 2026-10-10 (rewritten 2026-11-21, INI-078 L1) · nodes 12.4, 12.8 ·
 `search/route.py`.
- **CRIT-S5 · Every search provider is declared once, probed with one minimal real call, and reported by key
 NAME**: live · missing · exhausted · blocked · credential; a missing key is missing, never down. The use-case
 harness does not grade a batch when no provider can answer (exit 4, INFRA); the status panel shows the last probe
 and never probes on a poll. — since 2026-10-10 · nodes 12.5, 12.6, 12.9 · `search/providers/`, `search/health.py`.
- **CRIT-S14 · Reading a page has one door, `scrape.read`** — a plain GET, then the unlocker on a wall or an empty page;
 the listings read from what the page declares or carries in its script state, found by the shape of the values,
 the site's field map kept as data; one validator. `scrape/` imports none of the engine it serves. — since 2026-11-04 ·
 nodes 12.845, 12.846, 12.847, 12.848.
- **CRIT-S7 · A worker searches with `act use_tool "<query>"`** — a quoted sentence, no JSON, no file: the one form
 the confinement guard lets through — and gets the service's answer (chain dict + route + candidates + pages +
 unshown). The two fact doors of the turn call `find` too. An ADDRESS in the same form (`act use_tool
 "https://…"`) is a page READ through `scrape.read` (since 2026-11-04). No backend keeps a web tool of its own
 (Claude Code's WebSearch/WebFetch, Grok's `web_search`, Codex's native search are off), and what either door
 returns comes back neutralised under one label, `untrusted.fence_tree`. — since 2026-10-10 · nodes 12.9, 12.849
- **CRIT-S6 · The search service owes the conversation nothing.** `search/` imports, from `nucleo`, only the leaf
 helpers the whole engine shares (errors, workspace, the energy meter, lease and egress, the remote browser), and
 never `voice`, `widgets`, `server`, `memory`, `connectors` or `frontend`; what it needs from the host (status light,
 timeline) are hooks set at boot; the old `nucleo.*` import paths are aliases of the same modules. — since 2026-10-10
 (rewritten 2026-11-21, INI-078 L1) · nodes 12.8 · `search/hooks.py`.

- **CRIT-S8 · What he rules out is a DECLARED name, and a subject is his words or the brief's list.** An exclusion
 reaches the sheet as `criteria.excluded` (structured, accumulated by the `criteria` op) and rejects every row that
 names it in its title, subtitle, facts or link; a declared exclusion is never a subject. A criteria change is the
 turn's paraphrase: it adds specs, ceilings and ruled-out words, never a subject read from its capitals. A card on
 screen shows the turn the payload keys of its direct actions (`brief._payload_keys`), so the model composing the op sees `excluded`. The `criteria` action's payload DECLARES every field its handler keeps (his must-haves, preferences, what was assumed, the extra data per row, the quality bar, the goal, domain and subjects, how many to look at and how many finalists), so a call the sheet accepts is one its manifest declares — the seed of a brief and a worker's own criteria pass the same contract (node 4.740). A STANDING rule that
 rules something out is shaped once, by the shaping model, into a `rules` row `excluded: [names]` at the `search`
 scope (rows add up; anywhere else it stays a note); the sheet's door reads the rules active on its path on every
 present, append and recheck — a rule from an earlier session reaches a clean search, the sheet on screen meets it
 when written — and its rejected rows say «your rule: …». No negation verb is added to a word table for this.
 — since 2026-11-02 (the declared payload 2026-12-03) · nodes 12.835, 12.838, 4.740 · `search/category.py`, `widgets/results/category_gate.py`,
 `widgets/results/manifest.json`,
 `rules/shape.py`, `widgets/brief.py`.

- **CRIT-S9 · A row's identity is its page, and an amount is a number that ends in a digit.** Two rows are the same
 item when they share a model code under one brand, or the whole title and price on the same page (host and path; the
 query is how a list was walked); another ad page is another item. A separator left dangling («44. €») is a list
 ordinal, never an amount. — since 2026-11-02 · nodes 12.836 · `search/row_dedupe.py`, `search/candidacy.py`.

- **CRIT-S10 · The results list is a selection; the hunt's candidates are its pool.** Every row that passes the door
 stays in `pool`; a `present` sets which of them the list shows and in what order, never deletes the rest; «more»
 starts from the pool (`append {from_pool: n}`, through the same door), and a correction rules rows out of the pool
 too. An explicit empty `present` is a search that found nothing and empties both. — since 2026-11-02 · nodes 12.837
 · `widgets/results/actions.py`.

- **CRIT-S11 · Breadth is the composer's, and the harness asks whether it was enough.** The brief's
 `breadth.min_candidates` and `deliverable.n_final` are what its composer reasoned for that request and market — no
 floor, no default count, a number he said wins; caps only for cost (candidates) and sheet size (rows shown) — and the brief names the market (country, category) and its candidate `sources`; discovery
 carries the market. When a research errand ends short of its brief's target, ONE model question (brief + progress +
 sources used) answers «enough? · why · next · more sources»: not enough → one more round of the SAME errand within
 `circuit.retries`; enough, or the budget spent → delivered with the reason on the sheet's summary; the model fails →
 delivered «not judged». Delivery is never blocked. — since 2026-11-02 · nodes 12.840 · `nucleo/circuit/breadth.py`.
- **CRIT-S12 · A correction on a finished search is written, and his word reopens it.** A `criteria` change on a sheet
 whose errand is finished is written on the sheet and answers that its task has ended (`task_ended`): a widget's door
 starts no worker. His word to that task (`task_say` → `reopen.on_words`) relaunches the same errand on its sheet
 (pool, rejected, sources kept). — since 2026-12-05 (INI-083 A21; was a relaunch from the sheet since 2026-11-02) ·
 nodes 12.840 · `nucleo/circuit/reopen.py`.
- **CRIT-S13 · Media first, after the information.** The worker's brief says that, after what was asked for, the
 candidate's photo, video or graphic goes in the row wherever it exists. — since 2026-11-02 · nodes 12.840 ·
 `nucleo/workers/prompts/research.py`.

- **CRIT-S17 · An errand is bound to its row.** Every errand-scoped store (the brief first) is keyed by `runtime_ids.errand_key` — the row id, else the boot-stamped id — never the per-boot `task_id`; a brief names its errand and the judge refuses a stranger's, never relaunching blind; a relaunch reuses a brief only for the resumed row (V2-868 D1–D2) — since 2026-11-09 · nodes 2.1654, 2.1655 · `nucleo/workers/brief_store.py`, `nucleo/circuit/breadth.py`.
- **CRIT-S18 · A sign-in it cannot do is a wait, not a result.** `awaiting_login` / `blocked` parks the errand on one question through the asker, stops its worker and writes nothing to a sheet; the same row resumes on a confirmed sign-in; on the phone the line says to open the agent on a computer; «not a research» owes no results contract (V2-868 D3) — since 2026-11-09 · nodes 2.1656 · `nucleo/request/sign_in_wait.py`.
- **CRIT-S19 · A result says where it was found.** A worker's row that states data needs a url or a source the sheet knows, else it lands in Rejected with its reason (V2-868 D4) — since 2026-11-09 · nodes 4.416 · `widgets/results/provenance.py`.
- **CRIT-S20 · A fact search says whether it answered.** In answer mode a rung that brings pages and no answer does not close the chain: its rows are kept and ONE more rung is asked; if that one does not answer either, the first rows come back with the answer empty. The receipt the manager reads carries `answered`, and `answered: false` is pages found, not a failure (V2-950 A1) — since 2026-11-26 · nodes 4.661 · `search/web.py::search`, `nucleo/conversation_host/tools_read.py::_search`.
