# The decision model — one bounded-choice primitive, and where it may sit

> **What this is.** A small, non-generative model (TypeSafe System One, «Jev») that answers ENUMERATED
> questions with a calibrated confidence. It picks among options it is handed. It writes no text, it
> knows nothing it was not given, and nothing it answers executes anything.
>
> **Where the detail lives.** `nucleo/jev/` (the only module that talks to it). This document is the
> ANATOMY: the contract, who may call it, from where, and the rules that do not move.

## Why it exists

Some decisions are genuinely hard for a small fast model and trivial for a specialist: *which past
errand is «the one about flights»? does «close it all» mean every card? which cover line fits this
request?* Those are **bounded choices**: the options exist,
they are declared, and what is needed is a pick among them — not prose, not a plan.

Paying a reasoning round trip for a bounded choice is the waste this exists to remove. Paying a
classifier round trip for something a local lookup answers in milliseconds is the waste it could
CREATE, which is why placement is half of this document.

## THE RULE OF PLACEMENT

> **It never sits in front of the conversation manager's model.** The model reads what is open and
> decides; a bounded choice serves a door AFTER that decision (which row, which scope, which line).

**The cost is the ROUND TRIP, not the questions**: one question, several heterogeneous ones, or a
hundred candidates cost about the same single trip. A caller that needs several answers asks them in
ONE call.

## The two shapes, and the one contract

| Call | Shape | Used by |
|---|---|---|
| `ask_many` / `choose_many_sync` | N different questions, one trip | the close scope |
| `select_many_status` | N candidates scored against ONE criterion | task recall |
| `decide` | ONE choice among N declared candidates, with a status | workers, and anything new |

`decide(purpose, evidence, candidates, …) -> Decision`:

```
{status, chosen: [id], confidence: {id: float}, latency_ms, call_id, provenance}
```

**The eight statuses exist because emptiness is ambiguous.** Three are ANSWERS the caller should act
on and five are ABSENCES it should route around:

| Answer | Means |
|---|---|
| `selected` | one candidate, at or above the confidence gate |
| `no_match` | it looked and none of them is what was asked |
| `abstained` | it looked and declined — `none`, or below the gate |

| Absence | Means |
|---|---|
| `unavailable` | network, timeout, open circuit breaker: nobody chose |
| `disabled` | switched off or no key: nobody chose |
| `empty` | nothing was handed to it to choose between |
| `expired` | the deadline passed, queue time included |
| `too_big` | more candidates or evidence than the bounds allow, refused before the wire |

If all of them collapsed into `[]`, a shortlist nobody had looked at would be indistinguishable from
one the chooser had narrowed.

## Who may call it, and from where

| Caller | Door | Note |
|---|---|---|
| the cover line | `nucleo/conversation_host/cover.py` → `choose_sync` | picks a line of the language pack's cover catalogue |
| «close everything» | `nucleo/acts/bulk_close.py` → `choose_many_sync` | is the scope every card? |
| task recall | `nucleo/errands/task_recall.py` → `select_many_status` | narrows with a lexical index FIRST |
| a results sheet brought back | `widgets/results/rehydrate.py` → `select_many` | the same chooser over the sheets |
| a Brain Worker | `worker_bridge decide @file.json` → `/api/worker/act` | ONE allowed action, behind the task token |
| the browser's door | `widgets/navegador/click_gate.py` → `decide` (in a thread) | what an act on a page IS, among the vocabulary's web types and «a step», over the page's facts; the consent rule decides after |

A worker is a subprocess: it reaches the engine only through that endpoint, which already carries
the authentication, the policy and the piggyback. The payload goes by FILE, like every other payload
on that bridge — the engine's own permission gate rejects an argument containing braces and quotes.

The readers of a verdict (`nucleo/request/kind.py`, `nucleo/acts/errand.class_of`) act only at
`jev.MIN_CONFIDENCE`, and a critical errand class only at `jev.VETO`.

**Only the part of a declaration that ARRIVES can decide anything.** Candidates are built from
declared data (manifest actions, catalogue entries, row titles); a description cut by a bound reaches
the question beheaded. When a candidate is never chosen, read what the question actually said about
it before blaming the model.

## The rules that do not move

1. **`nucleo/jev/` is the only module that talks to it.** One endpoint, one key, one timeout.
2. **Every answer is enumerated per call from DECLARED data** — manifest actions, the catalogue, the
   rows a lexical index narrowed. Never free text, never a table of domain verbs of ours.
3. **Nothing it says executes anything on its own.** A confident verdict maps onto a door that already
   exists and is already gated (the consent flow, the act's own door). It never overrules the model's call.
4. **Every call leaves one event, and every READ leaves one too** — with `call_id`, the turn, and
   whether the verdict was used or why it was not.
5. **`ZAELAR_JEV=0`** — and a missing key, an open breaker, a slow or unsure call — is the engine
   exactly as it is without the decision model.
6. **Never on the event loop.** `choose_sync` blocks its thread for up to the timeout; it runs off the
   voice loop (`test_no_new_blocking_jev_call` keeps the count of new blocking callers at zero).
7. **No router in front of it and no reasoner deciding whether to ask it.** Methods are exposed from
   evidence and capabilities, the decision model ranks them, the existing gate validates the effect.

## Bounds

`MAX_QUESTIONS` (120) and `MAX_STATE_CHARS` (60 000) are checked where the only wire call lives, and
a caller past them gets an error rather than a silently truncated verdict set. Background callers
share a small semaphore. A worker's deadline is clamped
by us: it has no latency budget of its own but it does have a Bash timeout.

A circuit breaker opens after three consecutive failures for a minute, so a provider outage costs
nothing per turn instead of a thread and a full timeout for a verdict that is not coming.

## How it is tested

| Class | Fakes | Answers |
|---|---|---|
| **wiring** | the transport | does the real door reach the wire? `calls == 1` |
| **parity** | the transport | are off / slow / unsure identical to no-model-at-all? |
| **efficiency** | nothing | trips per turn, bytes offered, zero blocking callers |
| **effectiveness** | nothing — the REAL API | accuracy, confidence, latency, and wrong-and-confident |

Only the last one spends money, and it is opt-in (`ZAELAR_JEV_BENCH=1`), never writes the operator's
timeline, and archives the criteria wording it measured — two runs are comparable only if they asked
the same question.

**The metric that governs is wrong-and-confident, not accuracy.** A verdict below the gate is
discarded and costs nothing; a WRONG verdict above it is acted on. A bench that only counts hits can
report a high accuracy while hiding a phrase that is consistently missed at middling confidence.

⚠️ **A test that builds the handle by hand proves the MAPPING, never the WIRING.** If every test
constructs the verdict itself, nothing proves the real entry point ever makes a call — and a `None` that
means both «switched off» and «broken» lets a broken integration pass. The wiring class above
(`calls == 1` through the real door) exists for exactly that reason.
