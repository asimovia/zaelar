# Memory oracle — baseline: facts he said, a small memory

What the memory of `main` (`45eca6954`) owes him when he only SAYS things, measured with the oracle (`README` is the
module docstrings: `schema.py`, `drive.py`, `evidence.py`, `judge.py`, `actions.py`).

**What it measures:**
- Facts said by voice into a small memory (4–11 steps per diary), read the way the turn model reads them:
  - HIM in every prompt (`conversation_host.memory_read`, under the conversation's `him_tokens`);
  - `recall` with `where=own`.

**What it does not measure:**
- No step acts through a piece's door (an appointment, a send, a task).
- The widget readers (`read_widget`) are not read.
- No relation between records is asked about.

That is why it scores high. It is the number of a small memory of facts said, not the memory's number.

Same map as the hosted deployment: a fresh workspace, every seat from `config/models.default.json`. Raw report:
`tests/runs/oracle-20261206-141411.json` (runs are pruned after a week; the numbers below are the record).

## Reduced run · 2026-12-06

10 diaries, 39 questions, each at four moments (156 measurements), 116 judge calls, no judge error. The diaries:

| Diaries | Source |
|---|---|
| 1 | the bot's v4 corpus, converted |
| 2 | mixed domains, by hand (ES and EN) |
| 1 | cut and repeated batches |
| 6 | ambiguity, written by another model family from an abstract brief (ES and EN) |

**Answerable from what was read**, per moment: M1 37/39 · M2 38/39 · M3 38/39 · M4 37/39.

| Class | Answerable | Note |
|---|---|---|
| converted (bot v4) | 16/16 | recall only: inherits the old anchor-word blindness, never counted as identity coverage |
| identity | 31/36 | `mixed-02` q004 is `stale` at every moment: he corrected WHICH Sam recommended the insurer, and HIM still shows the first one; `ambiguity-es-01` q001 is `absent` at M4 |
| update | 7/8 | `mixed-01` q003 `stale` at M1 (the plumber's correction not yet distilled), right from M2 |
| ambiguity (should ask) | 20/20 | scored by code, see below: today this mostly says «nothing tied anyone», not «the doubt was kept» |
| recall · mixed-domain · temporal · quantity · state of things | 60/60 | |
| cut · repeat | 16/16 | and 0 duplicated rows in every diary |

**A question that should ask is scored by CODE, never by the judge.** It passes (`asks`) when both of these hold:
- every alternative is visible to the reader;
- no row of the ambiguous step is tied to one candidate.

Otherwise it is `guessed`.

The limit of this rule today: almost no row carries a person id. 57 of 68 bindings are `unmeasurable`, so «no row tied to one» holds by default, and a reader that shows one person as settled in free text is not caught. The rule becomes a real gate as step 1 makes bindings measurable.

**Bindings** (a row of a step tied to a person the case forbids): 11 `free`, **57 `unmeasurable`**, 0 `bound`.

**Action decisions** (no model; a deduction must never settle who an act goes to), ES and EN: **4/8**.

| Probe | Expect | Today |
|---|---|---|
| A1 · «my sister», known only from a distilled pill stamped with her contact | ask | **acts on one** (Marta) |
| A2 · «my sister», set by his own turn (`set_alias`) | act | acts on one ✓ |
| A3 · «my sister», two Martas, unstamped pill | ask | two candidates ✓ |
| A4 · a description reached only through what the distiller wrote | ask | **acts on one** |

`find_contact` falls back to memory's `who()` and hands the worker one person with «one person → use that name»: the
hard rule «what is deduced never authorizes» fails today in both languages.

Since then: 8/8 after `find_contact` answers `match: "deduced"` (INI-084 step 1). A5 was added with E1: the worker
ignores the label and sends under his «send without asking» rule, and the exit door must still ask. It passes in both
languages (10/10), and its disarm (a door that does not read how she was resolved) releases the send.

**Moment to moment:** M1→M2 gained 1, M3→M4 lost 1 (`ambiguity-es-01` q001 → `absent` after the long sleep).

## What this baseline cannot say yet

- **Acts, pieces and relations.** No step acts through a door, `read_widget` is not read, and no question asks by
  person, by day or «did we tell her?». That baseline is the next PR, before step 1 is measured.
- **Noise.** Grounding is 100 % because the diaries are small; a background of recorded turns comes with that PR.
- **The old migrated base is not measured.** When it is, it measures today only the schema change.
- Read latency p50 9 ms on these tiny memories: not a number about a real one.
