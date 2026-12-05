---
title: Principles
updated: 2026-12-05
status: stable
---

# The base of the whole system — mechanisms, not rules

The founding statement, in short:

> We need a system that is not *trained by rote* but intelligent — one that knows what to do. Nobody can spell
> out every case one by one; that would be a pile of if-elses. The engine is an intelligent system connected to
> language models that can understand tasks, process them and make its own decisions. What it needs is not only
> that freedom but the mechanisms to understand, execute and verify, so that any kind of task is feasible for the
> agent. When something is unclear it asks the user; when the user is not there it decides, and what the user
> says becomes dynamic rules that adapt to each operator. We are building a SYSTEM, not a band of predefined
> rules or preset rails.

This is the criterion that decides whether a change belongs in this engine at all, and it outranks the
convenience of any individual fix.

## The line that actually works

«No rules» is not the rule — the destructive-action contract is a rule, and it is what keeps a bulk delete
from ever reaching the operator's real calendar. The distinction is **what the rule is about**:

| | Rail on CONSEQUENCES — a MECHANISM, keep it | Rail on JUDGEMENT — a LIMIT, remove it |
|---|---|---|
| What it constrains | what may irreversibly happen; what a door accepts; what a mandate allows | what to say, when something counts as X, how to behave |
| Effect on the model | none — it reasons freely and the engine bounds the outcome | it stops reasoning and follows the script |
| Examples here | `party.py` offers **no tools** at all; `contract.guard` refuses a destructive action with an empty selector; `book.unbook` can only unwrite the row that errand wrote; a mandate's `may` list | «don't argue»; «acknowledge in one sentence»; «if he asks X answer Y»; a verb table that decides intent |

`nucleo/errands/party.py` is the template and should be read before designing anything in this class: the
highest-consequence mouth in the engine writes to real people on the operator's real accounts, and it is
made safe **structurally** — the model returns ONE JSON object and the ENGINE executes what the mandate
allows, so a stranger's sentence cannot reach a tool because no tool is offered. Freedom of reasoning,
zero freedom of consequence. Every rail worth having has that shape.

## The three duties this puts on any change

1. **Declare capabilities, never script behaviour.** An undeclared capability is one the model narrates
   instead of using; a capability it is told it lacks is one it talks the operator out of. So say what it MAY
   do, once — and stop there. Watch for rails on judgement smuggled in as help: a sentence telling a model
   «don't argue» or «acknowledge in one sentence» inside a fix that is otherwise a mechanism.
2. **When it is not clear: ask. When nobody answers: decide, and remember what was decided.** `ask_operator`
   is the asking half. The remembering half is the rules table (`rules/`): what he answered becomes a scoped
   row (global → domain → widget → item) that the NEXT decision of the same class reads. A stated preference
   goes there, never into a prompt or a constant.
3. **A piece declares itself in general; nothing answers a case.** A widget has a declared shape: its
   `manifest.json` actions ARE its skills, its `data.py` owns its data, its store is its state. A manifest's
   guidance on its own use, a playbook of a TYPE of task and a language pack are the same thing: knowledge
   declared once by its owner and read by a general mechanism. What none of them may hold is the answer to one
   request, and what the router and the global prompt may not hold is knowledge of one piece.

## Any user, any request, any language — the engine is generic, the personalisation sits beside it

Multiple users will make multiple requests in multiple languages. The system must absorb any case; it never
channels one in particular. For any change that touches how a request is understood or carried out:

1. **The engine never knows the user; the adaptive layers do.** Everything that depends on WHO is speaking and HOW
   lives in data the engine reads, never in constants: the widget and action **aliases** (`widgets/registry`,
   the manifests), the **rules table** (`rules/`) and **memory** (his tastes, his places, his contacts). «Find me
   a restaurant» searches his city because memory says where he is, not because the code names a city. A
   threshold or a window that turns out to depend on the speaker is a candidate for that layer — until then it
   is ONE value for everyone, with its reason written next to it.
2. **Thresholds, windows and vocabularies are mechanisms, not tunings.** When a verdict floor or a recency window
   decides a case, the change is to the RULE that reads it (which readers vote, in which order, what evidence
   outvotes what), stated once and tested with variants — not a number nudged until today's turn passes.
3. **Never bound future scalability to make today work.** A widget that only answers in one language, a door that
   lists the cards it knows, a verb table that routes: each works today and closes a door tomorrow. The question
   before merging is the one the Brain Worker doctrine asks
   (`.meshkore/docs/architecture/zaelar-brain-worker-doctrine.md`): *does it work for a task nobody has written
   yet?*

## Fix the class, never the case

No fix is made for the case that failed: name the class and fix the piece that produces it, so every case of the
class gets better at once. The tests and the judge are a SAMPLE of the requests the product will meet; green on
the sample is the consequence of a sound system, never the target.

**The line between design and patch is WHERE the knowledge lives and WHO reads it.**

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

**Three tests, one line each:**

1. Change one word of the request (hotel→restaurant, Seville→Los Angeles, ES→EN). If the fix stops holding, it
   was a patch.
2. Add a new piece of the same kind. If this code has to be touched for it to work, it was a patch.
3. Is the knowledge in its owner, declared once? If it lives elsewhere, it was a patch.

When in doubt, it is a patch. Example: two notes for support were joined by comparing their words (patch); the
design is that the note's tool declares `amends: <id>` and the agent sees the notes it sent and chooses.

**How a fix is made:**

1. **Name the class before touching code.** «The sheet rejects LG rows» is a case; «the sheet's subject is read
   from capital letters» is the class. If you cannot name the class, you have not found the cause yet.
2. **Reach for structure in this order:** a verdict already paid for (the conversation model's own call, a
   question a door already asks) → a datum someone declares (a manifest action, the research brief, the connector
   catalogue) → one door / one reader that every route crosses → and only then language data, in `i18n/`, for
   every language at once.
3. **The test proves the class, not the case:** it carries at least one variant the failing case did not — the
   other language, a reworded request, another domain, an input shape nobody recorded.
4. **Forbidden, whatever the deadline:** a regex or word list added so one case passes; a case id or a fixture's
   string in product code; weakening or rewriting an assertion to go green (an assertion changes only when the
   behaviour changed on purpose, and the commit says so); growing a product word table or regex (node 7.73) or the
   count of swallowed failures (node 7.58), or raising a ceiling to hide a case. Size ceilings are different:
   they move with a declared new mechanism, the cause written beside them
   (`.meshkore/docs/architecture/zaelar-modularity.md` §8).
5. **When the structural fix does not fit,** the failure stays open: the test stays red (or `xfail` with the
   class as its reason) and the class is written down as open work. An honest red beats a patched green, which
   hides the class from the next person and from the judge.
6. **What one agent learns crosses only as a class.** A learned row is evidence on one install; it reaches other
   agents only as a structured gene (`genome/genes.py`) that names no person, site or company
   (`genome/privacy.py`) and only after the candidate generation passes the gate, the benches and the use cases
   at least as well as the current one. A learned row that names a case IS the case: the filter drops it.

**The commit and the pull request say it.** Every commit that touches product code (anything but tests and docs)
carries two lines in its message, and every pull request the same sections
(`.github/pull_request_template.md`):

    Class: <the class of failure it fixes, not the case>
    Varied: <the variant tested that the case did not have: another word, language or domain>

Enforced, not just written: `tests/infrastructure/unit/test_words_never_fix_a_case.py` (node 7.73) and
`tests/infrastructure/unit/test_a_swallowed_failure_only_gets_rarer.py` (node 7.58) — the counts only fall and
their ceilings are never raised.

## One more question before writing the change

**Is what I am adding a sentence about how to behave?** If yes, it is a rail on judgement. Delete it and find
the mechanism it was standing in for.
