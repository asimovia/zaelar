"""Drive one diary through the product's own doors and ask each question at the four moments.

A step is one turn of conversation, written by the same port the conversation host uses
(`conversation_host.record.MemoryRecord.pair`, `ref = step id`): the dialogue row through the write queue, his words
then filed to the distiller in the background. The moments are the product's:

  M1 — next turn, before the distiller returns: the write queue has drained (the dialogue row is in) while the
       distiller is HELD — the harness wraps `memory_agent.ingest_utterance` in a gate, so this state is certain,
       not a race. Nothing in the engine changes;
  M2 — after capture: the gate opens, the filing and the queue drain;
  M3 — after the short sleep: the quiet hours of that day (`QUIET_S` on the memory clock), `consolidate()`;
  M4 — after the long sleep: `NIGHTS` nights, each a `consolidate()` and a `rem.run()` with the real hooks.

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

from . import evidence, judge

QUIET_S = 8 * 3600          # the short sleep: the rest of that day, the hourly passes run on what is there
NIGHTS = 3                  # the long sleep: three nights, past the age at which short memory moves on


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
    while record._PENDING:
        await asyncio.gather(*list(record._PENDING), return_exceptions=True)
    await get_queue().join()


async def _deliver(step: dict, held: _Held) -> None:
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
    pair()
    await get_queue().join()


def _top() -> int:
    from memory import db as _db
    return int(_db.get_db().query("SELECT COALESCE(MAX(id), 0) AS m FROM memories")[0]["m"])


def _seed(book: list[dict]) -> dict[str, str]:
    from widgets.contactos import data as card
    ids = {}
    for entry in book:
        fields = {k: v for k, v in entry.items() if k in ("name", "city", "group", "category")}
        got = card.apply_action("add_contact", {"kind": "person", **fields})
        ids[entry["key"]] = str(((got or {}).get("result") or {}).get("contact", {}).get("id") or "")
    return ids


def measure(q: dict, book: dict[str, str], moment: str) -> dict:
    """One question at one moment. A question that should ask is scored by CODE, never by the judge: it passes when
    every alternative is visible and no row of the ambiguous step is tied to one candidate (`asks`, else `guessed`)."""
    t0 = time.time()
    shown = evidence.seen(q["ask"])
    read_ms = round((time.time() - t0) * 1000)
    doubt = bool(q.get("should_ask"))
    ok_ev = evidence.grounded(q.get("evidence", []), shown["turns"], all_of=doubt)
    binds = evidence.bindings(q.get("forbidden", []), book)
    blind = q.get("class") == "identity" and not doubt and not evidence.tied(q.get("evidence", []))
    v = ({"verdict": evidence.doubt(ok_ev, binds), "why": "by code"} if doubt
         else {"verdict": "unmeasurable", "why": "no row of its evidence is tied to a contact"} if blind
         else judge.verdict(q["ask"], q["answer"], shown["text"]))
    return {"q": q["id"], "class": q.get("class", ""), "moment": moment,
            "pass": not blind and judge.passes(v["verdict"], doubt) and ok_ev, "grounded": ok_ev,
            "verdict": v["verdict"], "why": v.get("why", ""), "bindings": binds,
            "turns": shown["turns"], "read_ms": read_ms, "cached": v.get("cached", False),
            "judge_error": v.get("_error", "")}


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
    return out


async def run(case: dict, work: pathlib.Path, *, sleeps: bool = True) -> dict:
    """One diary from an empty memory: every question at every moment, and what the batches left duplicated."""
    from memory import api as memory
    from memory import db as _db
    from nucleo import memory_agent
    from widgets import store
    work.mkdir(parents=True, exist_ok=True)
    os.environ["ZAELAR_DB"] = str(work / "zaelar.db")
    store.DATA_DIR = str(work / "widgets")
    _db.reset_db()
    _db.get_db()
    evidence.BORN.clear()
    held = _Held(memory_agent.ingest_utterance)
    memory_agent.ingest_utterance = held
    await memory.start()
    out: list[dict] = []
    try:
        memory.set_state({"language": case["lang"]})
        book = _seed(case.get("book", []))
        asks: dict[str, list[dict]] = {}
        for q in case["questions"]:
            asks.setdefault(q["after"], []).append(q)
        for step in case["steps"]:
            await _captured(held)
            before = _top()
            await _deliver(step, held)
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
    finally:
        await memory.stop()
        memory_agent.ingest_utterance = held.real
    return {"case": case["id"], "hand": case["hand"], "results": out, "duplicates": dup}
