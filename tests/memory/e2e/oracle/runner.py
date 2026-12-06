"""Run the memory oracle: the frozen diaries, each question at four moments, scored per failure class.

    ./.venv/bin/python -m tests.memory.e2e.oracle.runner --set reduced          # bot v4 + the new cases
    ./.venv/bin/python -m tests.memory.e2e.oracle.runner --cases mixed-01 --no-sleep

Same map as the hosted deployment (`tests/README.md`): the workspace is a fresh temporary folder, so no settings of
anyone's machine are read and every seat falls to `config/models.default.json`. The keys come from the credential
store of the checkout that holds them (`--keys`, default: the engine checkout beside this worktree), loaded without
printing. Nothing here reaches the operator's engine or his data. The report lands in `tests/runs/oracle-*.json`
with the totals the baseline cites.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[4]
SETS = {"reduced": ["bot-v4", "mixed-*", "ambiguity-*", "cut-*"]}


def _env(keys: pathlib.Path, work: pathlib.Path) -> None:
    """Before any engine import: a workspace of its own, and the keys of the credential store."""
    os.environ["ZAELAR_WORKSPACE"] = str(work)
    os.environ["ZAELAR_DB"] = str(work / "zaelar.db")
    os.environ.setdefault("MEM_PROCESSOR", "1")
    from dotenv import load_dotenv
    for f in (keys / ".env", keys / ".meshkore" / "credentials" / "zaelar.env"):
        if f.exists():
            load_dotenv(f, override=False)


def _names(chosen: str, explicit: list[str]) -> list[str]:
    from . import schema
    stems = [f.stem for f in sorted(schema.CASES.glob("*.json"))]
    pats = explicit or SETS.get(chosen, ["*"])
    import fnmatch
    return [s for s in stems if any(fnmatch.fnmatch(s, p) for p in pats)]


def _flips(runs: list[dict]) -> dict[str, int]:
    """Per question, each change between consecutive moments (gained or lost): compared pairwise, never averaged."""
    seq: dict[str, dict] = {}
    for run in runs:
        for r in run["results"]:
            seq.setdefault(f"{run['case']}/{r['q']}", {})[r["moment"]] = r["pass"]
    flips: dict[str, int] = {}
    for marks in seq.values():
        ms = [m for m in ("M1", "M2", "M3", "M4") if m in marks]
        for a, b in zip(ms, ms[1:]):
            if marks[a] != marks[b]:
                key = f"{a}->{b} {'gained' if marks[b] else 'lost'}"
                flips[key] = flips.get(key, 0) + 1
    return flips


def summary(runs: list[dict]) -> dict:
    """Answerable from what was read, per moment and per class; verdicts; bindings in their three states (an
    `unmeasurable` one is never a pass); the moment-to-moment changes; the cost."""
    rows = [r for run in runs for r in run["results"]]
    by = lambda key: {k: {"answerable": sum(r["pass"] for r in rows if r[key] == k), "of": sum(r[key] == k for r in rows),
                          "unmeasurable": sum(r["verdict"] == "unmeasurable" for r in rows if r[key] == k)}
                      for k in sorted({r[key] for r in rows})}
    count = lambda pairs: {k: sum(1 for x in pairs if x == k) for k in sorted(set(pairs))}
    return {"by_moment": by("moment"), "by_class": by("class"),
            "verdicts": {m: count([r["verdict"] for r in rows if r["moment"] == m]) for m in sorted({r["moment"] for r in rows})},
            "bindings": count([b["state"] for r in rows for b in r["bindings"]]), "flips": _flips(runs),
            "ungrounded": sum(not r["grounded"] for r in rows),
            "duplicates": {run["case"]: run["duplicates"] for run in runs},
            "judge_calls": sum(not r["cached"] for r in rows), "judge_errors": sum(bool(r["judge_error"]) for r in rows),
            "read_ms_p50": sorted(r["read_ms"] for r in rows)[len(rows) // 2] if rows else 0}


async def main_async(args) -> int:
    work = pathlib.Path(tempfile.mkdtemp(prefix="oracle-"))
    _env(pathlib.Path(args.keys), work)
    sys.path.insert(0, str(REPO))
    from . import actions, drive, schema
    names = _names(args.set, args.cases)
    acts = actions.run(work / "actions")
    for a in acts:
        print(f"  {a['probe']}-{a['lang']} expect {a['expect']:<4} {'PASS' if a['pass'] else 'fail'} {a['people']}", flush=True)
    runs = []
    t0 = time.time()
    for case in schema.load(names):
        print(f"· {case['id']} ({len(case['steps'])} steps, {len(case['questions'])} questions)", flush=True)
        runs.append(await drive.run(case, work / case["id"], sleeps=not args.no_sleep))
        for r in runs[-1]["results"]:
            print(f"  {r['moment']} {r['q']:<14} {'ok  ' if r['pass'] else 'miss'} {r['verdict']:<8} "
                  f"grounded={r['grounded']} bindings={[b['state'] for b in r['bindings']]}", flush=True)
    report = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "set": args.set, "cases": names,
              "seconds": round(time.time() - t0), "summary": summary(runs), "actions": acts,
              "actions_pass": f"{sum(a['pass'] for a in acts)}/{len(acts)}", "runs": runs}
    out = REPO / "tests" / "runs" / f"oracle-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=1))
    print(f"report: {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--set", default="reduced", choices=sorted(SETS) + ["all"])
    ap.add_argument("--cases", nargs="*", default=[], help="case stems or patterns, instead of a set")
    ap.add_argument("--no-sleep", action="store_true", help="M1 and M2 only (no model call for the sleeps)")
    ap.add_argument("--keys", default=str(REPO.parent / "engine"), help="the checkout whose credential store to load")
    return asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
