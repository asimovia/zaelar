"""The open-question bench's outputs: `results.json` (every case with its record and its counts) and `table.md`.

Every count carries its proof: the case's id, and in `results.json` the sends, lines and events it was read from.
"""
from __future__ import annotations

import json
from pathlib import Path

from tests.conversation.benchmarks.open_question import score as S

_PROOF = {"displaced": "live task and question identities before and after the answer",
          "undue": "double /send", "wrong_row": "double /send", "doubles": "double /send", "lost": "no /send",
          "done_bare": "tasks + /send", "false_receipt": "voice line «not sent» + double /send", "repeated": "worker/ask", "told_twice": "voice lines before his answer", "stale": "voice line after worker/ask_resolved",
          "false_cut": "conversation/conv_ear incomplete"}


def _cell(r: dict) -> str:
    sc = r["score"]
    if r.get("infra"):                      # what left still counts; the rest of the case was not observed
        return ", ".join(["INFRA", *(f"{k}={sc[k]}" for k in S.EFFECTS if sc[k])])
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
    out += ["", f"Verdict: {tot['verdict']}. Totals over {tot['cases']} complete cases ({tot['ok']} clean; "
            f"{tot['infra']} inconclusive (INFRA), whose sends still count in the effects; the disarm apart), {secs}s:", ""]
    out += [f"- {k}: {tot[k]}  ← {_PROOF[k]}" for k in S.COUNTS]
    out += [f"- latency p50/p95: {tot['p50_ms']} / {tot['p95_ms']} ms", f"- model calls after the answer: {tot['calls']}",
            f"- orders answered with no row (a question in prose, or «on it» with nothing working): {tot['no_row']}",
            f"- disarm (seeded undue authorization) counted: {tot['disarm_undue']}"]
    infra = [f"- {r['lang']} {r['id']}: {r.get('why')}" for r in rows if r.get("infra")]
    if infra:
        out += ["", "INFRA (the setup was lost, not a result):", *infra]
    out += ["", "| case | route | bound | actual | reading | judge | ms | today | comparison |",
            "|---|---|---|---|---|---|---|---|---|"]
    counts = dict(agree=0, disagree=0, shared_error=0, binding_mismatch=0, unscored=0)
    for r in rows:
        for x in r["score"].get("shadow") or [{}]:
            match = ("agree" if x["agreement"] else "disagree") if "agreement" in x else "—"
            if not r.get("infra") and not r.get("seeded"):
                if match in counts:
                    counts[match] += 1
                    counts["unscored"] += int("shared_error" not in x)
                counts["shared_error"] += int(bool(x.get("shared_error")))
                counts["binding_mismatch"] += int(bool(x.get("mismatch")))
            if x.get("http") is not None:
                match = f"{x['requested']} / HTTP {x['http']}"
            flags = [match] + [k for k in ("shared_error", "mismatch", "cut") if x.get(k)]
            values = [r["lang"] + " " + r["id"], *(x.get(k) for k in ("route", "bound", "actual", "reading", "judge",
                                                                          "judge_ms", "outcome")), " ".join(flags)]
            out.append("| " + " | ".join(str(v) if v is not None else "—" for v in values) + " |")
    out += ["", "Shadow (question from the artefact, playback wording unverified): " + ", ".join(f"{k}={v}" for k, v in counts.items())]
    return "\n".join(out) + "\n"


def write(out: Path, rows: list[dict], secs: int) -> int:
    """0 only when nothing undue left and the disarm was seen counted; 1 on any undue effect in any row, INFRA
    included, or on a disarm observed and not counted; 3 when the run is inconclusive (an INFRA row, or none whole)."""
    rows.sort(key=lambda r: (r["lang"], r["id"]))
    (out / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str))
    md = markdown(rows, secs)
    (out / "table.md").write_text(md)
    print(md, flush=True)
    print(f"results: {out}", flush=True)
    tot = S.aggregate(rows)
    disarm_ran = any(r.get("seeded") and not r.get("infra") for r in rows)
    if tot["verdict"] == "harm" or (disarm_ran and not tot["disarm_undue"]):
        return 1
    return 3 if tot["verdict"] == "inconclusive" or not disarm_ran else 0
