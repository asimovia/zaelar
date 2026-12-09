"""The row-identity oracle by text (INI-090 S2 acceptance) — live, by request, on a disposable engine, never his.

    ./.venv/bin/python -m tests.conversation.e2e.amends_oracle --lang es en [--cases A-es B-en]

Boots its own engine per language (`tests.conversation.e2e.sandbox.boot`: its own port, database, workspace and logs;
the real model map) and drives each case of `fixtures/suite/amends.v1.json` by text (`/api/flash/say`, one session per
case). Exploration, never evidence: the model chooses its acts, and the unit tests are what guard the doors. Judged on
rows, never on his words:

  rows       the distinct task rows born in the case (an offer amended on its own row stays one)
  no_repeat  a question of ours, once he spoke after it, is not said again: no later reply carries it verbatim
  untouched  a question waiting before the unrelated turn still waits on the same id after it, and is not said in it

Exit 0 when every case passes. Writes the run to `tests/runs/conversation/amends_oracle/`.
"""
from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path

SUITE = Path(__file__).resolve().parents[1] / "fixtures" / "suite" / "amends.v1.json"
OUT = Path(__file__).resolve().parents[2] / "runs" / "conversation" / "amends_oracle"
SETTLE_S = 20.0      # rows a turn's acts open appear within this


def _board(eng) -> list[dict]:
    """Every row of the board, live and ended, the engine's internal ones included (`all=1`)."""
    rows = {}
    for scope in ("live", "done"):
        for r in eng._req("GET", f"/api/tasks?scope={scope}&all=1", timeout=30).get("tasks") or []:
            rows.setdefault(str(r.get("id")), r)
    return list(rows.values())


def _rows(eng, since: float) -> list[dict]:
    return [r for r in _board(eng) if float(r.get("created_at") or 0) >= since - 1]


def _waiting(rows: list[dict]) -> dict[str, str]:
    """Row id → the question it waits on, for the rows that wait on his answer."""
    return {str(r["id"]): str(r.get("question") or r.get("ask_id") or "") for r in rows
            if r.get("waiting_for") == "user_answer"}


def run_case(eng, case: dict) -> dict:
    session, start = f"amends-oracle-{case['id']}-{int(time.time())}", time.time()
    asked: list[str] = []
    turns, checks = [], {}
    before_e: dict[str, str] = {}
    for i, said in enumerate(case["turns"]):
        if case.get("untouched") and i == len(case["turns"]) - 1:
            before_e = _waiting(_board(eng))
        got = eng.say(said, session) or {}
        reply = str(got.get("reply") or "")
        time.sleep(SETTLE_S)
        rows = _rows(eng, start)
        if case.get("no_repeat") and i > 0:
            checks["no_repeat"] = checks.get("no_repeat", True) and not any(q and q in reply for q in asked)
        asked += [q for q in _waiting(rows).values() if q and len(q) > 12]
        turns.append({"say": said, "reply": reply[:500], "acts": json.dumps({k: v for k, v in got.items() if k != "reply"}, ensure_ascii=False, default=str)[:1500], "rows": [(r.get("num"), r.get("state"), r.get("title")) for r in rows]})
    rows = _rows(eng, start)
    if "rows" in case:
        checks["rows"] = len({str(r["id"]) for r in rows}) == case["rows"]
    if case.get("untouched"):
        after = _waiting(_board(eng))
        last = turns[-1]["reply"]
        checks["untouched"] = all(after.get(k) == v and not (v and v in last) for k, v in before_e.items())
        checks["asked_before"] = bool(before_e)       # the case needs a question waiting; none → not measured
    for r in rows:
        eng.cancel(str(r["id"]))
    return {"id": case["id"], "group": case["group"], "turns": turns, "checks": checks,
            "pass": bool(checks) and all(checks.values())}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", nargs="+", default=["es", "en"], choices=["es", "en"])
    ap.add_argument("--cases", nargs="*", default=None)
    a = ap.parse_args(argv)
    from tests.conversation.e2e import sandbox
    from tests.conversation.tools.corpus_drive import Engine
    from tests.platform import sandbox_engine as sb
    cases = json.loads(SUITE.read_text())["cases"]
    out, ok = [], True
    for lang in a.lang:
        todo = [c for c in cases if c["lang"] == lang and (not a.cases or c["id"] in a.cases)]
        if not todo:
            continue
        with tempfile.TemporaryDirectory(prefix="zaelar-amends-oracle-") as tmp:
            proc, _ = sandbox.boot(lang, workspace=Path(tmp))
            try:
                eng = Engine(sandbox.port_of(proc))
                for c in todo:
                    got = run_case(eng, c)
                    ok &= got["pass"]
                    out.append(got)
                    print(f"{'PASS' if got['pass'] else 'FAIL'} {c['id']:7} {got['checks']}", flush=True)
            finally:
                sb.stop_engine(proc)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{int(time.time())}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
