"""The per-turn bench with forced history: each recorded turn of a real session, its FIRST decision, by the real model.

    ./.venv/bin/python -m tests.conversation.benchmarks.turn_bench build <export.json> [...] --out <cases dir>
    ./.venv/bin/python -m tests.conversation.benchmarks.turn_bench run <cases dir> [--seat <provider>/<model>] [--n 4]
        [--env <keys file> ...] [--only <case id prefix>]

`build` turns each recorded `prompt` event of his into a CASE: what the model read then, as facts — HIM, the host's
blocks (OPEN, SCREEN, DAYS…), the open requests, TIMELINE, his entries (id, channel, time, words, amends) — the receipts
of every act recorded before it (EFFECTS: action, fields, handle, verdict), what the recorded run did, and what the
turn is scored against. Cases hold his real words: they are written where the caller says, outside this repository,
and never committed here.

`run` rebuilds each case's prompt with THIS tree's composer (`compose` over a `View` of the recorded facts; TIMELINE
is the recorded one until a change of how it is drawn rebuilds it here), the tree's prefix and catalogue, asks the
model for its first decision only — no tool runs, no cascade — `n` times, and scores it by identity, never by words:

  silent         `no_reply` on a turn of his the model did not judge `not_his`
  owed_left      a turn whose TIMELINE ends with his lines, none of ours after, left with `no_reply` (a reply,
                 an act or a read takes the turn; the bench never runs the cascade that follows)
  handle         a turn that corrects or changes what was made before (the record amended, or created again after a
                 failed amend): the first decision names the made object's handle (#n or its id)
  fields         every widget act valid against the tree's manifest (the model's doors: `contract.model_keys`,
                 `field_types.model_form`, `screen_key`), every other act against its schema — checked, never run
  reads          reads asked in the first decision
  first          the first call (an act, a read or an order) — reported beside what landed in the record

The same cases on both sides of a change: only the design changes.

The gate, for a change judged on this bench:
  1. The gate set holds the user's own words (a local copy, outside the repository). A set anonymised at capture is
     never used to decide: the masks hide the values a field needs and change what the model does.
  2. Three runs of n=4 on each side. A change improves a measure only when its three runs fall OUTSIDE the
     baseline's three-run range; inside it, there is no measurable change. Only `handle`, `fields` and `reads`
     carry signal at this size; `first` beside what landed is informative only.
  3. A change to what the model reads as dialogue (how TIMELINE or the receipts are drawn) makes this bench draw
     TIMELINE with the tree's composer from the case's facts (turns, `effects`) IN THE SAME change. Before
     comparing, it shows that the old drawing reproduces the recorded one.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tests.conversation.benchmarks import flashbrain_bench as fb

VERSION = 1
_BLOCK = re.compile(r"\n\n(?=[A-Z][A-Z ]*(?:\n| ))")
_NOW = re.compile(r"^NOW \w+ (\d{4}-\d{2}-\d{2}) \d{2}:\d{2} (\S+) \(UTC([+-])(\d{2}):(\d{2})\)(.*)$")
_ROW = re.compile(r"^\[(.*)\] (\w+) · (\w+)(?: · (.*))?$")
_MORE = re.compile(r"^\(\+(\d+) ")


# ── build ─────────────────────────────────────────────────────────────────────────────────────────────────────────


def _blocks(tail: str) -> list[tuple[str, str]]:
    out = []
    for chunk in _BLOCK.split(tail.strip()):
        title = re.match(r"[A-Z][A-Z ]*", chunk).group(0).strip() if re.match(r"[A-Z]", chunk) else ""
        out.append((title, chunk[len(title):].lstrip("\n ") if title != "NOW" else chunk))
    return out


def _now(line: str) -> dict:
    m = _NOW.match(line)
    if not m:
        return {"offset_min": 0, "zone": "UTC", "date": "", "endpoint": None, "lang": ""}
    rest = dict(p.split(": ", 1) for p in m.group(6).split(" · ") if ": " in p)
    sign = 1 if m.group(3) == "+" else -1
    return {"offset_min": sign * (int(m.group(4)) * 60 + int(m.group(5))), "zone": m.group(2), "date": m.group(1),
            "endpoint": rest.get("voice"), "lang": rest.get("lang", "")}


def _entries(inp: dict) -> list[dict]:
    """His entries as the run's `input` event recorded them (the prompt's own ids are anonymised at capture)."""
    texts = [t for t in inp.get("text") or () if isinstance(t, str) and t.strip()]
    out = []
    for f, text in zip(inp.get("entries") or (), texts):
        tag = str(f.get("tag") or "")
        out.append({"iv": f.get("iv"), "channel": f.get("channel") or "text", "t_ms": int(f.get("t") or 0),
                    "text": text, "amends": tag.split("amends ", 1)[1].split(" · ")[0] if "amends " in tag else None,
                    "cut": "cut off" in tag})
    return out


def _offset(inp: dict) -> int | None:
    """His UTC offset in minutes, from an entry's clock time beside its instant."""
    for f in inp.get("entries") or ():
        if f.get("t") and re.fullmatch(r"\d{2}:\d{2}:\d{2}", str(f.get("at") or "")):
            utc = datetime.fromtimestamp(f["t"] / 1000, tz=timezone.utc)
            h, m, sec = map(int, f["at"].split(":"))
            delta = (h * 60 + m) - (utc.hour * 60 + utc.minute)
            return (delta + 720) % 1440 - 720
    return None


def _handle(result: dict) -> str:
    """The handle a create's receipt gave its object: its #n, else its id."""
    if result.get("num") not in (None, ""):
        return f"#{result['num']}"
    return str(result.get("id") or result.get("task") or "")


def build(ev: list[dict], source: str) -> list[dict]:
    kinds = fb.classes()
    acts, by_effect, cases = [], {}, []
    run_req = {fb._refs(e)["run"]: fb._refs(e)["req"] for e in ev if fb._refs(e).get("run") and fb._refs(e).get("req")}
    inputs = {fb._refs(e).get("run"): e["p"] for e in ev if e["kind"] == "conv_run" and e["label"] == "input"}
    orders = {fb._refs(e).get("run"): e["p"] for e in ev if e["kind"] == "conv_run" and e["label"] == "command"
              and e["p"].get("command") in ("reply", "no_reply")}
    for e in ev:
        r = fb._refs(e)
        if e["kind"] == "conv_effect" and e["label"] == "claimed":
            a = {"t_ms": e["t"], "req": r.get("req"), "tool": e["p"].get("tool"), "args": e["p"].get("args") or {},
                 "action": fb._act_name(e["p"].get("tool", ""), e["p"].get("args") or {}), "done": None, "handle": ""}
            acts.append(a)
            by_effect[r.get("effect")] = a
        elif e["kind"] == "conv_effect" and e["label"] == "receipt" and r.get("effect") in by_effect:
            a, res = by_effect[r["effect"]], fb._result(e["p"].get("result"))
            a.update(done=e["p"].get("done"), status=e["p"].get("status"), handle=_handle(res),
                     error=res.get("error"), field=res.get("field"))
    for n, e in enumerate(x for x in ev if x["kind"] == "conv_run" and x["label"] == "prompt"):
        p, run = e["p"], fb._refs(e).get("run")
        req = run_req.get(run)
        state = str(p.get("state") or "")
        cut = state.find("\n\nNOW")
        him, tail = (state[4:cut], state[cut + 2:]) if state.startswith("HIM\n") and cut >= 0 else ("", state)
        blocks = _blocks(tail)
        now = _now(next((t for title, t in blocks if title == "NOW"), ""))
        inp = inputs.get(run) or {}
        if (off := _offset(inp)) is not None:
            now.update(offset_min=off, zone="local" if now["zone"] == "UTC" else now["zone"])
        now["endpoint"] = now.get("endpoint") or fb._refs(e).get("endpoint")
        rows = []
        host = []
        for title, text in blocks:
            if title == "NOW":
                continue
            lines = text.splitlines()
            if title == "OPEN" and lines and all(line.startswith(("[", "(+")) for line in lines):
                rows += [{"id": m.group(1), "kind": m.group(2), "state": m.group(3), "summary": m.group(4) or ""}
                         for m in (_ROW.match(line) for line in lines) if m]
                hidden = next((int(m.group(1)) for m in (_MORE.match(line) for line in lines) if m), 0)
                rows += [{"id": f"hidden-{k}", "kind": "request", "state": "open", "summary": ""}
                         for k in range(hidden)]   # past the cap: only their count was rendered
            elif title == "OPEN" and not lines:
                continue
            else:
                host.append({"title": title, "text": text})
        timeline = [{"role": t.get("role", "system"), "text": t.get("text", "")} for t in p.get("conversation") or ()]
        mine = [a for a in acts if a["req"] == req and a["t_ms"] >= e["t"]]
        before = [a for a in acts if a["t_ms"] < e["t"]]
        cls = lambda a: kinds.get(a["action"], set())          # noqa: E731
        amended = any("edit" in cls(a) for a in mine)
        made = [a for a in before if "add" in cls(a) and a.get("done") in fb.LANDED and a.get("handle")]
        order = orders.get(run) or {}
        cases.append({
            "id": f"{source[:8]}-{n:03d}", "source": source, "t_ms": e["t"], "now": now, "him": him,
            "blocks": host, "open_rows": rows, "timeline": timeline,
            "entries": _entries(inp),
            "effects": [{k: a.get(k) for k in ("t_ms", "tool", "action", "args", "done", "handle", "error", "field")}
                        for a in before],
            "recorded": {"prefix_hash": p.get("prefix_hash"), "order": order.get("command"),
                         "not_his": bool(order.get("not_his")),
                         "acts": [{k: a.get(k) for k in ("action", "done", "error", "field")} for a in mine]},
            "expect": {"answer": not order.get("not_his"),
                       "owed": bool(timeline) and timeline[-1]["role"] == "user",
                       "handle": made[-1]["handle"] if amended and made else None,
                       "landed": sorted({a["action"] for a in mine if a.get("done") in fb.LANDED}),
                       "source": "auto"},
        })
    return cases


# ── the prompt, by this tree ──────────────────────────────────────────────────────────────────────────────────────


def forced(case: dict, prefix: str):
    """The case's prompt as THIS tree's composer draws it from the recorded facts."""
    from conversation import envelopes as E
    from conversation.composer import View, compose
    from conversation.config import Config
    from conversation.ports import Block, Turn
    from conversation.types import Channel, Coverage, EnvelopeKind
    now = case["now"]
    batch = []
    for i, x in enumerate(case["entries"]):
        voice = x["channel"] == "voice"
        body = (E.UtteranceBody(x["iv"], x["text"], coverage=Coverage.INCOMPLETE if x["cut"] else Coverage.FULL,
                                amends=x["amends"]) if voice else E.TextBody(x["iv"], x["text"], amends=x["amends"]))
        env = E.make(EnvelopeKind.USER_UTTERANCE if voice else EnvelopeKind.USER_TEXT, body, producer="bench",
                     producer_id=f"b{i}", account="bench", onset_ms=x["t_ms"], sealed_ms=x["t_ms"],
                     channel=Channel.VOICE if voice else Channel.TEXT, endpoint=now.get("endpoint"))
        batch.append(env)
    rows = tuple({"id": r["id"], "kind": r["kind"], "state": r["state"], "data": {"summary": r["summary"]},
                  "updated_ms": case["t_ms"] - i} for i, r in enumerate(case["open_rows"]))   # newest first, as read
    view = View(prefix=prefix, now_ms=case["t_ms"], items=rows, tz_offset_min=now["offset_min"],
                tz_name=now["zone"], lang=now["lang"], voice_endpoint=now.get("endpoint"),
                memory=tuple(Block(b["title"], b["text"]) for b in case["blocks"]), him=case["him"])
    parts = compose(view, tuple(batch), Config())
    turns = tuple(Turn(t["role"], "", t["text"]) for t in case["timeline"])
    channel = "voice" if any(x["channel"] == "voice" for x in case["entries"]) else "text"
    import dataclasses
    return dataclasses.replace(parts, conversation=turns, channel=channel)


# ── scoring ───────────────────────────────────────────────────────────────────────────────────────────────────────


def fields_ok(name: str, args: dict, specs: dict) -> str | None:
    """None when the call is valid against what the tree declares; else the refusal's error."""
    if name == "widget_action":
        from widgets import contract, field_types
        wid, act = str(args.get("widget") or "").strip().lower(), str(args.get("action") or "")
        payload = args.get("payload") if isinstance(args.get("payload"), dict) else {}
        for check in (contract.model_keys, field_types.model_form, field_types.screen_key):
            got = check(wid, act, payload)
            if got:
                return str(got.get("error"))
        return None
    schema = specs.get(name)
    if schema is None:
        return None
    props, need = schema.get("properties") or {}, schema.get("required") or ()
    if any(k not in args for k in need):
        return "required_missing"
    if props and any(k not in props for k in args):
        return "field_unknown"
    return None


def _values(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from _values(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _values(v)
    else:
        yield x


def names(args: dict, handle: str) -> bool:
    """The call names the made object: a field whose VALUE is its handle — `#n`, `n` or the integer n for a
    numbered one, else its id — or a text that carries `#n` (or the id) as a whole token. A time, a date or a
    figure that merely contains the digits is no hit."""
    num = handle[1:] if handle.startswith("#") and handle[1:].isdigit() else None
    token = re.compile(rf"(?<![\w#]){re.escape(handle)}(?!\w)")
    for v in _values(args):
        if isinstance(v, bool):
            continue
        if num is not None and (v == int(num) or str(v).strip() in (handle, num)):
            return True
        if isinstance(v, str) and (v.strip() == handle or token.search(v)):
            return True
    return False


def score(case: dict, calls: list[tuple[str, dict]], reads: set, specs: dict) -> dict:
    exp = case["expect"]
    order = next((n for n, _a in calls if n in ("reply", "no_reply")), None)
    not_his = any(n == "no_reply" and a.get("not_his") for n, a in calls)
    acts = [(n, a) for n, a in calls if n not in ("reply", "no_reply") and n not in reads]
    bad = [e for e in (fields_ok(n, a, specs) for n, a in acts) if e]
    first = fb._act_name(*calls[0]) if calls else None
    return {"first": first, "silent": bool(exp["answer"] and order == "no_reply" and not not_his),
            "owed_left": (order == "no_reply" and not not_his) if exp["owed"] else None,
            "handle_used": any(names(a, exp["handle"]) for _n, a in acts) if exp["handle"] else None,
            "field_errors": bad, "reads": sum(1 for n, _a in calls if n in reads),
            "landed_first": (first in exp["landed"]) if exp["landed"] else None}


async def _first(model, parts, catalog, run_id: str) -> list[tuple[str, dict]] | str:
    from conversation.ports import Command, Failed, ToolCall
    calls = []
    async for x in model.stream(parts, catalog, run_id=run_id, model_id="bench"):
        if isinstance(x, Failed):
            return x.reason
        if isinstance(x, Command):
            calls.append((x.name, x.args))
        elif isinstance(x, ToolCall):
            calls.append((x.name, x.args))
    return calls


def run(cases: list[dict], spec, n: int, width: int = 6) -> dict:
    from conversation.types import EffectClass
    from nucleo.conversation_host.model import FastModel
    _tools, catalog, prefix = fb._catalog_and_prefix()
    reads = {t.name for t in catalog if t.effect_class is EffectClass.READ}
    specs = {t.name: t.schema for t in catalog}
    model, gate = FastModel(spec=spec), asyncio.Semaphore(width)

    async def one(case, k):
        async with gate:
            got = await _first(model, forced(case, prefix), catalog, f"{case['id']}:{k}")
        return case["id"], (score(case, got, reads, specs) if isinstance(got, list) else {"failed": got})

    async def every():
        return await asyncio.gather(*(one(c, k) for c in cases for k in range(n)))

    loop = asyncio.new_event_loop()
    try:
        got = loop.run_until_complete(every())
        loop.run_until_complete(loop.shutdown_asyncgens())
    finally:
        loop.close()
    per: dict = {}
    for cid, s in got:
        per.setdefault(cid, []).append(s)
    return {"seat": f"{spec.provider}/{spec.model}", "n": n, "cases": len(cases), **totals(per), "per_case": per}


def totals(per: dict) -> dict:
    samples = [s for xs in per.values() for s in xs]
    ok = [s for s in samples if "failed" not in s]

    def rate(key):
        xs = [s[key] for s in ok if s.get(key) is not None]
        return f"{sum(xs)}/{len(xs)}" if xs else "0/0"
    return {"samples": len(samples), "failed": len(samples) - len(ok),
            "silent_on_his_turn": sum(s["silent"] for s in ok), "owed_left": rate("owed_left"),
            "handle_used": rate("handle_used"), "field_errors": sum(len(s["field_errors"]) for s in ok),
            "reads_per_decision": round(sum(s["reads"] for s in ok) / len(ok), 2) if ok else None,
            "first_is_what_landed": rate("landed_first")}


# ── the command line ──────────────────────────────────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("exports", nargs="+")
    b.add_argument("--out", required=True)
    r = sub.add_parser("run")
    r.add_argument("cases")
    r.add_argument("--seat")
    r.add_argument("--n", type=int, default=4)
    r.add_argument("--env", action="append", default=[])
    r.add_argument("--only", default="")
    r.add_argument("--per-case", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "build":
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        for path in args.exports:
            ev = fb.load(path)
            source = next((e["p"].get("sid") for e in ev if e["p"].get("sid")), Path(path).parent.name)
            cases = build(ev, source)
            (out / f"{source}.json").write_text(json.dumps({"version": VERSION, "cases": cases}, ensure_ascii=False))
            print(json.dumps({"source": source[:8], "cases": len(cases)}))
        return 0
    fb.load_env(args.env)
    cases = [c for f in sorted(Path(args.cases).glob("*.json"))
             for c in json.loads(f.read_text(encoding="utf-8"))["cases"] if c["id"].startswith(args.only)]
    got = run(cases, fb.seat_spec(args.seat), args.n)
    if not args.per_case:
        got.pop("per_case")
    print(json.dumps(got, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
