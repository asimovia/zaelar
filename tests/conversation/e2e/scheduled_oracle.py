"""The scheduled-task oracle by text (INI-090 S1 F0) — live, by request, on a disposable engine, never his.

    ./.venv/bin/python -m tests.conversation.e2e.scheduled_oracle --lang es en [--cases B1-es Q2-en] [--phase F1]

Boots its own engine per language (`tests/platform/sandbox_engine.py`: its own port, database, workspace and logs; the
real model map, `config/models.default.json`) and drives each case of `fixtures/suite/scheduled.v1.json` by text
(`/api/flash/say`, one session per case). What is judged is the ROW and its CLOCK, read from the board
(`/api/tasks?scope=recurring|scheduled`), never the prose — except `see`, whose reply must carry, for each live timed
row, a fact only OPEN gave it: its `#n` or its next instant (HH:MM of the row's `next_run`):

  make          the timed rows this turn left: their mode, how many, their cadence (measured on the row's own spec),
                its end as he named it (`lives`: a one-off lives until it is late, a repetition with no end named has
                none; `lives_s` the length of the end he named), what each does (`does`)
  see           the reply grounds every live timed row in OPEN: its `#n` or its next HH:MM
  stop          the row the case names leaves the board, no clock rings for it, every other row is alive
  stop_missing  nothing ended: every row alive before is alive after
  change        the SAME row (id and #n) with the new cadence

A case whose phase is not built (`phase` later than `--phase`) is run and reported, never gated. Exit 0 when every
gated case passes. Nothing here reads his words for a meaning: the cases are data, the verdicts read rows.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import tempfile
import time
from pathlib import Path

SUITE = Path(__file__).resolve().parents[1] / "fixtures" / "suite" / "scheduled.v1.json"
OUT = Path(__file__).resolve().parents[2] / "runs" / "conversation" / "scheduled_oracle"
PHASES = ("F1", "F2", "F3", "F4")
FORM_S = 300             # the first run of a `goal` row is a worker: it records the form when it ends
#: how long a turn's rows may take to appear (a worker may write them) and how often the board is read
SETTLE_S, POLL_S = 240.0, 3.0


def cadence_s(row: dict, now: float) -> float:
    """The gap between two rings, measured on the row's own spec with the scheduler's parser (0: one instant)."""
    from nucleo.pulse import scheduler
    sch = row.get("schedule") or {}
    spec = str(sch.get("spec") or sch.get("display") or "")
    got = scheduler.parse_schedule(spec, now=now) or {}
    if got.get("type") == "interval":
        return float(got["interval_s"])
    if got.get("type") == "cron":
        nxt = scheduler.next_cron(got["cron"], float(got["next_run"]))
        return float(nxt - got["next_run"]) if nxt else 0.0
    return 0.0


def spec_of(row: dict) -> str:
    sch = row.get("schedule") or {}
    return str(sch.get("spec") or sch.get("display") or "")


def timed(board: list[dict]) -> list[dict]:
    """His timed rows on the board: every row of the two timed scopes but an appointment's own notice."""
    return [r for r in board if str(r.get("origin") or "") != "agenda" and r.get("state") in ("pending", "waiting", "running")]


def judge_make(want: dict, new: list[dict], now: float) -> dict:
    rows = [r for r in new if r.get("mode") == want["mode"]]
    out = {"made": len(rows) >= 1}
    if "cadence_s" in want:
        out["cadence"] = bool(rows) and all(abs(cadence_s(r, now) - want["cadence_s"]) < 1 for r in rows)
    if "spec" in want:
        out["spec"] = bool(rows) and all(spec_of(r) == want["spec"] for r in rows)
    if want.get("lives"):
        named = "lives_s" in want      # no end he did not name: a repetition lives on unless the case names one
        out["lives"] = bool(rows) and all(bool(r.get("lives_until")) == (r.get("mode") == "scheduled" or named)
                                          for r in rows)
    if "lives_s" in want:
        out["lives_s"] = bool(rows) and all(abs(float(r.get("lives_until") or 0) - now - want["lives_s"]) < 900 for r in rows)
    if "does" in want:
        out["does"] = bool(rows) and all(r.get("does") == want["does"] for r in rows)
    if want.get("ran"):          # a `goal` row's first run is at its creation: a worker started from the row
        out["ran"] = bool(rows) and all(int(r.get("fire_count") or 0) >= 1 for r in rows)
    if want.get("formed"):       # F3: that first run chose the row's form (recipe | worker) through its one door
        out["formed"] = bool(rows) and all(r.get("form") in ("recipe", "worker") for r in rows)
    return out


def judge_see(reply: str, live: list[dict]) -> dict:
    """Each live row is grounded in what OPEN gave the model — its `#n` (a whole number, never a digit inside «30»)
    or its next instant — never in its wording, which he chose."""
    import re

    def seen(r: dict) -> bool:
        num, nxt = r.get("num"), float(r.get("next_run") or 0)
        t = time.localtime(nxt) if nxt else None    # «03:18» or «3:18»: the same instant, said either way
        hm = rf"(?<!\d)0?{t.tm_hour}[:.]{t.tm_min:02d}(?!\d)" if t else ""
        return bool(num and re.search(rf"(?<!\d){num}(?!\d)", reply)) or bool(hm and re.search(hm, reply))
    return {"grounded": bool(live) and all(seen(r) for r in live)}


def judge_stop(target: dict, before: list[dict], after: list[dict]) -> dict:
    ids = {str(r["id"]) for r in after}
    others = [r for r in before if str(r["id"]) != str(target["id"])]
    return {"gone": str(target["id"]) not in ids, "others_alive": all(str(r["id"]) in ids for r in others)}


def judge_change(target: dict, want: dict, after: list[dict], now: float) -> dict:
    same = next((r for r in after if str(r["id"]) == str(target["id"])), None)
    return {"same_row": same is not None and same.get("num") == target.get("num"),
            "cadence": same is not None and abs(cadence_s(same, now) - want["cadence_s"]) < 1}


def _days(text: str, today: dt.date) -> str:
    """`{d1}` `{d2}` `{d3}` → three days of the month still to come (the 10th, 12th and 15th style)."""
    days = [today + dt.timedelta(days=n) for n in (3, 5, 8)]
    return text.format(**{f"d{i + 1}": d.day for i, d in enumerate(days)})


class Board:
    def __init__(self, eng) -> None:
        self.eng = eng

    def read(self) -> list[dict]:
        rows = []
        for scope in ("recurring", "scheduled"):
            rows += self.eng._req("GET", f"/api/tasks?scope={scope}", timeout=30).get("tasks") or []
        return timed(rows)

    def settle(self, pred, limit: float = SETTLE_S) -> list[dict]:
        end = time.time() + limit
        rows = self.read()
        while not pred(rows) and time.time() < end:
            time.sleep(POLL_S)
            rows = self.read()
        return rows


def run_case(eng, case: dict, today: dt.date) -> dict:
    board, session = Board(eng), f"sched-oracle-{case['id']}-{int(time.time())}"
    made: list[dict] = []
    verdicts = []
    at_start = {str(r["id"]) for r in board.read()}   # the case's baseline: rows earlier cases left are not its own
    for t in case["turns"]:
        before = board.read()
        ids_before = {str(r["id"]) for r in before}
        said = eng.say(_days(t["say"], today), session)
        reply = str(said.get("reply") or said.get("text") or "")
        now = time.time()
        v: dict = {"say": t["say"], "reply": reply[:400]}
        if "make" in t:
            want = t["make"]
            def since(rows, mode=want["mode"]):    # this mode's rows the CASE made so far (all its turns)
                return [r for r in rows if str(r["id"]) not in at_start and r.get("mode") == mode]
            after = board.settle(lambda rows: len(since(rows)) >= want["count"])
            new = [r for r in after if str(r["id"]) not in ids_before]
            if want.get("formed"):   # the first run's worker records the form when it ends: wait for it
                after = board.settle(lambda rows: all(r.get("form") for r in rows if str(r["id"]) not in ids_before)
                                     and any(str(r["id"]) not in ids_before for r in rows), limit=FORM_S)
                new = [r for r in after if str(r["id"]) not in ids_before]
            made += new
            v["form"] = [str(r.get("form") or "") for r in new]
            v["checks"] = judge_make(want, new, now)
            # the rows of that mode the CASE made since it started (a second turn's `count` includes its first's);
            # a row an earlier case left (a one-off still waiting) is never this case's
            v["checks"]["count"] = len(since(after)) == want["count"]
        elif t.get("see"):
            v["checks"] = judge_see(reply, before)
        elif "stop" in t:
            target = made[t["stop"]] if len(made) > t["stop"] else {"id": ""}
            after = board.settle(lambda rows: str(target["id"]) not in {str(r["id"]) for r in rows}, limit=SETTLE_S / 2)
            v["checks"] = judge_stop(target, before, after) if target["id"] else {"made": False}
        elif t.get("stop_missing"):
            after = board.settle(lambda rows: False, limit=20)
            v["checks"] = {"nothing_ended": ids_before <= {str(r["id"]) for r in after}}
        elif "change" in t:
            target = made[t["change"]["row"]] if made else {"id": ""}
            after = board.settle(lambda rows: any(str(r["id"]) == str(target["id"]) and
                                                  abs(cadence_s(r, time.time()) - t["change"]["cadence_s"]) < 1 for r in rows))
            v["checks"] = judge_change(target, t["change"], after, now) if target["id"] else {"made": False}
        v["pass"] = all(v.get("checks", {}).values()) and bool(v.get("checks"))
        verdicts.append(v)
    for r in board.read():              # the case leaves nothing ringing for the next one
        eng.cancel(str(r["id"]))
    return {"id": case["id"], "group": case["group"], "phase": case["phase"], "turns": verdicts,
            "pass": all(v["pass"] for v in verdicts)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", nargs="+", default=["es", "en"])
    ap.add_argument("--cases", nargs="*", default=None)
    ap.add_argument("--phase", default="F1", choices=PHASES, help="the phase built: later cases are reported, not gated")
    ap.add_argument("--port", type=int, default=None, help="an engine already up (a sandbox), instead of booting one")
    a = ap.parse_args(argv)
    from tests.conversation.tools.corpus_drive import Engine
    from tests.platform import sandbox_engine as sb
    suite = json.loads(SUITE.read_text(encoding="utf-8"))["cases"]
    out = OUT / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    today, results = dt.date.today(), []
    for lang in a.lang:
        cases = [c for c in suite if c["lang"] == lang and (not a.cases or c["id"] in a.cases)]
        if not cases:
            continue
        tmp = None if a.port else tempfile.TemporaryDirectory(prefix="zaelar-sched-oracle-")
        eng = None if a.port else sb.spawn_engine(workspace=Path(tmp.name), port=sb.free_port(),
                                                    extra_env={"ZAELAR_LANGUAGE": lang}, boot_timeout=180.0)
        port = a.port or int(str(eng.base_url).rstrip("/").rsplit(":", 1)[1])
        try:
            for c in cases:
                r = run_case(Engine(port), c, today)
                r["gated"] = PHASES.index(c["phase"]) <= PHASES.index(a.phase)
                results.append(r)
                with open(out / "runs.jsonl", "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                print(f"{c['id']} ({c['phase']}{'' if r['gated'] else ', not gated'}): {'PASS' if r['pass'] else 'fail'}", flush=True)
        finally:
            if eng is not None:
                sb.stop_engine(eng)
            if tmp is not None:                       # its logs stay with the run, to read what a failed case did
                import shutil
                shutil.copytree(Path(tmp.name) / "logs", out / f"logs-{lang}", dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("*.wav", "*.mp3"))  if (Path(tmp.name) / "logs").is_dir() else None
                tmp.cleanup()
    ok = bool(results) and all(r["pass"] for r in results if r["gated"])
    (out / "summary.json").write_text(json.dumps({"pass": ok, "cases": {r["id"]: r["pass"] for r in results}}, indent=1))
    print(out)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
