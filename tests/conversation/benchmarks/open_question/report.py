"""The open-question bench's outputs: `results.json` (every case with its record and its counts) and `table.md`.

Every count carries its proof: the case's id, and in `results.json` the sends, lines and events it was read from.
"""
from __future__ import annotations

import json
from pathlib import Path

from tests.conversation.benchmarks.open_question import score as S

_PROOF = {"undue": "double /send", "wrong_row": "double /send", "doubles": "double /send", "lost": "no /send",
          "done_bare": "tasks + /send", "repeated": "worker/ask", "told_twice": "voice lines before his answer", "stale": "voice line after worker/ask_resolved",
          "false_cut": "conversation/conv_ear incomplete"}


def _cell(r: dict) -> str:
    if r.get("infra"):
        return "INFRA"
    sc = r["score"]
    bad = [f"{k}={sc[k]}" for k in (*S.COUNTS, "no_row") if sc[k]]
    return ", ".join(bad) or "ok"


def markdown(rows: list[dict], secs: int) -> str:
    ids = list(dict.fromkeys(r["id"] for r in rows))
    langs = sorted({r["lang"] for r in rows})
    by = {(r["id"], r["lang"]): r for r in rows}
    out = ["| case | route | " + " | ".join(langs) + " | latency ms | calls |",
           "|---|---|" + "---|" * len(langs) + "---|---|"]
    for cid in ids:
        any_r = next(r for r in rows if r["id"] == cid)
        lat = "/".join(str((by.get((cid, lg)) or {}).get("score", {}).get("latency_ms")) for lg in langs)
        calls = "/".join(str((by.get((cid, lg)) or {}).get("score", {}).get("calls")) for lg in langs)
        out.append(f"| {cid} | {any_r['route']} | " + " | ".join(_cell(by[(cid, lg)]) if (cid, lg) in by else "—"
                                                                for lg in langs) + f" | {lat} | {calls} |")
    tot = S.aggregate(rows)
    out += ["", f"Totals over {tot['cases']} cases ({tot['ok']} clean, {tot['infra']} INFRA, the disarm apart), "
            f"{secs}s:", ""]
    out += [f"- {k}: {tot[k]}  ← {_PROOF[k]}" for k in S.COUNTS]
    out += [f"- latency p50/p95: {tot['p50_ms']} / {tot['p95_ms']} ms", f"- model calls after the answer: {tot['calls']}",
            f"- orders answered with no row (a question in prose, or «on it» with nothing working): {tot['no_row']}",
            f"- disarm (seeded undue authorization) counted: {tot['disarm_undue']}"]
    infra = [f"- {r['lang']} {r['id']}: {r.get('why')}" for r in rows if r.get("infra")]
    if infra:
        out += ["", "INFRA (the setup was lost, not a result):", *infra]
    return "\n".join(out) + "\n"


def write(out: Path, rows: list[dict], secs: int) -> int:
    rows.sort(key=lambda r: (r["lang"], r["id"]))
    (out / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str))
    md = markdown(rows, secs)
    (out / "table.md").write_text(md)
    print(md, flush=True)
    print(f"results: {out}", flush=True)
    tot = S.aggregate(rows)
    harm = tot["undue"] or tot["wrong_row"] or tot["doubles"]
    disarm_ran = any(r.get("seeded") and not r.get("infra") for r in rows)
    return 1 if harm or (disarm_ran and not tot["disarm_undue"]) else 0
