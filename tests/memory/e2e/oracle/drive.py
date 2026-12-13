"""Drive one diary through the product's own doors and ask each question at the four moments.

A step is one turn of conversation, written by the same port the conversation host uses
(`conversation_host.record.MemoryRecord.pair`, `ref = step id`): the dialogue row through the write queue, his words
then filed to the distiller in the background. The moments are the product's:

  M1 — next turn, before the distiller returns: the write queue has drained (the dialogue row is in) while the
       distiller is HELD — the harness wraps `memory_agent.ingest_utterance` in a gate, so this state is certain,
       not a race. Nothing in the engine changes;
  M2 — after capture: the gate opens, the filing and the queue drain;
  M3 — after the short sleep: the quiet hours of that day (`QUIET_S` on the memory clock), `consolidate()`;
  M4 — after the long sleep: `NIGHTS` nights, each a `consolidate()` and a `rem.run()` with the real hooks;
  M5 — 10 days later, M6 — 40 days later: a `consolidate()` every night and a `rem.run()` on the last night of each,
       so what lives 7 days (a task's pill) and what lives 40 (the outbox) is read past its age.

A step that acts goes through its piece's door as well (`pieces.act`); a question that names pieces is read twice:
from memory alone (the number) and with the pieces beside it (the ceiling, `pieces.read`).

M3 and M4 run on a COPY of the database and of the address book, on the isolated memory clock
(`memory.clock.travel`, as the timeline does): the sleeps act by age, so without moving the clock they would change
nothing and every M->M pair would be equal by construction. The copy is thrown away and the diary goes on.

A step may be delivered twice with the same ref (`repeat`: a batch repeated after a crash) or have its filing
cancelled after `cut` seconds and delivered again (the Machine suspended mid-batch). Every row born while a step was
delivered and filed is noted as that step's (`evidence.BORN`), so lineage reaches rows the distiller did not stamp.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import pathlib
import shutil
import sqlite3
import time

from . import evidence, judge, pieces

QUIET_S = 8 * 3600          # the short sleep: the rest of that day, the hourly passes run on what is there
NIGHTS = 3                  # the long sleep: three nights, past the age at which short memory moves on
LATER = (("M5", 10), ("M6", 40))   # the later moments, in days after the step: past a pill's 7 and the outbox's 40


class _Held:
    """`memory_agent.ingest_utterance` behind a gate: closed, his words wait before reaching the distiller."""

    def __init__(self, real):
        self.real, self.gate = real, asyncio.Event()

    async def __call__(self, *a, **k):
        await self.gate.wait()
        return await self.real(*a, **k)


def _copy_db(dst: pathlib.Path) -> None:
    from memory import db as _db
    src, out = sqlite3.connect(str(_db.db_path())), sqlite3.connect(str(dst))
    with out:
        src.backup(out)
    src.close()
    out.close()
    sig = pathlib.Path(str(_db.db_path()) + ".embedsig")
    if sig.exists():
        shutil.copy(sig, str(dst) + ".embedsig")


@contextlib.contextmanager
def _asleep(work: pathlib.Path):
    """Run the block on a copy of the database and of the address book; put the originals back after."""
    from memory import db as _db
    from widgets import store
    dbcopy, cards = work / "sleep.db", work / "sleep-widgets"
    for suffix in ("", "-wal", "-shm", ".embedsig"):
        pathlib.Path(str(dbcopy) + suffix).unlink(missing_ok=True)
    shutil.rmtree(cards, ignore_errors=True)
    _copy_db(dbcopy)
    shutil.copytree(store.DATA_DIR, cards) if os.path.isdir(store.DATA_DIR) else cards.mkdir(parents=True)
    old_db, old_cards = os.environ["ZAELAR_DB"], store.DATA_DIR
    os.environ["ZAELAR_DB"], store.DATA_DIR = str(dbcopy), str(cards)
    _db.reset_db()
    try:
        yield
    finally:
        os.environ["ZAELAR_DB"], store.DATA_DIR = old_db, old_cards
        _db.reset_db()


async def _captured(held: _Held) -> None:
    from memory.queue import get_queue
    from nucleo.conversation_host import record
    held.gate.set()
    from nucleo.memory_agent import owner
    while record._PENDING:
        await asyncio.gather(*list(record._PENDING), return_exceptions=True)
    await get_queue().join()
    while owner.PENDING:                    # V2-967-T5: each written pill's owner verdict lands with what it wrote
        await asyncio.gather(*list(owner.PENDING), return_exceptions=True)


async def _deliver(step: dict, held: _Held, book_rows: dict) -> dict:
    """Deliver the step as the case says (cut, repeated or plain); the last delivery leaves the distiller held."""
    from memory.queue import get_queue
    from nucleo.conversation_host import record
    port = record.MemoryRecord()
    pair = lambda: port.pair("local", step["say"], step.get("answer", ""), ref=step["id"])   # noqa: E731
    if step.get("cut"):
        held.gate.set()
        pair()
        await asyncio.sleep(float(step["cut"]))
        for task in list(record._PENDING):
            task.cancel()
        await asyncio.gather(*list(record._PENDING), return_exceptions=True)
    elif step.get("repeat"):
        pair()
        await _captured(held)
    held.gate.clear()
    if str(step.get("say") or "").strip():     # an act-only step (his hand on the card) has no spoken turn
        pair()
    await get_queue().join()
    return await pieces.act(step, book_rows) if step.get("act") else {}


def _top() -> int:
    from memory import db as _db
    return int(_db.get_db().query("SELECT COALESCE(MAX(id), 0) AS m FROM memories")[0]["m"])


def _seed(book: list[dict]) -> dict[str, str]:
    from widgets.contactos import data as card
    ids = {}
    for entry in book:
        fields = {k: v for k, v in entry.items() if k in ("name", "city", "group", "category", "email")}
        got = card.apply_action("add_contact", {"kind": "person", **fields})
        ids[entry["key"]] = str(((got or {}).get("result") or {}).get("contact", {}).get("id") or "")
        if entry.get("alias"):                   # a word he set for her himself, before the diary
            card.apply_action("set_alias", {"contactId": ids[entry["key"]], "alias": entry["alias"]})
    return ids


def _verdict(q: dict, shown: dict, binds: list[dict], doubt: bool) -> tuple[dict, bool]:
    """The verdict and the grounding. An identity question none of whose evidence rows is tied to a contact is
    `unmeasurable` (INI-084): whose fact each is rests on words, so a correction across people could not be seen —
    it stays in the totals and is never a pass."""
    ok_ev = evidence.grounded(q.get("evidence", []), shown["turns"], all_of=doubt)
    blind = q.get("class") == "identity" and not doubt and not evidence.tied(q.get("evidence", []))
    if q.get("points_to"):                       # a piece owns the answer: memory points to it (V2-967-T5)
        got = evidence.points(q["points_to"], shown)
        return {"verdict": "correct" if got == "points" else got, "why": "by code"}, got == "points"
    v = ({"verdict": evidence.doubt(ok_ev, binds), "why": "by code"} if doubt
         else {"verdict": "unmeasurable", "why": "no row of its evidence is tied to a contact"} if blind
         else judge.verdict(q["ask"], q["answer"], shown["text"]))
    return v, ok_ev and not blind


#: the moments the pieces cannot be read at: the harness moves memory's clock, never a piece's (its store reads the
#: wall clock), so «the lunch is past» at 10 and 40 days is a memory question only
PIECES_FROZEN = ("M5", "M6")


#: a moment where the question has no expected answer at all: not measured, out of the totals (never the identity
#: `unmeasurable` below, which stays in them and is never a pass)
NO_ANSWER = "no_answer"


def _unmeasurable(q: dict, moment: str) -> dict:
    return {"q": q["id"], "class": q.get("class", ""), "moment": moment, "pass": False, "grounded": False,
            "counted": False, "verdict": NO_ANSWER, "why": "this moment has no expected answer (`unmeasurable_at`)",
            "bindings": [], "turns": [], "read_ms": 0, "cached": True, "judge_error": ""}


def measure(q: dict, book: dict[str, str], moment: str) -> dict:
    """One question at one moment. A question that should ask is scored by CODE, never by the judge: it passes when
    every alternative is visible and no row of the ambiguous step is tied to one candidate (`asks`, else `guessed`);
    when none of its bindings can be measured it is only `visible_only`, and stays out of the totals. A question that
    names pieces is read a second time with them beside memory: `with_pieces`, the ceiling, never the number. Its
    expected answer may change with the moment (`answer_at`: the lunch is past at 10 days), or the moment may have
    none (`unmeasurable_at`): then it is not measured and stays out of the totals."""
    if moment in (q.get("unmeasurable_at") or []):
        return _unmeasurable(q, moment)
    q = {**q, "answer": (q.get("answer_at") or {}).get(moment, q["answer"])}
    t0 = time.time()
    shown = evidence.seen(q["ask"])
    read_ms = round((time.time() - t0) * 1000)
    doubt = bool(q.get("should_ask"))
    binds = evidence.bindings(q.get("forbidden", []), book)
    v, ok_ev = _verdict(q, shown, binds, doubt)
    out = {"q": q["id"], "class": q.get("class", ""), "moment": moment,
           "pass": judge.passes(v["verdict"], doubt) and ok_ev, "grounded": ok_ev,
           "counted": v["verdict"] != evidence.VISIBLE_ONLY,
           "verdict": v["verdict"], "why": v.get("why", ""), "bindings": binds,
           "turns": shown["turns"], "read_ms": read_ms, "cached": v.get("cached", False),
           "judge_error": v.get("_error", ""), "shown": judge.digest(shown["text"])}
    if q.get("pieces") and moment not in PIECES_FROZEN:
        side = pieces.read(q)
        both = {"text": (shown["text"] + "\n\n" + side["text"]).strip(),
                "turns": sorted(set(shown["turns"]) | set(side["turns"]))}
        pv, p_ev = _verdict(q, both, binds, doubt)
        out["with_pieces"] = {"pass": judge.passes(pv["verdict"], doubt) and p_ev, "grounded": p_ev,
                              "verdict": pv["verdict"], "why": pv.get("why", ""), "turns": side["turns"],
                              "read_as": side["read_as"], "shown": judge.digest(both["text"]),
                              "cached": pv.get("cached", False), "judge_error": pv.get("_error", "")}
    return out


def _sleeps(qs: list[dict], book: dict[str, str]) -> list[dict]:
    """M3 then M4, on the copy, on the memory clock moved forward."""
    from memory import api as memory
    from memory import rem
    from memory.clock import travel
    from nucleo.memory_agent.processor import llm_tasks
    start, out = int(time.time()), []
    for hour in range(3600, QUIET_S + 1, 3600):
        with travel(start + hour):
            memory.consolidate()
    with travel(start + QUIET_S):
        out += [measure(q, book, "M3") for q in qs]
    for night in range(1, NIGHTS + 1):
        with travel(start + night * 86400):
            memory.consolidate()
            rem.run(llm_tasks.synthesize_concept_groups, verify_fn=llm_tasks.verify_insight_grounded,
                    paraphrase_fn=llm_tasks.generate_paraphrases)
    with travel(start + NIGHTS * 86400 + 9 * 3600):
        out += [measure(q, book, "M4") for q in qs]
    night = NIGHTS
    for moment, days in LATER:
        while night < days:
            night += 1
            with travel(start + night * 86400):
                memory.consolidate()
        with travel(start + days * 86400):
            rem.run(llm_tasks.synthesize_concept_groups, verify_fn=llm_tasks.verify_insight_grounded,
                    paraphrase_fn=llm_tasks.generate_paraphrases)
        with travel(start + days * 86400 + 9 * 3600):
            out += [measure(q, book, moment) for q in qs]
    return out


def _outcomes(case: dict, acted: dict, out: list[dict]) -> None:
    """Each answer about ONE send carries that send's ending (`echo`), so a constant answer can be told from one that
    tells the endings apart (`runner.told_apart`)."""
    one = {q["id"]: q["evidence"][0][0] for q in case["questions"] if len(q.get("evidence") or []) == 1
           and len(q["evidence"][0]) == 1}
    for r in out:
        got = acted.get(one.get(r["q"], ""), {})
        if got.get("echo"):
            r["echo"] = got["echo"]


async def run(case: dict, work: pathlib.Path, *, sleeps: bool = True, noise: pathlib.Path | None = None) -> dict:
    """One diary from an empty memory — or from a copy of the noise background (`noise`) — every question at every
    moment, and what the batches left duplicated."""
    from memory import api as memory
    from memory import db as _db
    from nucleo import memory_agent
    from widgets import store
    work.mkdir(parents=True, exist_ok=True)
    case = pieces.resolve(case)
    os.environ["ZAELAR_DB"] = str(work / "zaelar.db")
    store.DATA_DIR = str(work / "widgets")
    if noise is not None:
        for suffix in ("", ".embedsig"):
            if pathlib.Path(str(noise) + suffix).exists():
                shutil.copy(str(noise) + suffix, str(work / "zaelar.db") + suffix)
    _db.reset_db()
    _db.get_db()
    evidence.BORN.clear()
    pieces.MARKS.clear()
    held = _Held(memory_agent.ingest_utterance)
    memory_agent.ingest_utterance = held
    await memory.start()
    out: list[dict] = []
    try:
        memory.set_state({"language": case["lang"]})
        book = _seed(case.get("book", []))
        book_rows = {b["key"]: b for b in case.get("book", [])}
        acted: dict[str, dict] = {}
        asks: dict[str, list[dict]] = {}
        for q in case["questions"]:
            asks.setdefault(q["after"], []).append(q)
        for step in case["steps"]:
            await _captured(held)
            before = _top()
            got = await _deliver(step, held, book_rows)
            if got:
                acted[step["id"]] = got
            here = asks.get(step["id"], [])
            evidence.BORN.update({i: step["id"] for i in range(before + 1, _top() + 1)})
            out += [measure(q, book, "M1") for q in here]
            await _captured(held)
            evidence.BORN.update({i: step["id"] for i in range(before + 1, _top() + 1)})
            out += [measure(q, book, "M2") for q in here]
            if here and sleeps:
                with _asleep(work):
                    out += _sleeps(here, book)
        await _captured(held)
        dup = evidence.duplicates()
        _outcomes(case, acted, out)
    finally:
        await memory.stop()
        memory_agent.ingest_utterance = held.real
        pieces.stop()
    return {"case": case["id"], "hand": case["hand"], "results": out, "duplicates": dup, "acted": acted,
            "noise": noise is not None}
