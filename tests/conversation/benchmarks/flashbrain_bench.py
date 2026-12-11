"""The FlashBrain's two benches over a recorded session of a real account (by request, never in the gate).

    ./.venv/bin/python -m tests.conversation.benchmarks.flashbrain_bench measures <export.json>
    ./.venv/bin/python -m tests.conversation.benchmarks.flashbrain_bench seat <export.json> --seat <provider>/<model>
        [--env <file> ...] [--limit N]
    ./.venv/bin/python -m tests.conversation.benchmarks.flashbrain_bench design <export.json> [--seat <provider>/<model>]
        [--env <file> ...]

The export is the observability export of ONE session (`{"events": [...]}`, each with `ts_ms`, `kind`, `label` and
its `payload`), read from wherever the operator keeps it: nothing of it is ever written inside this repository, and
the benches print numbers only.

- `measures` — the design's measures on what the session recorded (the «before»).
- `seat` — each recorded `prompt` event (state, timeline, input as the model read them) sent once to a candidate
  model with the prefix and catalogue built here: whether it answered or kept silent on his turn, the turn still owed
  answered, the call it chose against the recorded one, the time of the call. The prefix is rebuilt from this tree
  (the recording keeps only its hash): whether the hash matches is printed.
- `design` — a SMOKE TEST, never a comparison of designs: `conversation.replay` re-plays his side of the session
  (ear facts and typed entries, with his words) through the whole manager of this tree on the real model port; the
  recorded receipts answer the calls that match, a call that differs is `diverged` (`conversation.testing.recorded`).
  Every divergent call fails (`diverged` / `unrecorded`: most of them, measured), so a change that makes the model call
  differently comes out worse by construction; and the replay's store starts empty, so OPEN — the cases a change is
  about — is not there. It shows that the whole manager runs on the real port; it cannot show a worker's real outcome,
  what a device drew, nor the state the recording had before the session began (HIM is the recorded one).

The measures (`measures()`), each by events, never by the words said:
  unanswered      his requests closed other than `answered`, but a stop and a silence the model judged `not_his`
  no_landed       requests answered after acts of which none landed (no receipt `met` or `started`) — the
                  candidates for success said without a receipt; the words are not read
  dup_creates     an `add`-class act that landed in a request where an `edit`-class act failed before it
  field_rejects   act receipts refused for a field (the receipt names the `field`)
  calls_per_req   model calls over requests answered
  first_sound     his last entry's close → the first line that sounded (p50 / p95, ms)
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

LANDED = ("met", "started")


# ── reading ───────────────────────────────────────────────────────────────────────────────────────────────────────


def load(path: str) -> list[dict]:
    """The export's events as `{"t", "kind", "label", "p"}`, in time order."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = raw.get("events", raw) if isinstance(raw, dict) else raw
    out = []
    for r in rows:
        p = r.get("payload")
        p = json.loads(p) if isinstance(p, str) and p else (p or {})
        out.append({"t": int(p.get("t_ms") or r.get("ts_ms") or 0), "kind": r.get("kind"), "label": r.get("label"),
                    "p": p, "ts_ms": r.get("ts_ms"), "payload": p, "id": r.get("id", 0)})
    out.sort(key=lambda e: (e["t"], e["id"]))
    return out


def from_telemetry(events) -> list[dict]:
    """A replay's `ListTelemetry.events` in the same shape."""
    return [{"t": int(p.get("t_ms") or 0), "kind": k, "label": lab, "p": p} for k, lab, p in events]


def _refs(e: dict) -> dict:
    return e["p"].get("refs") or {}


def _result(raw) -> dict:
    """A receipt's result; one the recording cut at its cap keeps its leading whole fields."""
    from conversation.testing.recorded import head
    if isinstance(raw, dict):
        return raw
    try:
        got = json.loads(raw or "{}")
        return got if isinstance(got, dict) else {}
    except (TypeError, ValueError):
        return head(str(raw))


def classes() -> dict[str, set[str]]:
    """Which class (`add` · `edit` · `remove` · …) each action is, as the widgets' protocols declare it, and the
    manager's own acts by their declared `op` (a change is an edit)."""
    from nucleo.conversation_host.declared import declared
    from widgets import runtime, validator_protocol
    out: dict[str, set[str]] = {}
    for man in runtime.catalog():
        for action, got in validator_protocol.class_of(man).items():
            out.setdefault(action, set()).update(got)
    for name, spec in (declared().get("acts") or {}).items():
        if (spec or {}).get("op") == "change":
            out.setdefault(name, set()).add("edit")
    return out


def _act_name(tool: str, args: dict) -> str:
    return str(args.get("action") or tool) if tool == "widget_action" else tool


# ── the measures ──────────────────────────────────────────────────────────────────────────────────────────────────


def _pct(values: list[int], q: float) -> int | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def measures(ev: list[dict], kinds: dict[str, set[str]] | None = None, apart: frozenset = frozenset()) -> dict:
    """`apart`: effects whose answer is not the world's (a replayed call nothing recorded answers): a request with one
    is counted apart (`not_comparable`), never in the act measures."""
    kinds = kinds if kinds is not None else classes()
    his = {_refs(e).get("req") for e in ev if e["kind"] == "conv_run" and e["label"] == "input"} - {None}
    run_req = {_refs(e)["run"]: _refs(e).get("req") for e in ev if _refs(e).get("run") and _refs(e).get("req")}
    not_his = {_refs(e).get("run") for e in ev if e["kind"] == "conv_run" and e["label"] == "command"
               and e["p"].get("not_his")}
    close = {}
    for e in ev:
        if e["kind"] == "conv_close" and _refs(e).get("req") in his:
            close[_refs(e)["req"]] = e
    unanswered = []
    for req in sorted(his):
        c = close.get(req)
        if c is None:
            unanswered.append({"req": req, "close": None})
            continue
        if c["label"] == "answered" or c["p"].get("reason") == "stopped":
            continue
        runs = {r for r, q in run_req.items() if q == req}
        if c["label"] == "silent" and runs & not_his:
            continue
        unanswered.append({"req": req, "close": c["label"], "reason": c["p"].get("reason")})
    acts = {}                                       # effect → the act, its request and its receipt
    for e in ev:
        r = _refs(e)
        if e["kind"] == "conv_effect" and e["label"] == "claimed":
            args = e["p"].get("args") or {}
            acts[r.get("effect")] = {"t": e["t"], "req": r.get("req"), "run": r.get("run"),
                                     "name": _act_name(e["p"].get("tool", ""), args), "done": None, "result": {}}
        elif e["kind"] == "conv_effect" and e["label"] == "receipt" and r.get("effect") in acts:
            a = acts[r["effect"]]
            a["done"], a["status"], a["result"] = e["p"].get("done"), e["p"].get("status"), _result(e["p"].get("result"))
    answered = {req for req, c in close.items() if c["label"] == "answered"}
    by_req: dict = {}
    for a in sorted(acts.values(), key=lambda a: a["t"]):
        by_req.setdefault(a["req"], []).append(a)
    off = {a["req"] for e, a in acts.items() if e in apart}
    by_req = {req: xs for req, xs in by_req.items() if req not in off}
    no_landed = sorted(req for req, xs in by_req.items() if req in answered and not any(a["done"] in LANDED for a in xs))
    dup = []
    for req, xs in by_req.items():
        failed_edit = False
        for a in xs:
            cls = kinds.get(a["name"], set())
            if "edit" in cls and a["done"] not in LANDED:
                failed_edit = True
            elif "add" in cls and a["done"] in LANDED and failed_edit:
                dup.append({"req": req, "act": a["name"]})
    field_rejects = [a["name"] for a in acts.values()
                     if a["req"] not in off and a.get("status") != "ok" and a["result"].get("field")]
    calls = sum(1 for e in ev if e["kind"] == "conv_run" and e["label"] == "model_done")
    last_word: dict = {}
    for e in ev:
        if e["kind"] == "conv_run" and e["label"] == "input" and _refs(e).get("req"):
            ts = [x.get("t") for x in e["p"].get("entries") or () if isinstance(x.get("t"), (int, float))]
            if ts:
                req = _refs(e)["req"]
                last_word[req] = max(last_word.get(req, 0), int(max(ts)))
    lines: dict = {}                                # req → {label: the first instant}: what sounded, else what was said
    for e in ev:
        req = _refs(e).get("req")
        if e["kind"] == "conv_mouth" and e["label"] in ("started", "say") and e["t"] >= last_word.get(req, 1 << 62):
            lines.setdefault(req, {}).setdefault(e["label"], e["t"])
    waits = [(x.get("started") or x.get("say")) - last_word[r] for r, x in lines.items() if r in answered]
    return {"requests": len(his), "answered": len(answered), "unanswered": len(unanswered),
            "unanswered_detail": unanswered, "acts": len(acts), "not_comparable": len(off), "no_landed": len(no_landed),
            "dup_creates": len(dup), "dup_detail": dup, "field_rejects": len(field_rejects),
            "field_reject_acts": sorted(set(field_rejects)), "model_calls": calls,
            "calls_per_req": round(calls / len(answered), 2) if answered else None,
            "first_sound_p50_ms": _pct(waits, 0.5), "first_sound_p95_ms": _pct(waits, 0.95), "first_sound_n": len(waits)}


# ── the model ─────────────────────────────────────────────────────────────────────────────────────────────────────


def load_env(files: list[str]) -> None:
    """The provider keys, from files outside the tree (never printed)."""
    from dotenv import load_dotenv
    for f in files or ():
        load_dotenv(f, override=True)


def seat_spec(seat: str | None):
    """`<provider>/<model>` → a `ModelSpec` with the base URL the model table gives that provider; None: the table's
    voice seat as it stands."""
    from nucleo.llm.model_spec import ModelSpec, spec_from_config
    if not seat:
        return spec_from_config()
    provider, _, model = seat.partition("/")
    table = json.loads((Path(__file__).resolve().parents[3] / "config" / "models.default.json").read_text())
    urls = [r.get("base_url") for s in table["services"].values() if isinstance(s, dict)
            for r in (s.get("titular"), s.get("failover"), s.get("lead")) if isinstance(r, dict)
            and r.get("provider") == provider and r.get("base_url")]
    if not urls:
        raise SystemExit(f"no base URL for provider {provider!r} in the model table")
    return ModelSpec(model=model, base_url=urls[0], provider=provider)


def _catalog_and_prefix():
    from nucleo.conversation_host import prefix
    from nucleo.conversation_host.acts import HostTools
    tools = HostTools()
    catalog = tools.catalog()
    return tools, catalog, prefix.current(catalog)


# ── seat ──────────────────────────────────────────────────────────────────────────────────────────────────────────


def parts_of(p: dict, prefix: str):
    """A recorded `prompt` event back into the parts the model read: HIM and the TAIL were recorded joined."""
    from conversation.composer.blocks import Title
    from conversation.ports import PromptParts, Turn
    state = str(p.get("state") or "")
    cut = state.find(f"\n\n{Title.NOW.value}")
    him, tail = (state[:cut], state[cut + 2:]) if state.startswith(Title.HIM.value) and cut >= 0 else ("", state)
    turns = tuple(Turn(t.get("role", "system"), "", t.get("text", "")) for t in p.get("conversation") or ())
    voice = "· voice ·" in str(p.get("input") or "")
    return PromptParts(prefix=prefix, state=tail, conversation=turns, input=str(p.get("input") or ""), him=him,
                       channel="voice" if voice else "text")


def recorded_first(ev: list[dict]) -> dict:
    """Per run, the first thing the recorded model did: a tool's name, or its order."""
    first: dict = {}
    for e in ev:
        run = _refs(e).get("run")
        if not run or run in first:
            continue
        if e["kind"] == "conv_effect" and e["label"] in ("claimed", "read"):
            first[run] = _act_name(e["p"].get("tool", ""), e["p"].get("args") or {})
        elif e["kind"] == "conv_run" and e["label"] == "command" and e["p"].get("command") in ("reply", "no_reply"):
            first[run] = e["p"]["command"]
    return first


async def _one(model, parts, catalog, run_id: str) -> dict:
    from conversation.ports import Command, Done, Failed, ToolCall
    t0, got, usage = time.monotonic(), None, {}
    async for x in model.stream(parts, catalog, run_id=run_id, model_id="bench"):
        if isinstance(x, Done):
            usage = x.usage or {}
        elif isinstance(x, Failed):
            return {"failed": x.reason, "ms": int((time.monotonic() - t0) * 1000)}
        elif got is None and isinstance(x, (Command, ToolCall)):
            got = x
    out = {"ms": int((time.monotonic() - t0) * 1000), "prompt_tokens": usage.get("prompt_tokens"),
           "cached": usage.get("prompt_cache_hit_tokens"), "model": usage.get("model")}
    if isinstance(got, Command):
        out.update(first=got.name, not_his=bool(got.args.get("not_his")))
    elif got is not None:
        out.update(first=_act_name(got.name, got.args))
    return out


def seat(ev: list[dict], spec, limit: int | None = None) -> dict:
    from nucleo.conversation_host.model import FastModel
    _tools, catalog, prefix = _catalog_and_prefix()
    reads = {t.name for t in catalog if str(getattr(t.effect_class, "value", "")) == "read"}
    model, before = FastModel(spec=spec), recorded_first(ev)
    prompts = [e for e in ev if e["kind"] == "conv_run" and e["label"] == "prompt"][:limit]
    rows, loop = [], asyncio.new_event_loop()
    try:
        for i, e in enumerate(prompts):
            parts = parts_of(e["p"], prefix)
            owed = bool(parts.conversation) and parts.conversation[-1].role == "user"
            got = loop.run_until_complete(_one(model, parts, catalog, f"bench{i}"))
            rows.append({**got, "owed": owed, "recorded": before.get(_refs(e).get("run")),
                         "prefix_match": hashlib.sha256(prefix.encode()).hexdigest()[:12] == e["p"].get("prefix_hash")})
    finally:
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()
    ok = [r for r in rows if "failed" not in r]
    silent = [r for r in ok if r.get("first") == "no_reply" and not r.get("not_his")]
    owed = [r for r in ok if r["owed"]]
    ms = [r["ms"] for r in ok]
    return {"seat": f"{spec.provider}/{spec.model}", "prompts": len(rows), "failed": len(rows) - len(ok),
            "silent_on_his_turn": len(silent), "owed": len(owed),
            "owed_answered": sum(1 for r in owed if r.get("first") == "reply"),
            "first_is_read": sum(1 for r in ok if r.get("first") in reads),
            "same_first_as_recorded": sum(1 for r in ok if r.get("first") == r["recorded"]),
            "call_p50_ms": _pct(ms, 0.5), "call_p95_ms": _pct(ms, 0.95),
            "prefix_matches_recorded": sum(1 for r in rows if r["prefix_match"]), "rows": rows}


# ── design ────────────────────────────────────────────────────────────────────────────────────────────────────────


class RecordedHim:
    """The `Memory` port of a replay: HIM as the recorded prompt nearest before now held it; nothing else."""

    def __init__(self, ev: list[dict], now_ms) -> None:
        from conversation.composer.blocks import Title
        self.now_ms, self._hims = now_ms, []
        for e in ev:
            if e["kind"] == "conv_run" and e["label"] == "prompt":
                state = str(e["p"].get("state") or "")
                if state.startswith(Title.HIM.value):
                    cut = state.find(f"\n\n{Title.NOW.value}")
                    self._hims.append((e["t"], state[len(Title.HIM.value) + 1:cut if cut >= 0 else None]))

    async def state_blocks(self, account, *, budget_tokens):
        return []

    async def him(self, account, *, budget_tokens):
        from conversation.ports import Block
        now = self.now_ms()
        text = next((h for t, h in reversed(self._hims) if t <= now), self._hims[0][1] if self._hims else "")
        return Block("HIM", text)

    async def ended(self, account, *, since_ms):
        return []

    async def recall(self, account, query, *, k, budget_ms=None, lexical_only=False, line_chars=160, score_with=""):
        return []


def recorded_calls(ev: list[dict]) -> list[dict]:
    calls, by_effect = [], {}
    for e in ev:
        r = _refs(e)
        if e["kind"] == "conv_effect" and e["label"] in ("claimed", "read"):
            c = {"t_ms": e["t"], "tool": e["p"].get("tool"), "args": e["p"].get("args") or {},
                 "act": e["label"] == "claimed"}
            calls.append(c)
            if r.get("effect"):
                by_effect[r["effect"]] = c
        elif e["kind"] == "conv_effect" and e["label"] == "receipt" and r.get("effect") in by_effect:
            by_effect[r["effect"]].update(status=e["p"].get("status"), result=e["p"].get("result"),
                                          done=e["p"].get("done"))
    return calls


def design(ev: list[dict], spec) -> dict:
    from conversation.replay import Replay
    from conversation.testing.recorded import DIVERGED, UNRECORDED, RecordedTools
    from nucleo.conversation_host import config
    from nucleo.conversation_host.model import FastModel
    from tests.conversation.tools.export_manager_session import convert
    host, catalog, prefix = _catalog_and_prefix()
    signals, _pieces = convert([{**e, "ts_ms": e["t"]} for e in ev], words=True)
    signals.sort(key=lambda s: s["t_ms"] if "t_ms" in s else s["window"][1])
    cfg, _problems = config.build()
    holder: dict = {}
    tools = RecordedTools(catalog, recorded_calls(ev), now_ms=lambda: holder["rep"].clock.now_ms())
    memory = RecordedHim(ev, lambda: holder["rep"].clock.now_ms())
    rep = holder["rep"] = Replay(signals, config=cfg, model=FastModel(spec=spec), tools=tools, memory=memory,
                                 prefix=prefix)
    rep.run()
    seen = [o for _n, o, _e in tools.outcomes]
    out = measures(from_telemetry(rep.tel.events),
                   apart=frozenset(e for _n, o, e in tools.outcomes if o != "answered" and e))
    return {"seat": f"{spec.provider}/{spec.model}", **out, "tool_calls": len(seen),
            "diverged": seen.count(DIVERGED), "unrecorded_reads": seen.count(UNRECORDED),
            "answered_by_record": seen.count("answered")}


# ── the command line ──────────────────────────────────────────────────────────────────────────────────────────────


def _show(got: dict) -> None:
    print(json.dumps({k: v for k, v in got.items() if k != "rows"}, ensure_ascii=False, indent=1, default=str))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    ap.add_argument("bench", choices=("measures", "seat", "design"))
    ap.add_argument("export")
    ap.add_argument("--seat", help="<provider>/<model>; default: the model table's voice seat")
    ap.add_argument("--env", action="append", default=[], help="a file with the provider keys (repeatable)")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args(argv)
    load_env(args.env)
    ev = load(args.export)
    if args.bench == "measures":
        _show(measures(ev))
    elif args.bench == "seat":
        _show(seat(ev, seat_spec(args.seat), args.limit))
    else:
        _show(design(ev, seat_spec(args.seat)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
