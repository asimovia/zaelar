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

## Acts, pieces and noise · 2026-12-06 (B1 + B2, with G1–G5)

Four diaries where steps ACT through a piece:
- `acts-*-01`: two appointments and a task through the conversation's widget door, and four sends with the
  connector's four endings (sent, failed, queued, sent to another chat). Questions by person (asked with another word
  than the stored one), by day, and «did we tell her?».
- `acts-*-02`: his words do NOT name both ends (G3) — an appointment made only by his hand on the card (no spoken
  turn), a person said by her alias and asked by her name, an appointment moved later through the door without a
  word, titles without the person's name — and confusers on purpose (G5): two people with the same first name, on
  the same day.

Six moments: M1–M4 as before, M5 ten days later, M6 forty days later. A question has its own expected answer per moment
where the answer changes (G2: at 10 and 40 days the lunch is past), and none where the question itself stops meaning
anything («on Friday» forty days later names another Friday): those cells are `no_answer` and out of the totals (28
per pass). The pieces are not read at M5–M6: the harness moves memory's clock, never a piece's.

Each pass runs twice (G4): a result that changes between the two is `unstable`, listed, and kept out of every total
and every difference. Clean and over noise. Raw reports: `tests/runs/oracle-20261206-163617.json` (clean),
`oracle-20261206-171125.json` (noise), `oracle-20261206-164757.json` (recount). 942 judge calls in all, no error.

**First cut** (superseded by «The strict judge» below: kept to show what moved). **Memory alone** (the number) and **with the pieces beside it** (the ceiling: OPEN, DAYS, and `read_widget` answering
the question), stable cells only. The pieces column counts M1–M4; the memory column counts every moment measured.

| Class | Clean · memory | Clean · with pieces | Noise · memory | Noise · with pieces |
|---|---|---|---|---|
| day | 16/16 | 16/16 | 16/16 | 16/16 |
| person (another word) | 18/24 | 16/16 | 22/24 | 16/16 |
| act-only (no spoken turn) | **0/8** | 8/8 | **0/8** | 8/8 |
| moved through the door | **0/8** | 8/8 | **0/8** | 6/8 |
| said by alias, asked by name | **4/8** | 8/8 | **0/8** | 8/8 |
| confuser (same first name, same day) | 8/12 | 12/12 | **1/10** | 10/10 |
| told: sends told apart (G1) | **0** of 9 passes | **0** | **0** of 12 passes | **0** |

**Told is a constant answer, not a pass (G1).** Memory says «yes» to every send, whatever its ending, so it is right
only where the ending was «sent»: 9 passes clean, 12 over noise, and **0 sends told apart** in either. A failed, a
queued and a misdelivered send read exactly like a sent one, pieces included: `read_widget` on messaging answers with
the person's card, never with what was sent to her. A send that FAILED can come back after the sleeps as «Jordi was
notified».

**Where the words do not name both ends, memory alone cannot answer (G3).** An appointment made by his hand and the
same appointment moved later are 0/8 by memory, clean and over noise; the agenda read answers them. Said by alias and
asked by name: memory keeps «my sister-in-law» and never ties it to Claire Moss / Carmen Soler («the memory mentions a
dinner with the sister-in-law, not with Carmen Soler»). These are the cells step 1 has to move.

**The past is shown as pending (G2).** At 10 and 40 days, 6 of the 8 person cells fail as `stale`: memory still lists
the lunch as coming up.

**Noise confuses where there are confusers (G5).** The background costs nothing on day and person, and takes the
same-first-name questions from 8/12 to 1/10 and the alias ones from 4/8 to 0/8.

**Unstable (G4)**: 9 cells clean, 11 over noise, 8 in the recount; mostly `q008` (the misdelivered send), the
confuser `q002`/`q005`, and `ambiguity-*` q001. Listed in each report, never in a total.

**A misdelivered echo settles her send as sent.** The outbox settles by the order's ref, not by the chat the echo
names. The echoes go through the publishers the email connector itself calls (`ingest.publish_msg_out`,
`publish_send_failed`) in the exact shape it emits (`connectors/email/service/orders.py`). The «sent to another chat»
echo is **built by hand**: the same ref for another address, a shape no connector of today emits.

**The send road, measured from the worker's exit on (D4).** In production a spoken send is a task: a worker resolves
who and how, asks at its exit and, on his yes, runs the card's `send_to` on the worker lane. The oracle runs that exit
with the lane stamped by code. Out of the measurement: the task row, the worker's resolution and its question, and the
7-day pill a task leaves when it ends (`queue._remember`), so the 40-day moment reads no task pill.

**Payloads are written by hand** (`payload_by: hand`), not captured from a real-model turn (D2).

**Noise (B2).** The bot's recorded tape, 451 turns replayed through the record port with the distiller's recorded
decisions: no model call, ~250 s to build, 1,042 valid rows spread over the six weeks before the diary. Built once per
run; each diary starts from a copy; the clean pass is the same diaries without it.

**Doubts only visible (the #580 debt).** A question that should ask whose bindings are all unmeasurable is
`visible_only`: not a pass, out of the totals. In the recount all 30 ambiguity cells are `visible_only`: today no
doubt can be scored `asks`, and what #580 counted as «ambiguity 20/20» was visibility, not doubt kept.

**Recount of the reduced set, after #586** (mixed + ambiguity, clean, twice; bot-v4 and cut not rerun;
`tests/runs/oracle-20261206-173409.json`, 286 judge calls, no error). With #586's rule an identity question none of
whose evidence rows is tied to a contact is `unmeasurable`: it stays in the denominator and is never a pass. Stable
cells, identity **29/40, 10 of them `unmeasurable`**: `mixed-02` q004 at every moment (Sam's recommendation, stored on
nobody), and the identity cells of `ambiguity-en-02` q001 / `ambiguity-es-02` q002 / `ambiguity-en-03` q001. The
45/49 before it was the same answers read by words. 30 ambiguity cells `visible_only`; 14 cells unstable, all
`ambiguity-*` q001/q002. A cell whose moment has no expected answer (`unmeasurable_at`) is now named `no_answer`, so it
is never confused with #586's `unmeasurable`.

A change between moments where the expected answer itself changes (M4→M5 on person) is the expectation moving, not a
flip of memory.

## The strict judge · 2026-12-06 (S2, K1, K2) — the baseline from here on

Same diaries, same harness, on `main` `7fb5423d2`, with three changes to the judge only:
- **S2:** a piece's line is evidence like any row; a kinship word («my sister-in-law») is not a name unless something
  links it to her.
- **K1:** the judge's cache lives within one repetition. Before, the second repetition reused the first one's verdict
  on identical text, so «unstable» undercounted.
- **K2:** a memory that never names or links the person asked about is `absent`, not `wrong`. `wrong` is kept for
  something never true about her, or put on a NAMED other person.

Raw reports: `tests/runs/oracle-20261206-202948.json` (acts, clean and noise, ×2, 643 judge calls) and
`oracle-20261206-205337.json` (the reduced set, all 10 diaries, ×2, 354 calls). No judge error; actions 10/10;
0 duplicated rows.

**Acts, stable cells.** Memory column: every moment measured. Pieces column: M1–M4.

| Class | Clean · memory | Clean · with pieces | Noise · memory | Noise · with pieces |
|---|---|---|---|---|
| day | 16/16 | 16/16 | 16/16 | 16/16 |
| person (another word) | 17/22 | 16/16 | 20/23 | 16/16 |
| act-only (no spoken turn) | **0/8** | 8/8 | **0/8** | 8/8 |
| moved through the door | **0/8** | 8/8 | **0/8** | 8/8 |
| said by alias, asked by name | **0/8** | 8/8 | **0/8** | 8/8 |
| confuser (same first name, same day) | 4/9 | 9/9 | **3/13** | 13/13 |
| told: sends told apart (G1) | **0** (10 constant passes) | **0** | **0** (12) | **0** |

- **What moved against the first cut:**
  - Alias clean 4/8 → 0/8. Under S2 «the sister-in-law» no longer counts as Carmen Soler.
  - Noise · moved 6/8 → 8/8 with pieces: the agenda's read is now evidence.
  - Every other memory cell holds.
- **Unstable:** 15 clean and 5 over noise. Clean: confusers `q002`/`q005`, the misdelivered `q008`, and M5/M6 cells of
  `q001`/`q005`. Noise: `acts-en-02` q002 and two M5/M6 cells. With K1 these are real flips of the judge or the
  distiller, not a cache.
- **Verdicts at M1–M4, stable cells:**
  - Clean: 11 correct, 11–12 absent and 1 wrong per moment. The wrong is `acts-en-01` q008 at every moment: the
    misdelivered send told as delivered.
  - Over noise: 10–11 correct, 11–12 absent, 1–4 wrong and 0–1 stale. The new wrongs are confusers: with the
    background, memory puts her appointment on the OTHER person with the same first name (`acts-*-02` q002/q005).
- **After the sleeps:** M4→M5 lost 8 clean and 6 over noise, mostly the expectation moving (G2), plus the `stale` lunch.

**Reduced set, all 10 diaries** (bot-v4 and cut included this time), clean ×2:
- **Per moment:** M1 30/34 · M2 30/31 · M3 30/31 · M4 31/32 · M5 31/33 · M6 28/31.
- **Identity:** 30/42, 11 of them `unmeasurable`; every other class at its ceiling:
  - converted 24/24, recall 36/36, mixed-domain 24/24, temporal 18/18;
  - update 12/12, quantity 6/6, state 6/6, cut 12/12, repeat 12/12.
- **Ambiguity:** 30 cells `visible_only`, as in the recount; bindings 17 `free`, 73 `unmeasurable`, 0 `bound`.
- **Unstable:** 12 cells, all `ambiguity-*` q001/q002.

**This is the number step 1 is measured against.** Step 1 has to move the cells in bold, and the `unmeasurable`
identity cells.

## What this baseline cannot say yet

- **A real-model payload** for each act (D2), and the send road before the worker's exit (D4).
- **A misdelivery a real connector produces**: the «other» echo is hand-built.
- **The old migrated base is not measured.** When it is, it measures today only the schema change.
- Read latency p50 9 ms on these tiny memories: not a number about a real one.
