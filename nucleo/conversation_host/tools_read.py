"""The `Tools` port of a switched session: READS only (V2-941, the F1 plan §4.4).

  web_search(query)              `search.find` with the model's proposal and NO judge: the route is the service's
                                 own reading of the proposal, and the turn's classifier is never asked
  read_widget(widget, question)  the widget its name or alias declares: its own answer (`widget_read.lookup`), else
                                 what it holds — with ALL its actions, grouped by the screen each is offered on,
                                 and their fields
  read_state(topic)              one topic of his state `declared.json` declares (`state_topics`), by its reader
  recall(query)                  his memory through `memory.api.query`, with no reinforcement (a read leaves nothing)
  about_self(topic)              the agent's own catalogue entry and the live facts it names
  find_tool(query)               this catalogue, by name

Each class is DERIVED, never listed: a tool's act is a type of the event vocabulary when it has one (leaving → it
leaves, anything else declared → a local write), and a tool with no type is a read only when all it declares is
reading (§1.9). Every door runs in a thread; a failure is a `failed` result the model sees, never an exception in the
loop. Each result carries ONE text evidence (v3.1 §1.10 bis): its id, where it came from, and the figures of its text
as numbers (`figures.py`), so a claim is checked by value against what the read actually returned.
"""
from __future__ import annotations

import ast
import asyncio
import json
from decimal import Decimal
import uuid
from dataclasses import replace
from search.candidacy import has_amount
from typing import Callable

from conversation.ports import ToolResult, ToolSpec
from conversation.types import EffectClass, Evidence
from nucleo.conversation_host.declared import declared
ID_PREFIXES = {"ev_": "legacy: a piece of evidence"}  # its ids' kinds (runtime_ids)


def derive(act: str, reads_only: bool) -> EffectClass:
    """The class of a tool from what it declares (§1.9)."""
    if act:
        from nucleo.events import vocabulary
        t = vocabulary.of(act)
        if t is not None:
            return EffectClass.LEAVES if t.direction == vocabulary.OUT else EffectClass.WRITE
    return EffectClass.READ if reads_only else EffectClass.WRITE


def _obj(args, optional: dict | None = None, describe: dict | None = None) -> dict:
    """A read's schema from its declaration: its required args, its optional ones, each with what it is (declared)."""
    say = {**(describe or {}), **(optional or {})}
    props = {k: (say[k] if isinstance(say.get(k), dict) else {"type": "string", **({"description": say[k]} if k in say else {})})
             for k in [*args, *(optional or {})]}
    return {"type": "object", "required": list(args), "properties": props}


#: name → (schema, core, reads only, what it is for). The purpose is data the model reads (the prefix's READS line and
#: the tool's own description): what each read reaches, never how to behave.
SPECS: dict[str, tuple[dict, bool, bool, str]] = {
    name: (_obj(r["args"], r.get("optional"), r.get("describe")), r["core"], r["reads"], r["about"])
    for name, r in declared()["reads"].items()}      # declared data (`declared.json`), read once


def _topics(schema: dict) -> dict:
    """`about_self`'s topic is a closed enum: the ids of the agent's own catalogue (`nucleo/self/catalog.json`)."""
    from nucleo.self import about
    return {**schema, "properties": {**schema["properties"], "topic": {"type": "string", "enum": about.topics()}}}


def catalog() -> list[ToolSpec]:
    return [ToolSpec(name, _topics(schema) if name == "about_self" else schema, act="",
                     effect_class=derive("", reads), core=core, about=about)
            for name, (schema, core, reads, about) in SPECS.items()]


def _text_evidence(source: str, data) -> tuple[Evidence, ...]:
    """One evidence for what a read returned: a fresh id, its source, and the figures of its text."""
    from nucleo.conversation_host.figures import figures, identifiers, percents
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, default=str)
    return (Evidence(f"ev_{uuid.uuid4().hex[:12]}", source, numbers=figures(text), percents=percents(text),
                     identifiers=identifiers(text)),)


def _candidate_evidence(data, row):
    source = "search:" + row["source"]
    common = dict(entity=row["title"], set_id=data["set_id"], candidate_id=row["candidate_id"],
                  expires_ms=data["expires_ms"], revision=data["revision"])
    if fact := row.get("fact"):
        yield Evidence(row["evidence_id"], source, **common, metric=fact["metric"], unit=fact["unit"],
                       value=fact["value"], period=fact["period"])
    for item in row.get("facts", ()):
        if has_amount(item.get("value")):
            item["monetary"] = True
            continue
        ev, = _text_evidence(source, item.get("value"))
        if ev.numbers or ev.identifiers:
            yield replace(ev, **common, metric=str(item["label"]))
    if not row.get("fact") and not row.get("subtitle_clipped") and not has_amount(row.get("subtitle")):
        ev, = _text_evidence(source, row.get("subtitle", ""))
        if ev.numbers or ev.identifiers:
            yield replace(ev, **common)


def _search(args: dict, find: Callable, history=None) -> ToolResult:
    import time
    from conversation.config import Config
    from observability.evidence import exchange
    from search.result import detail
    started, history = time.monotonic(), history if history is not None else {}
    data = {}
    try:
        if "candidate_id" in args:
            data = detail(history, args["candidate_id"])
        elif str(args.get("query") or "").strip():
            res = find(str(args["query"]), proposal="web_search", judge=None)
            data = res.shown(history, Config().evidence_ttl_ms, limit=8)
            data.update(answer=res.answer, answered=bool(res.answer), sources=res.source_rows()[:8], route=res.route)
            if res.failure:
                data["failure"] = res.failure
        else:
            data = {"state": "invalid", "candidates": []}
        ev = tuple(e for row in data["candidates"] for e in _candidate_evidence(data, row))
        if data.get("answer"):
            sources = ",".join(str(r.get("url") or r.get("name") or "") for r in data["sources"][:4])
            general, = _text_evidence("search:" + sources, data["answer"])
            values = {e.value for e in ev if e.is_price}
            quantity, _, unit = data["answer"].strip().partition(" ")
            data["plain_answer"] = (quantity.replace(",", ".", 1).replace(".", "", 1).isdecimal() and unit.isalpha()
                                    and not has_amount(data["answer"]) and values.isdisjoint(general.numbers))
            general = replace(general, numbers=tuple(n for n in general.numbers if n not in values))
            if not ev or general.numbers or general.identifiers:
                ev += (general,)
        return ToolResult("ok" if data["state"] in ("ok", "empty", "partial") else "failed", data, ev)
    finally:
        exchange("search", "conversation", data.get("state", "error"), started, data.get("set_id") or started,
                 count=len(data.get("candidates", [])), candidate=data.get("selected", ""))


def _structured_evidence(source, data, id_field="id", prose=""):
    from nucleo.conversation_host.figures import structured, evidence_numbers
    fields = structured(data, id_field, prose)
    for key in ("numbers", "percents"):
        fields[key] = tuple(evidence_numbers(fields[key]))
    return (Evidence(f"ev_{uuid.uuid4().hex[:12]}", source, **fields),)


def _record_evidence(source, text):
    """Recall joins his entries with newlines. Decode only complete JSON containers, leaving prose intact."""
    if not isinstance(text, str):
        return _structured_evidence(source, text)

    decoder = json.JSONDecoder(parse_float=Decimal)
    records, prose, start = [], [], 0
    body = text + "\n"  # The final entry has the same boundary as every other entry.
    while start < len(text):
        end = body.index("\n", start)
        line = body[start:end]
        if line.lstrip().startswith(("{", "[")):
            # One JSON record can span lines. Never consume a JSON prefix of prose.
            try:
                record, stop = decoder.raw_decode(body, start + len(line) - len(line.lstrip()))
            except ValueError:
                stop = None
            if stop is not None and not body[stop:body.index("\n", stop)].strip():
                records.append(record)
                start = body.index("\n", stop) + 1
                continue
        prose.append(line)
        start = end + 1
    return (_structured_evidence(source, records, prose="\n".join(prose)) if records
            else _text_evidence(source, text))


def _widget(args: dict) -> ToolResult:
    """The widget its argument names — the catalogue id, else by the names and aliases each manifest declares
    (`widget_read.resolve`) — answering the question, else what it holds."""
    from widgets import read as widget_read
    named, q = str(args.get("widget") or ""), str(args.get("question") or "")
    wid = widget_read.resolve(named)
    if wid is None:
        from widgets import runtime
        return ToolResult("failed", {"reason": "no_such_widget", "named": named,
                                     "widgets": sorted(str(w.get("id")) for w in runtime.catalog() if w.get("id"))})
    if (query := _query(args.get("query"))) is not None:
        from widgets import rows
        got = rows.plan(wid, "list", query)            # the widget's one query door: a read, it writes nothing
        data = {"widget": wid, **{k: v for k, v in got.items() if k not in ("ok", "op", "confirm")}}
        identity = rows.spec(wid, got.get("collection")).get("id") or "id"
        values = [got.get(k) for k in ("rows", "n", "more")]
        return ToolResult("ok" if got.get("ok") else "failed", data,
                          _structured_evidence(f"widget:{wid}", values, identity))
    from nucleo.conversation_host.memory_read import widget_facts
    facts = widget_facts(wid, every_screen=True)      # every action, grouped by the screen it is offered on
    text = widget_read.lookup(wid, q) or facts["holds"]
    from widgets import rows, rows_range
    queries = rows_range.abouts(rows.declared(wid))      # the collections a `query` reads, each with what it holds
    return ToolResult("ok" if text or facts["actions"] else "failed",
                      {"widget": wid, "text": text or "nothing readable", "actions": facts["actions"],
                       "fields": facts["fields"], **({"queries": queries} if queries else {})},
                      _record_evidence(f"widget:{wid}", text or ""))


def _query(raw) -> dict | None:
    """A read's structured query, as the model wrote it (an object, or the same as JSON text); None when it wrote none."""
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except ValueError:             # the same object written as a literal ({'k': 'v'}); anything else raises:
            raw = ast.literal_eval(raw)    # the read fails and the model sees why (`call`)
    return raw if isinstance(raw, dict) and raw else None


def _topic(args: dict) -> ToolResult:
    """One topic of his state that `declared.json` declares (`state_topics`), read now by its reader."""
    from nucleo.conversation_host import memory_read
    name = str(args.get("topic") or "").strip().lower()
    topics = list(declared()["state_topics"])
    if name not in topics:
        return ToolResult("failed", {"reason": "no_such_topic", "topic": name, "topics": topics})
    text = memory_read.topic(name)
    return ToolResult("ok", {"topic": name, "text": text or "nothing now"}, _text_evidence(f"state:{name}", text))


def _recall(args: dict) -> ToolResult:
    """The memory's one door (`memory.api.recall`, prompt composer F4): by `where` and a window. Each line with its
    date, lane and id (forget or correct by id). Evidence for a figure is his memory and HIS words only; what we said
    comes back apart (`ours`), read and never evidence for itself."""
    from memory import api as memory
    from nucleo.conversation_host import config
    got = memory.recall(str(args.get("query") or ""), where=str(args.get("where") or "own"),
                        since_ms=_ms(args.get("since")), until_ms=_ms(args.get("until"), end=True),
                        embed_budget_ms=config.build()[0].recall_embed_ms,
                        who=str(args.get("who") or ""), on=str(args.get("on") or ""))
    lines = [{k: x[k] for k in ("id", "created", "day", "by", "lane", "who", "entity", "text") if x.get(k)}
             for x in got["lines"]]
    said = {k: got[k] for k in ("with", "candidates", "unresolved", "unchecked", "covers", "shown", "total", "before",
                                "owned")
            if got.get(k)}   # who/on: whose every line is, and what a cut left out, as data
    return ToolResult("ok", {"lines": lines, **said} if lines else {"lines": [], "found": "nothing", **said},
                      _record_evidence("memory", got["his"]) if got["his"] else ())


def _ms(when, *, end: bool = False) -> int:
    """A day or a minute of HIS local time (YYYY-MM-DD[THH:MM]) → epoch ms, in his zone at that instant — the zone NOW
    is written in (the `Clock` port's); a bare day as the window's end is its last moment. 0 when absent: no bound.
    An unreadable one fails the read — the model sees why, never a window silently dropped."""
    from datetime import datetime, timedelta, timezone
    from nucleo.conversation_host.clock import SystemClock
    if not str(when or "").strip():
        return 0
    t = datetime.fromisoformat(str(when).strip()).replace(tzinfo=None)
    if end and len(str(when).strip()) == 10:
        t += timedelta(days=1, milliseconds=-1)
    offset = SystemClock().zone(int(t.replace(tzinfo=timezone.utc).timestamp() * 1000))[0]
    return int(t.replace(tzinfo=timezone(timedelta(minutes=offset))).timestamp() * 1000)


def _about(args: dict) -> ToolResult:
    """The entry's card in his language and the live facts it names, read now — its build among them."""
    from nucleo.self import about, snapshot
    e = about.entry(str(args.get("topic") or ""))
    cards = about.words().get("topics") or about.words("en").get("topics") or {}
    data = {"topic": e["id"], "card": cards.get(e["id"]) or {}, "live": snapshot.fields(e.get("needs") or ())}
    return ToolResult("ok", data, _text_evidence(f"self:{e['id']}", data))


def _find(args: dict) -> ToolResult:
    q = str(args.get("query") or "").strip().lower()
    return ToolResult("ok", {"tools": [n for n in SPECS if not q or q in n]})


class ReadTools:
    """`find` is the search service's door (injected in tests: nothing here leaves the machine by itself)."""

    def __init__(self, find: Callable | None = None) -> None:
        self._find = find
        self._presented = {}

    def catalog(self) -> list[ToolSpec]:
        return catalog()

    def _door(self, name: str) -> Callable[[dict], ToolResult] | None:
        if name == "web_search":
            find = self._find
            if find is None:
                import search
                find = search.find
            return lambda a: _search(a, find, self._presented)
        return {"read_widget": _widget, "read_state": _topic, "recall": _recall, "about_self": _about,
                "find_tool": _find}.get(name)

    async def call(self, name: str, args: dict, *, effect_id: str | None, idempotency_key: str | None,
                   deadline_mono_ms: int) -> ToolResult:
        door = self._door(name)
        if door is None:
            return ToolResult("rejected", {"reason": "unknown_tool", "tool": name})
        try:
            return await asyncio.to_thread(door, args if isinstance(args, dict) else {})
        except Exception as e:  # noqa: BLE001 — a read that fails is a result the model sees, never a crash
            return ToolResult("failed", {"tool": name, "error": f"{type(e).__name__}: {str(e)[:160]}"})
