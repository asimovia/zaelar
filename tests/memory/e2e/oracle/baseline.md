# Memory oracle — baseline: facts he said, a small memory

What the memory of `main` (`45eca6954`) owes him when he only SAYS things, measured with the oracle (`README` is the
module docstrings: `schema.py`, `drive.py`, `evidence.py`, `judge.py`, `actions.py`).

**What it measures:**
- Facts said by voice into a small memory (4–11 steps per diary), read the way the turn model reads them:
  - HIM in every prompt (`conversation_host.memory_read`, under the conversation's `him_tokens`);
  - `recall` with `where=own`.

**What the first run did not measure** (the reduced run below): no step acted through a piece's door, the widget
readers were not read, and no question asked by person, by day or «did we tell her?». That is why it scored high.
Those are measured in «Acts, pieces and noise» further down.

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
| identity | 31/36 | `mixed-02` q004 is `stale` at every moment. It is a WRONG binding, not a failed correction: he said «Sam from work» recommended the insurer, and memory stored it on the neighbour; the case has no correction step. `ambiguity-es-01` q001 is `absent` at M4 |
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

## Acts, pieces and noise · 2026-12-06 (B1 + B2)

Two diaries where every step ACTS through a piece (`acts-es-01`, `acts-en-01`): two appointments and a task through
the conversation's widget door, and four sends with the connector's four endings (sent, failed, queued, sent to another
chat). Questions by person (asked with another word than the stored one: «almuerzo» for «comida», «eating» for
«lunch»), by day, and «did we tell her?». Six moments: M1–M4 as before, M5 ten days later, M6 forty days later. Each
diary is run twice: clean, and over a background of 451 recorded turns (B2, below). 16 questions × 6 moments per pass.
Raw reports: `tests/runs/oracle-20261206-161130.json` (acts) and `oracle-20261206-162034.json` (recount of the
reduced set). 467 judge calls in all, no judge error.

**Memory alone** (the number) and **with the pieces beside it** (the ceiling: OPEN, DAYS, and `read_widget` answering
the question), answerable per class over the six moments:

| Class | Clean · memory | Clean · with pieces | Noise · memory | Noise · with pieces |
|---|---|---|---|---|
| person (agenda + task, another word) | 24/24 | 24/24 | 24/24 | 24/24 |
| day | 24/24 | 24/24 | 23/24 | 24/24 |
| told («did we tell her?») | **12/48** | **12/48** | **12/48** | **13/48** |

**Told fails, and the pieces do not help.**
- Only «sent» passes (12/12). It passes because his words and our «Sending it» read as a yes, not because anything
  records the outcome.
- A failed, a queued and a misdelivered send look exactly like a sent one: 0/36 by memory, 1/36 with pieces.
- `read_widget` on messaging answers with the person's card, never with what was sent to her.
- After the sleeps the ES diary shows «Jordi was notified» for the send that FAILED (`stale` at M4–M6). The request
  became a fact.

**Person and day pass from memory alone,** even at 40 days. His words and the distilled rows carry the meeting and
the task, and nothing yet tests a relation the words do not say. Over noise, one day question (`acts-en-01` q004 at
M6) reads an old line from the background as a later change; the agenda read repairs it.

**A misdelivered echo settles her send as sent.** The outbox settles by the order's ref, not by the chat the echo
names. An echo for Nora's chat marks the send to Hannah as `sent`.

**The send road, measured from the worker's exit on (D4).** In production a spoken send is a task. A worker resolves
who and how, asks at its exit and, on his yes, runs the card's `send_to` on the worker lane. The oracle runs that
exit with the lane stamped by code. Out of the measurement:
- the task row;
- the worker's resolution and its question;
- the 7-day pill a task leaves when it ends (`queue._remember`).

The 40-day moment therefore reads no task pill: none was ever written.

**Payloads are written by hand** (`payload_by: hand`), not captured from a real-model turn (D2): the debt is named in
each act.

**Noise (B2).** The bot's recorded tape, 451 turns replayed through the record port with the distiller's recorded
decisions:
- no model call;
- 248 s to build;
- 1,042 valid rows, spread over the six weeks before the diary.

It is built once per run and each diary starts from a copy. The clean pass runs beside it, so the cost of the
background is the difference between the two passes:
- by memory: one day question at M6;
- told: unchanged.

**Doubts only visible (the #580 debt).** A question that should ask whose bindings are all unmeasurable is now
`visible_only`: not a pass, out of the per-moment total. In the recount of the reduced set:
- all 30 ambiguity measurements (5 questions × 6 moments) are `visible_only`;
- today no doubt can be scored `asks`;
- what #580 counted as «ambiguity 20/20» was visibility, not doubt kept.

**Recount of the reduced set, clean, six moments** (mixed + ambiguity; bot-v4 and cut not rerun):
- answerable 26/26 at M1, M5 and M6, and 25/26 at M2–M4;
- identity 51/54: `ambiguity-es-01` q001 is `wrong` at M2–M4 (the envelope stored on the neighbour Nora instead of
  the coworker) and right again at M5–M6;
- `mixed-02` q004 is `correct` at every moment in this run: the wrong binding of #580 did not reproduce, so it is
  unstable, not gone.

## What this baseline cannot say yet

- **A relation the words do not say.** Person and day pass because his words name both ends; a question that has to
  walk from a contact to her meetings without her name in the step is not written yet.
- **A real-model payload** for each act (D2), and the send road before the worker's exit (D4).
- **The old migrated base is not measured.** When it is, it measures today only the schema change.
- Read latency p50 9 ms on these tiny memories: not a number about a real one.
