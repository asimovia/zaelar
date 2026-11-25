"""Run circuits: each one on its own fresh engine, step by step, and say what was seen.

Verdicts: PASS (green at the first try), FLAKY (red, then green on a retry — reported `k/n`, and a product
finding: he would meet that red some of the time), FAIL (never green), INFRA (the engine did not boot, or a brain
outside the shipped table answered: the run measured something nobody runs).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

from tests.circuits import checks
from tests.circuits.bench import ENDED, ENGINE, Bench

HERE = Path(__file__).resolve().parent
#: Consequences every turn has and no circuit needs to declare.
ALWAYS = ("vault.write", "memory.ingest")
#: A turn that ended badly, whatever it said.
BAD_CLOSE = ("recovered", "stalled", "record_failed", "incomplete")


def _text(said, lang: str) -> str:
    return said if isinstance(said, str) else str(said.get(lang) or said.get("es") or "")


def _until(step: dict, snap) -> list[str]:
    """Poll the step's `until` checks; the ones still false when its time is up."""
    deadline = time.time() + float(step.get("within", 30))
    pending = list(step.get("until") or ())
    last = []
    while pending:
        last = [what for ok, what in (checks.holds(c, snap) for c in pending) if not ok]
        if not last or time.time() > deadline:
            break
        time.sleep(1.0)
    return [f"never: {w}" for w in last]


def step(bench: Bench, st: dict, lang: str, may_all: list[str]) -> dict:
    t0, mark, turn = time.time(), bench.mark(), {}
    if st.get("restart"):
        bench.restart()
        mark = bench.mark()
    for msg in st.get("inbound") or ():
        bench.inbound(msg)

    def snap(of: str):
        if of.startswith("widget:"):
            return bench.widget(of.split(":", 1)[1])
        return {"tasks": bench.tasks, "sent": bench.sent, "turn": lambda: turn,
                "events": lambda: bench.events(mark), "doors": lambda: checks.doors(bench.events(mark))}[of]()

    # `if`: a line he would only say in that situation (a yes is said to a question that was asked).
    line = _text(st["say"], lang) if st.get("say") and (not st.get("if") or checks.holds(st["if"], snap)[0]) else ""
    if line:
        turn = bench.say(line)

    fails = _until(st, snap)
    time.sleep(float(st.get("hold", 2)))
    for c in st.get("then") or ():
        ok, what = checks.holds(c, snap)
        if not ok:
            fails.append(what)
    evs = bench.events(mark)
    extra = checks.undeclared(checks.doors(evs), list(ALWAYS) + may_all + list(st.get("may") or ()))
    fails += [f"undeclared consequence: {d}" for d in extra]
    return {"say": line, "reply": turn.get("reply"), "close": (turn.get("conv") or {}).get("close"),
            "acts": turn.get("acts"), "secs": round(time.time() - t0, 1), "fails": fails, "events": evs,
            "doors": checks.doors(evs)}


def common(bench: Bench, circuit: dict, evs: list[dict]) -> list[str]:
    """What every circuit is held to, whatever it is about."""
    fails = [f"alert: {e.get('label')} {str(e.get('text') or '')[:80]}" for e in evs if e.get("kind") in ("alert", "error")]
    fails += [f"turn closed «{e.get('label')}»" for e in evs if e.get("kind") == "conv_close" and e.get("label") in BAD_CLOSE]
    if not circuit.get("leaves_open"):
        fails += [f"task left {t.get('state')}: {str(t.get('title'))[:60]}" for t in bench.tasks()
                  if t.get("state") not in ENDED]
    return fails


def brains(evs: list[dict]) -> dict:
    """Which model answered each seat, read from the engine's own events."""
    out: dict[str, set] = {"manager": set(), "worker": set()}
    for e in evs:
        if e.get("kind") == "conv_close" and e.get("model"):
            out["manager"].add(f"{e.get('provider')}/{e.get('model')}")
        if e.get("kind") == "model_call" and str(e.get("span") or "").startswith("worker") and e.get("model"):
            out["worker"].add(f"{e.get('provider')}/{e.get('model')}")
    return {k: sorted(v) for k, v in out.items()}


def off_table(seen: dict) -> list[str]:
    """A manager model the shipped table does not name: the run measured an engine nobody runs."""
    try:
        from config import models as table
        known = {str(r.get("model")) for r in table.rungs("voice_brain")}
    except Exception:  # noqa: BLE001 — an unreadable table is said, not guessed around
        return ["the model table could not be read"]
    return [m for m in seen.get("manager") or () if m.split("/", 1)[-1] not in known]


def once(circuit: dict, spec: dict, lang: str, run_dir: Path, state: Path | None = None) -> dict:
    bench = Bench(run_dir, lang, spec.get("contacts") or [], spec.get("groups") or [], state)
    t0, steps, evs, fails = time.time(), [], [], []
    try:
        try:
            bench.boot()
        except Exception as e:  # noqa: BLE001 — a sandbox that does not boot is infrastructure, not a circuit
            return {"verdict": "INFRA", "fails": [f"the engine did not boot: {e!r}"[:300]], "secs": 0, "steps": []}
        bench.seed()
        if not circuit.get("fresh"):                    # a copied state already knows who he is: it is only greeted
            for line in (spec.get("hello" if state else "setup") or {}).get(lang) or ():
                bench.say(line)
        for i, st in enumerate(circuit["steps"], 1):
            row = step(bench, st, lang, list(circuit.get("may") or ()))
            evs += row.pop("events")
            fails += [f"step {i} «{row['say'][:40]}»: {f}" for f in row["fails"]]
            steps.append(row)
            if row["fails"] and st.get("stop_on_fail", True):
                break
        fails += common(bench, circuit, evs)
        seen = brains(evs)
        off = off_table(seen)
        ver = next((e.get("ver") for e in evs if e.get("ver")), "")
        verdict = "INFRA" if off else ("PASS" if not fails else "FAIL")
        return {"verdict": verdict, "fails": [f"off the table: {m}" for m in off] + fails, "steps": steps,
                "secs": round(time.time() - t0, 1), "boot_s": bench.boot_s, "brains": seen, "ver": ver}
    finally:
        bench.stop()


def circuit_run(circuit: dict, spec: dict, lang: str, out: Path, tries: int, state: Path | None = None) -> dict:
    rounds = []
    for n in range(1, tries + 1):
        run_dir = out / f"{circuit['id']}-{n}"
        got = once(circuit, spec, lang, run_dir, state)
        rounds.append(got)
        if got["verdict"] == "PASS":
            shutil.rmtree(run_dir / "ws", ignore_errors=True)      # a green run keeps no workspace
        if got["verdict"] in ("PASS", "INFRA") and n == 1:
            break
    green = sum(r["verdict"] == "PASS" for r in rounds)
    first = rounds[0]["verdict"]
    verdict = first if first in ("PASS", "INFRA") else ("FLAKY" if green else "FAIL")
    return {"id": circuit["id"], "name": circuit["name"], "verdict": verdict, "green": f"{green}/{len(rounds)}",
            "secs": round(sum(r["secs"] for r in rounds), 1), "rounds": rounds}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tests.circuits")
    ap.add_argument("ids", nargs="*", help="circuit ids (default: all)")
    ap.add_argument("--lang", default="es", choices=("es", "en"))
    ap.add_argument("--tries", type=int, default=3, help="tries for a circuit whose first one is red")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--out", default="")
    ap.add_argument("--state", nargs="?", const="", default=None, metavar="ENGINE_DIR",
                    help="start every circuit from a read-only copy of that engine's state (default: this "
                         "repository's main checkout) instead of an empty one")
    args = ap.parse_args(argv)
    spec = json.loads((HERE / "circuits.json").read_text(encoding="utf-8"))
    chosen = [c for c in spec["circuits"] if not args.ids or c["id"] in args.ids]
    if args.list:
        for c in spec["circuits"]:
            print(f"{c['id']}  {c['name']}  ({len(c['steps'])} steps)")
        return 0
    out = Path(args.out).resolve() if args.out else ENGINE / "tests" / "runs" / f"circuits-{time.strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True, exist_ok=True)
    rows, t0, snap = [], time.time(), None
    if args.state is not None:
        from tests.circuits import state
        from tests.platform.sandbox_engine import _main_checkout
        snap = state.snapshot(Path(args.state) if args.state else _main_checkout(), out / "_state")
    try:
        for c in chosen:
            row = circuit_run(c, spec, args.lang, out, max(1, args.tries), snap)
            rows.append(row)
            print(f"{row['id']}  {row['verdict']:5}  {row['green']}  {row['secs']:>6}s  {row['name']}", flush=True)
            for f in row["rounds"][0]["fails"]:
                print(f"      ✗ {f}", flush=True)
            (out / "results.json").write_text(json.dumps({"lang": args.lang, "state": bool(snap), "rows": rows},
                                                         ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    finally:
        if snap:
            shutil.rmtree(snap, ignore_errors=True)       # the copy lives only as long as the run
    red = [r["id"] for r in rows if r["verdict"] != "PASS"]
    ver = next((r["rounds"][0].get("ver") for r in rows if r["rounds"][0].get("ver")), "?")
    print(f"\n{len(rows) - len(red)} green · {len(red)} not green {red or ''} · {round(time.time() - t0)}s · "
          f"engine {ver} · {out}/results.json", flush=True)
    return 0 if not red else 1


if __name__ == "__main__":
    sys.exit(main())
