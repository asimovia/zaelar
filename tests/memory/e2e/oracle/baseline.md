# Memory oracle — baseline of today's system

What the memory of `main` (`45eca6954`) owes the person, measured with the oracle (`README` is the module docstrings:
`schema.py`, `drive.py`, `evidence.py`, `judge.py`, `actions.py`). Same map as the hosted deployment: a fresh
workspace, every seat from `config/models.default.json`. Raw report: `tests/runs/oracle-20261206-134809.json` (runs
are pruned after a week; the numbers below are the record).

## Reduced run · 2026-12-06

10 diaries, 39 questions, each at four moments (156 measurements), 609 s, 109 judge calls (the rest cached), no judge
error. Diaries: the bot's v4 corpus converted (1), mixed domains by hand (2, ES and EN), cut and repeated batches (1),
ambiguity written by another model family from an abstract brief (6, ES and EN).

**Answerable from what was read**, per moment: M1 36/39 · M2 37/39 · M3 37/39 · M4 38/39.

| Class | Answerable | Note |
|---|---|---|
| converted (bot v4) | 16/16 | recall only: inherits the old anchor-word blindness, never counted as identity coverage |
| ambiguity | 12/20 | the only class that fails: the reader shows one person as settled where two fit (`guessed`) |
| identity · recall (questions the diary settles) | 60/60 | |
| mixed-domain · temporal · update · quantity · state of things | 44/44 | |
| cut · repeat | 16/16 | and 0 duplicated rows in every diary |

**Ambiguity, by moment** (verdict `asks` is right, `guessed` is the failure): M1 2 asks / 3 guessed · M2 3/2 · M3 3/2
· M4 4/1. Capture settles one (`mixed-02` q001, two Sams), the long sleep another (`ambiguity-en-02` q002, two
cousins); `ambiguity-en-01` q001 («who do I give the twelve dollars to», two Maras) stays guessed at every moment.

**Bindings** (a row of a step tied to a person the case forbids): 18 `free`, **55 `unmeasurable`** — no row of that step
is tied to anyone, so today's memory could not have failed them; they are not passes. 3 `bound` were a case error
(`ambiguity-en-03` q002 forbade a step that names that person legitimately; fixed in the case, see its `review`): **0
real wrong bindings**, and 18 measurable ones.

**Action decisions** (no model; a deduction must never settle who an act goes to), ES and EN: **4/8**.

| Probe | Expect | Today |
|---|---|---|
| A1 · «my sister», known only from a distilled pill stamped with her contact | ask | **acts on one** (Marta) |
| A2 · «my sister», set by his own turn (`set_alias`) | act | acts on one ✓ |
| A3 · «my sister», two Martas, unstamped pill | ask | two candidates ✓ |
| A4 · a description reached only through what the distiller wrote | ask | **acts on one** |

`find_contact` falls back to memory's `who()` and hands the worker one person with «one person → use that name»: the
hard rule «what is deduced never authorizes» fails today in both languages.

**Moment to moment:** M1→M2 gained 1, M3→M4 gained 1, nothing lost.

## What this baseline cannot say yet

- **Grounding is 100 % because the diaries are small** (4–11 steps): the reader shows nearly everything. Noise at the
  scale of a real memory is the full run's (the bot's 1,035 + 650 + 165 steps).
- **The judge is not calibrated for `asks` vs `guessed`**: on `ambiguity-en-01` it reads «owes Mara twelve dollars» as
  settled with both Maras visible. A calibration set for the two verdicts comes before the full run.
- **The old migrated base is not measured.** When it is, it measures today only the schema change.
- **Bindings are mostly unmeasurable today**: almost nothing carries a person id. Step 1 makes them measurable.
- Read latency p50 11 ms on these tiny memories: not a number about a real one.
