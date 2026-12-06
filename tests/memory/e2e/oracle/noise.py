"""The noise background: a memory that already holds weeks of someone else's life before a diary starts.

Small diaries make every answer easy to find: a reader shows almost everything there is. The background is the
recorded tape of the bot's corpus (`tests/memory/fixtures/corpus-v1.jsonl`, 452 turns): each turn goes through the
same record port a step takes, and the distiller's decision for it is REPLAYED from the tape (`distiller_tape.replay`)
— no model, no cost. The turns are spread over the past `WEEKS` weeks on the memory clock, so the background is old
by the time the diary is said, as a real one would be.

It is built ONCE per run and each diary starts from a copy (`drive.run(noise=…)`); every diary is also measured
without it, beside, so what the background costs is read as a difference, never guessed.
"""
from __future__ import annotations

import asyncio
import json
import os
import pathlib
import time

TAPE = pathlib.Path(__file__).resolve().parents[2] / "fixtures" / "corpus-v1.jsonl"
WEEKS = 6


def _turns() -> list[str]:
    seen, out = set(), []
    for line in TAPE.read_text(encoding="utf-8").splitlines():
        text = str(json.loads(line).get("text") or "")
        if text and text not in seen:       # a retried call is one turn said once
            seen.add(text)
            out.append(text)
    return out


async def build(dst: pathlib.Path) -> dict:
    """Write the background into the database at `dst`; what it holds after, counted."""
    from memory import api as memory
    from memory import db as _db
    from memory.clock import travel
    from memory.queue import get_queue
    from nucleo.conversation_host import record
    from tests.memory.e2e.bot import distiller_tape
    os.environ.setdefault("MESHKORE_MEMORY_URL", "http://127.0.0.1:9/v1")   # fail fast, as the tape was recorded
    for suffix in ("", "-wal", "-shm", ".embedsig"):
        pathlib.Path(str(dst) + suffix).unlink(missing_ok=True)
    old = os.environ.get("ZAELAR_DB", "")
    os.environ["ZAELAR_DB"] = str(dst)
    _db.reset_db()
    _db.get_db()
    turns = _turns()
    t0, start = time.time(), time.time() - WEEKS * 7 * 86400
    gap = WEEKS * 7 * 86400 / max(1, len(turns))
    await memory.start()
    try:
        with distiller_tape.replay(TAPE) as tape:
            port = record.MemoryRecord()
            for i, text in enumerate(turns):
                with travel(int(start + i * gap)):
                    port.pair("local", text, "", ref=f"noise-{i:03d}")
                    while record._PENDING:
                        await asyncio.gather(*list(record._PENDING), return_exceptions=True)
                    await get_queue().join()
            stats = tape.stats()
        rows = int(_db.get_db().query("SELECT COUNT(*) AS n FROM memories WHERE valid=1")[0]["n"])
    finally:
        await memory.stop()
        os.environ["ZAELAR_DB"] = old
        _db.reset_db()
    return {"turns": len(turns), "valid_rows": rows, "seconds": round(time.time() - t0), "tape": stats}
