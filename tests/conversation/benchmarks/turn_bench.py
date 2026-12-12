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

from conversation.composer.timeline import FOLDED_TITLE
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
    """The handle a create's receipt gave its object, by the host's own precedence (`acts.act_handle`): one function."""
    from nucleo.conversation_host.acts import act_handle
    return act_handle(result if isinstance(result, dict) else {})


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


_CLOCK = re.compile(r"^(\d{2}):(\d{2}) · ")
_HIS = re.compile(r"^\[(\d{2}):(\d{2})\] ")
#: a line of what ended that the host drew for an act of ours (`memory_read._ended`): the receipts draw it instead
ACT_LINE = "done · "


def timeline_facts(case: dict) -> dict:
    """The recorded TIMELINE as the facts it was drawn from: the fold's lines, the turns (his with their clock time),
    and the lines of what ended, each at an instant on the case's day in recorded order — what `timeline.layer`
    draws from. {fold, turns, ended, until_ms}."""
    off = case["now"]["offset_min"] * 60_000
    midnight = case["t_ms"] - (case["t_ms"] + off) % 86_400_000         # his midnight, as an instant
    fold, turns, ended, prev = [], [], [], None

    def at(m) -> int:
        nonlocal prev
        t = midnight + (int(m.group(1)) * 60 + int(m.group(2))) * 60_000 if m else None
        if t is not None and t > case["t_ms"]:
            t -= 86_400_000                         # a clock past the case's instant is the day before
        prev = t if t is not None and (prev is None or t > prev) else (prev or midnight) + 1
        return prev
    for k, x in enumerate(case["timeline"]):
        role, text = x["role"], x["text"]
        if role == "system" and k == 0 and text.startswith(FOLDED_TITLE):
            for line in text.split("\n")[1:]:
                m = _CLOCK.match(line)
                fold.append({"at": 0, "text": line[m.end():] if m else line, "key": "x" if m else "",
                             "clock": line[:5] if m else ""})
        elif role == "system":
            m = _CLOCK.match(text)
            ended.append({"at": at(m), "text": text[m.end():] if m else text, "key": "x"})
        elif role == "user":
            m = _HIS.match(text)
            turns.append({"role": "user", "text": text[m.end():] if m else text, "at": at(m), "heard_chars": None})
        else:
            turns.append({"role": role, "text": text, "at": at(None), "heard_chars": len(text), "final": True})
    first = min([t["at"] for t in turns] + [e["at"] for e in ended], default=case["t_ms"])
    return {"fold": fold, "turns": turns, "ended": ended, "until_ms": first - 1}


def book_rows(case: dict) -> list[dict]:
    """The case's receipts as the gateway's book holds them since this change: state, verdict and the receipt's
    declared fields (`kept`) — the class by the tree's own host stamp, the handle and refusal as recorded."""
    from conversation.ports import ACT_CLASS, ACT_HANDLE, FIELD, REFUSED
    from nucleo.conversation_host.acts import act_class
    out = []
    for k, a in enumerate(case.get("effects") or ()):
        state = "rejected" if a.get("error") else "submission_unknown" if a.get("done") is None else "provider_accepted"
        kept = {ACT_CLASS: act_class(a["tool"], a.get("args") or {}), ACT_HANDLE: a.get("handle") or "",
                REFUSED: a.get("error") or "", FIELD: a.get("field") or ""}
        out.append({"id": f"e{k}", "kind": "effect", "state": state, "updated_ms": a["t_ms"],
                    "data": {"tool": a["tool"], "args": a.get("args") or {}, "done": a.get("done"),
                             "kept": {x: str(v) for x, v in kept.items() if v}}})
    return out


def drawn_acts(case: dict) -> list[dict]:
    """Our acts as THIS tree's composer draws them from the case's receipts, since the fold point."""
    from conversation.composer import acts
    from conversation.config import Config
    return acts.lines(book_rows(case), timeline_facts(case)["until_ms"], Config().effects_max)


def redraw(case: dict, acts: list[dict] | None = None):
    """TIMELINE drawn by THIS tree's `timeline.layer` from the case's facts. `acts` None: the host's act lines as
    recorded (the old drawing, which must reproduce the recording); else they leave and `acts` — lines drawn from the
    receipts ({at, text, key}) — take their place."""
    from conversation.composer import timeline
    from conversation.config import Config
    f = timeline_facts(case)
    fold = [{"at": e["at"], "key": e["key"], "text": e["text"] if not e["key"] else f"{e['clock']} · {e['text']}"}
            for e in f["fold"] if acts is None or not e["text"].startswith(ACT_LINE)]
    fold = [{**e, "key": ""} for e in fold]            # drawn verbatim: the fold's own clocks are in its text
    ended = f["ended"] if acts is None else [e for e in f["ended"] if not e["text"].startswith(ACT_LINE)] + list(acts)
    cfg = Config()
    return timeline.layer(fold, f["until_ms"], f["turns"], ended, case["t_ms"], cfg, case["now"]["offset_min"])



def forced(case: dict, prefix: str, drawing: str = "receipts"):
    """The case's prompt as THIS tree's composer draws it from the recorded facts. TIMELINE: `recorded` — the old
    drawing, the host's act lines as they were (it reproduces the recording); `receipts` — our acts drawn from their
    receipts (§9.2)."""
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
    turns = tuple(Turn(t.role, "", t.text) for t in redraw(case, None if drawing == "recorded" else drawn_acts(case)))
    channel = "voice" if any(x["channel"] == "voice" for x in case["entries"]) else "text"
    import dataclasses
    return dataclasses.replace(parts, conversation=turns, channel=channel)


def drawing_report(cases: list[dict]) -> dict:
    """Numbers only: how many cases the old drawing reproduces, and TIMELINE's tokens drawn both ways."""
    def tokens(turns):
        return sum(len(t.text) for t in turns) // 4
    same = sum([(t.role, t.text) for t in redraw(c)] == [(t["role"], t["text"]) for t in c["timeline"]] for c in cases)
    old = [tokens(redraw(c)) for c in cases]
    new = [tokens(redraw(c, drawn_acts(c))) for c in cases]
    lines = [len(drawn_acts(c)) for c in cases]
    host = [sum(1 for e in timeline_facts(c)["ended"] if e["text"].startswith(ACT_LINE)) for c in cases]
    folded = [sum(1 for e in timeline_facts(c)["fold"] if e["text"].startswith(ACT_LINE)) for c in cases]
    mid = lambda xs: sorted(xs)[len(xs) // 2] if xs else 0        # noqa: E731
    return {"cases": len(cases), "old_drawing_reproduces": same, "timeline_tokens_old_median": mid(old),
            "timeline_tokens_new_median": mid(new), "timeline_tokens_old_max": max(old, default=0),
            "timeline_tokens_new_max": max(new, default=0), "act_lines_host_literal": sum(host), "act_lines_host_folded": sum(folded),
            "act_lines_drawn": sum(lines)}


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


def typed(acts: list[tuple[str, dict]]) -> tuple[int, int]:
    """(untyped, pos) over the widget acts (identity standard S1): a number or «#n» in the action's id key — what the
    door refuses `untyped` — and a call that names its row by the number the card prints (`pos`)."""
    from widgets import refs
    untyped = pos = 0
    for n, a in acts:
        if n != "widget_action" or not isinstance(a, dict):
            continue
        pos += a.get("pos") not in (None, "", [])
        key = refs.id_field_for_action(str(a.get("widget") or "").split("::")[0], str(a.get("action") or ""))
        v = str(((a.get("payload") or {}) if isinstance(a.get("payload"), dict) else {}).get(key or "") or "").strip()
        untyped += bool(v) and all(p.strip().lstrip("#").strip().isdigit() for p in v.split(","))
    return untyped, pos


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
            "field_errors": bad, "reads": sum(1 for n, _a in calls if n in reads), "typed": typed(acts),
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


def run(cases: list[dict], spec, n: int, width: int = 6, drawing: str = "receipts") -> dict:
    from conversation.types import EffectClass
    from nucleo.conversation_host.model import FastModel
    _tools, catalog, prefix = fb._catalog_and_prefix()
    reads = {t.name for t in catalog if t.effect_class is EffectClass.READ}
    specs = {t.name: t.schema for t in catalog}
    model, gate = FastModel(spec=spec), asyncio.Semaphore(width)

    async def one(case, k):
        async with gate:
            got = await _first(model, forced(case, prefix, drawing), catalog, f"{case['id']}:{k}")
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
            "untyped": sum(s.get("typed", (0, 0))[0] for s in ok), "pos_used": sum(s.get("typed", (0, 0))[1] for s in ok),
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
    r.add_argument("--drawing", choices=("receipts", "recorded"), default="receipts")
    d = sub.add_parser("drawing", help="the old drawing against the recording, case by case; TIMELINE's tokens")
    d.add_argument("cases")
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
    cases = [c for f in sorted(Path(args.cases).glob("*.json"))
             for c in json.loads(f.read_text(encoding="utf-8"))["cases"] if c["id"].startswith(getattr(args, "only", ""))]
    if args.cmd == "drawing":
        print(json.dumps(drawing_report(cases)))
        return 0
    fb.load_env(args.env)
    got = run(cases, fb.seat_spec(args.seat), args.n, drawing=args.drawing)
    if not args.per_case:
        got.pop("per_case")
    print(json.dumps(got, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
