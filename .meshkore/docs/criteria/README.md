# Criteria — the standing rules of the engine

**What this is.** The rules the engine obeys TODAY, one line each, and nothing else: no history, no incident
narrative, no superseded version. When a rule changes, its line changes here and the old text is gone — the
story of how it changed is the diary's job (`.meshkore/docs/decisions.md`, then `decisions-archive.md`). The
diary is local-only (gitignored): on a clone it does not exist, and this folder is the whole public canon.

**How to use it.** One file per section. Read the section of the area you touch, not all of them; the table in
`CLAUDE.md` maps an area to its section.

| Section | File | Criteria |
|---|---|---|
| 1 · What the mouth says (voice) | `1-voice.md` | 22 |
| 2 · Consent — act or ask | `2-consent.md` | 39 |
| 3 · The canvas — whose card, what runs | `3-canvas.md` | 60 |
| 4 · Errands and workers | `4-errands-and-workers.md` | 49 |
| 4b · A task | `4b-tasks.md` | 24 |
| 5 · Memory and rules | `5-memory-and-rules.md` | 18 |
| 6 · Resilience | `6-resilience.md` | 51 |
| 7 · Working here | `7-working-here.md` | 10 |
| 8 · Search — the service | `8-search.md` | 18 |
| 9 · The conversation and turn manager | `9-conversation.md` | 22 |

**How to read a line.** `CRIT-<group><n>` · the rule · `— since <date> · nodes <ids>` where the ids are nodes
of `tests/run_testmap.py` that guard it, and, when it helps, the code seam that implements it. A line marked
`⚠ sin test` ("no test yet") names a rule no node guards yet; it is a debt, not a decoration.

**How to change one.** Edit the line in its section file (never append a second line on the same topic, in this
file or another), move the date, cite the node of the test that proves the new behaviour, and write the WHY as a
diary entry. The ratchet (`tests/infrastructure/unit/test_the_criteria_are_one_and_current.py`) reads every
section file: it keeps every line dated and tested, every id unique across the folder, and the contradictions
table below empty.

**The base, above all of these:** `.meshkore/context/principles.md` — mechanisms, not rules. A change that
bounds a CONSEQUENCE is a mechanism and stays; one that bounds JUDGEMENT is a rail and goes. Every criterion
is the first kind, or it names the mechanism that replaced the second.

## Contradicciones (contradictions — this table must stay empty)

| topic | rule A | rule B | winner |
|---|---|---|---|
