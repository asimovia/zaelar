"""Run the memory oracle: the frozen diaries, each question at four moments, scored per failure class.

    ./.venv/bin/python -m tests.memory.e2e.oracle.runner --set reduced          # bot v4 + the new cases
    ./.venv/bin/python -m tests.memory.e2e.oracle.runner --cases mixed-01 --no-sleep
    ./.venv/bin/python -m tests.memory.e2e.oracle.runner --set acts --noise    # B1 diaries, clean and over noise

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
SETS = {"reduced": ["bot-v4", "mixed-*", "ambiguity-*", "cut-*"], "acts": ["acts-*"]}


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


def _key(run: dict, r: dict) -> str:
    return f"{run['case']}/{r['q']}/{r['moment']}"


def unstable(reps: list[list[dict]]) -> set[str]:
    """The (case, question, moment) whose result changed between repetitions of the same pass: they dance, so they
    are reported apart and never enter a difference between passes or a total."""
    seen: dict[str, set] = {}
    for runs in reps:
        for run in runs:
            for r in run["results"]:
                if r.get("counted", True):
                    seen.setdefault(_key(run, r), set()).add((bool(r["pass"]), bool((r.get("with_pieces") or {}).get("pass"))))
    return {k for k, v in seen.items() if len(v) > 1}


def told_apart(runs: list[dict]) -> dict:
    """Answers about ONE send (`echo`), per moment: how many passed, and how many of those TOLD the endings apart.
    A pass counts as told apart only when, at the same moment of the same diary, an answer about a send with another
    ending passed too; a memory that says «yes» to every send passes only where the ending was «sent», and that is a
    constant answer, never a pass."""
    cells: dict[tuple, dict[str, bool]] = {}
    for run in runs:
        for r in run["results"]:
            if r.get("echo") and r.get("counted", True):
                cells.setdefault((run["case"], r["moment"]), {})[r["echo"]] = bool(r["pass"])
    passed = sum(sum(c.values()) for c in cells.values())
    apart = sum(sum(c.values()) for c in cells.values() if len({e for e, ok in c.items() if ok}) > 1)
    return {"answers": sum(len(c) for c in cells.values()), "passed": passed, "told_apart": apart,
            "constant": passed - apart}


def changed(before: list[dict], after: list[dict]) -> dict[str, list[str]]:
    """The cells whose pass changed between two passes (before → after), split by WHY (B2): `text` when the reader
    showed other text, `judge` when it showed the same text — a judge's change, never memory's."""
    old = {_key(run, r): r for run in before for r in run["results"] if r.get("counted", True)}
    out: dict[str, list[str]] = {"text": [], "judge": []}
    for run in after:
        for r in run["results"]:
            k = _key(run, r)
            if k in old and r.get("counted", True) and bool(old[k]["pass"]) != bool(r["pass"]):
                same = old[k].get("shown") and old[k].get("shown") == r.get("shown")
                out["judge" if same else "text"].append(f"{k} {'gained' if r['pass'] else 'lost'}")
    return {k: sorted(v) for k, v in out.items()}


def _flips(runs: list[dict]) -> dict[str, int]:
    """Per question, each change between consecutive moments (gained or lost): compared pairwise, never averaged."""
    seq: dict[str, dict] = {}
    for run in runs:
        for r in run["results"]:
            seq.setdefault(f"{run['case']}/{r['q']}", {})[r["moment"]] = r["pass"]
    flips: dict[str, int] = {}
    for marks in seq.values():
        ms = [m for m in ("M1", "M2", "M3", "M4", "M5", "M6") if m in marks]
        for a, b in zip(ms, ms[1:]):
            if marks[a] != marks[b]:
                key = f"{a}->{b} {'gained' if marks[b] else 'lost'}"
                flips[key] = flips.get(key, 0) + 1
    return flips


def _tally(rows: list[dict], key: str, side: str = "") -> dict:
    """Answerable per `key`, over the rows that count (a `visible_only` doubt never does); `side` reads the ceiling."""
    got = {}
    for r in rows:
        mark = r.get(side) if side else r
        if mark is None or not r.get("counted", True):
            continue
        cell = got.setdefault(r[key], {"answerable": 0, "of": 0, "unmeasurable": 0})
        cell["answerable"] += bool(mark["pass"])
        cell["of"] += 1
        cell["unmeasurable"] += mark.get("verdict") == "unmeasurable"
    return dict(sorted(got.items()))


def summary(runs: list[dict], dancing: set[str] | None = None) -> dict:
    """Answerable from what was read, per moment and per class — from memory alone, and with the pieces beside it
    (the ceiling, only for questions that name pieces); verdicts; doubts only visible; bindings in their three states
    (an `unmeasurable` one is never a pass); the moment-to-moment changes; the cost."""
    dancing = dancing or set()
    runs = [{**run, "results": [r for r in run["results"] if _key(run, r) not in dancing]} for run in runs]
    rows = [r for run in runs for r in run["results"]]
    count = lambda pairs: {k: sum(1 for x in pairs if x == k) for k in sorted(set(pairs))}
    pieced = [r for r in rows if "with_pieces" in r]
    return {"by_moment": _tally(rows, "moment"), "by_class": _tally(rows, "class"),
            "pieces_questions": {"memory": _tally(pieced, "moment"), "with_pieces": _tally(pieced, "moment", "with_pieces")},
            "pieces_by_class": {"memory": _tally(pieced, "class"), "with_pieces": _tally(pieced, "class", "with_pieces")},
            "visible_only": sum(r["verdict"] == "visible_only" for r in rows),
            "unmeasurable": sum(r["verdict"] == "unmeasurable" for r in rows),
            "no_answer": sum(r["verdict"] == "no_answer" for r in rows),
            "unstable": sorted(dancing), "told": told_apart(runs),
            "verdicts": {m: count([r["verdict"] for r in rows if r["moment"] == m]) for m in sorted({r["moment"] for r in rows})},
            "bindings": count([b["state"] for r in rows for b in r["bindings"]]), "flips": _flips(runs),
            "ungrounded": sum(not r["grounded"] for r in rows),
            "duplicates": {run["case"]: run["duplicates"] for run in runs},
            "judge_calls": sum(not r["cached"] for r in rows) + sum(not r["with_pieces"]["cached"] and not
                                                                     r["with_pieces"]["why"] == "by code" for r in pieced),
            "judge_errors": sum(bool(r["judge_error"]) for r in rows),
            "read_ms_p50": sorted(r["read_ms"] for r in rows)[len(rows) // 2] if rows else 0}


async def main_async(args) -> int:
    work = pathlib.Path(tempfile.mkdtemp(prefix="oracle-"))
    _env(pathlib.Path(args.keys), work)
    sys.path.insert(0, str(REPO))
    from . import actions, drive, judge, schema
    names = _names(args.set, args.cases)
    acts = actions.run(work / "actions")
    for a in acts:
        print(f"  {a['probe']}-{a['lang']} expect {a['expect']:<4} {'PASS' if a['pass'] else 'fail'} {a['people']}", flush=True)
    t0 = time.time()
    background = None
    if args.noise:
        from . import noise
        background = work / "noise.db"
        print(f"· noise background: {await noise.build(background)}", flush=True)
    passes = {k: v for k, v in {"clean": None, **({"noise": background} if background else {})}.items()
              if k in args.passes.split(",")}
    reps: dict[str, list[list[dict]]] = {}
    for rep in range(args.repeat):
        judge.forget()                                   # K1: a repetition re-asks the judge, identical text included
        for name, base in passes.items():
            runs = []
            for case in schema.load(names):
                print(f"· [{name} #{rep + 1}] {case['id']} ({len(case['steps'])} steps, {len(case['questions'])} questions)",
                      flush=True)
                runs.append(await drive.run(case, work / f"{name}-{rep}" / case["id"], sleeps=not args.no_sleep,
                                            noise=base))
                for r in runs[-1]["results"]:
                    p = r.get("with_pieces")
                    print(f"  {r['moment']} {r['q']:<14} {'ok  ' if r['pass'] else 'miss'} {r['verdict']:<12} "
                          f"grounded={r['grounded']} bindings={[b['state'] for b in r['bindings']]}"
                          + (f" | pieces {'ok' if p['pass'] else 'miss'} {p['verdict']}" if p else ""), flush=True)
            reps.setdefault(name, []).append(runs)
    dancing = {name: unstable(r) for name, r in reps.items()}
    report = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "set": args.set, "cases": names, "repeat": args.repeat,
              "seconds": round(time.time() - t0),
              "summary": {name: summary(r[0], dancing[name]) for name, r in reps.items()},
              "judge_calls_all": sum(int(not r["cached"]) + int(not (r.get("with_pieces") or {"cached": True})["cached"])
                                     for reps_ in reps.values() for runs in reps_ for run in runs
                                     for r in run["results"]),
              "actions": acts, "actions_pass": f"{sum(a['pass'] for a in acts)}/{len(acts)}", "runs": reps}
    if args.against:
        prior = json.loads(pathlib.Path(args.against).read_text(encoding="utf-8"))["runs"]
        report["changed"] = {name: changed(prior[name][0], r[0]) for name, r in reps.items() if name in prior}
    out = REPO / "tests" / "runs" / f"oracle-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=1))
    if report.get("changed"):
        print(json.dumps(report["changed"], ensure_ascii=False, indent=1))
    print(f"report: {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--set", default="reduced", choices=sorted(SETS) + ["all"])
    ap.add_argument("--cases", nargs="*", default=[], help="case stems or patterns, instead of a set")
    ap.add_argument("--no-sleep", action="store_true", help="M1 and M2 only (no model call for the sleeps)")
    ap.add_argument("--passes", default="clean,noise", help="which passes to run (clean, noise; noise needs --noise)")
    ap.add_argument("--repeat", type=int, default=2, help="repetitions of every pass; a result that changes is unstable")
    ap.add_argument("--noise", action="store_true", help="also run every diary over the recorded background (B2)")
    ap.add_argument("--against", default="", help="an earlier report: its changed cells, by text or by judge (B2)")
    ap.add_argument("--keys", default=str(REPO.parent / "engine"), help="the checkout whose credential store to load")
    return asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
