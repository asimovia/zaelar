"""One-shot: stamp `meta.owner` on the facts written before the owner existed (V2-967-T5).

The same two sources as a new pill, in the same order: the origin first (the task the pill came from, its declared end
state), else the distiller's own verdict — the SAME prompt run over the pill's text, its `about` kept only when the kind
is registered. It stamps the owner and nothing else; `--undo <file>` removes the stamps of the ids an `--apply` printed
(its JSON saved to that file). A dry run by default.

    python -m nucleo.memory_agent.owner_backfill [--apply] [--limit N] > stamped.json   # this engine's memory
    python -m nucleo.memory_agent.owner_backfill --undo stamped.json
"""
from __future__ import annotations

import argparse
import asyncio
import json


async def _verdict(text: str) -> str:
    """The distiller's `about` over the pill's text, as its owner ('' when none, or no model answered)."""
    from nucleo.memory_agent import owner
    from nucleo.memory_agent.processor import distill
    for atom in await distill.process(text) or ():
        if (o := owner.of_kind(atom.get("about"))):
            return o
    return ""


async def run(*, apply: bool = False, limit: int = 500) -> dict:
    """{seen, origin, verdict, stamped, owners}: what was (or would be) stamped, by which source."""
    from memory import api as memory
    from nucleo.memory_agent import owner
    found: dict[int, str] = {}
    origin = verdict = 0
    rows = memory.ownerless(limit=limit) if owner.owners() else []
    for r in rows:
        if (o := owner.of_task(r["task_id"])):
            origin += 1
        elif (o := await _verdict(r["text"])):
            verdict += 1
        if o:
            found[r["id"]] = o
    stamped = memory.stamp_owners(found) if apply else 0
    tally: dict[str, int] = {}
    for o in found.values():
        tally[o] = tally.get(o, 0) + 1
    return {"seen": len(rows), "origin": origin, "verdict": verdict, "stamped": stamped, "owners": tally,
            "ids": sorted(found)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="stamp (default: a dry run that only counts)")
    ap.add_argument("--limit", type=int, default=500)
    ap.add_argument("--undo", metavar="FILE", help="remove the stamps of the ids an --apply printed to FILE")
    a = ap.parse_args(argv)
    if a.undo:
        from memory import api as memory
        with open(a.undo, encoding="utf-8") as f:
            print(json.dumps({"cleared": memory.unstamp_owners(json.load(f).get("ids") or [])}))
        return 0
    print(json.dumps(asyncio.run(run(apply=a.apply, limit=a.limit)), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
