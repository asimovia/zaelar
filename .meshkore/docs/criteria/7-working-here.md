# Criteria 7 · Working here

One section of the standing rules of the engine. How to read and change a line: `README.md` in this folder.

- **CRIT-W1 · Mechanisms, not rules.** A change that bounds a CONSEQUENCE stays; one that bounds JUDGEMENT is
 removed; a sentence about how to behave is a rail — delete it and find the mechanism it stood for. — since
 2026-09-15 · nodes 7.32 · `.meshkore/context/principles.md`.
- **CRIT-W2 · English everywhere inside `engine/`** — code, tests, logs, docs, commits; product data in the
 user's language; the module logs in the operator's; Castilian comment lines only shrink. — since 2026-10-01 ·
 nodes 7.60.
- **CRIT-W3 · Never restart with someone inside or an errand alive** (recent `transcript`/`brain` events, or a
 non-empty `/api/tasks`). — since 2026-09-15 · ⚠ sin test.
- **CRIT-W4 · Commit with pathspec after `git diff --cached --name-only` is empty; push after every commit;
 never rewrite pushed `main` for an attribution; never touch another session's uncommitted work.** — since
 2026-08-20 · ⚠ sin test.
- **CRIT-W5 · A wide pass runs under `tests/watchdog.py`, never bare `pytest`**; while iterating, the touched
 file and its DISARM; a test is not a test until seen red; a disarm that stays green accuses the TEST; the
 harness clears `__pycache__` on restore. — since 2026-09-20 · nodes 7.53.
- **CRIT-W6 · A test never touches the operator's real state** (the root `conftest.py` sandbox, which pins
 `ZAELAR_WORKSPACE` and fails BY NAME the test after which his consent/style/library config changed); a red that
 does not reproduce alone is contamination, not a bug; no real identity sits in a tracked file; every connector token store follows
 `ZAELAR_WORKSPACE`, so an isolated engine never holds his tokens. — since 2026-09-30 · nodes 3.94, 3.115, 7.10, 7.55.
- **CRIT-W7 · A test outside the map does not exist**; every mechanism ships with its node; a node whose file is
 gone is red, and a file answers one deterministic node. — since 2026-09-30 · nodes 7.32, 7.56.
- **CRIT-W8 · Public and private.** `engine/` describes mechanism, never product; development history and
 planning are not published (planning notes, module logs, test reports stay local and untracked). — since 2026-10-01 · nodes 7.60.
- **CRIT-W10 · Fix the class, never the case.** A red test or a judge finding is the SYMPTOM of a class; the fix is
 named by the class it closes and its test carries a variant the failing case did not (the other language, a reworded
 request, another domain). Never: a word, regex or literal so one recorded case passes; a test id or a fixture's
 string in product code; an assertion weakened to go green (it changes only when the behaviour changed on purpose,
 said in the commit); a ratchet ceiling raised. Reach, in order: a decision already made (the model's own call, a
 declared answer) → a declared datum (manifest, worker brief, catalogue) → a structure (one door, one reader) →
 language data in `i18n/`. Too big for the batch: the test stays RED and the class is tracked as open work — an honest
 red beats a patched green. Product regexes and word tables only shrink. — since 2026-10-19 (rewritten 2026-11-21,
 INI-078 L1) · nodes 7.73 · `.meshkore/context/principles.md` §«Fix the class».
- **CRIT-W9 · Closing a batch:** the node in the map, the WHY in the diary, the operator's words in the module
 log — and a line HERE only when a rule changed. — since 2026-09-29 · ⚠ sin test.
