"""The `Model` port over the engine's fast client (V2-941, the F1 plan §4.7): the voice's model from the routing
table (`deepseek-flash`), chosen per invocation, never a global model env.

`PromptParts` → messages: `[system: prefix] + conversation + [system: state] + [user: input] + steps`. The model's
two orders are tools of its own (`reply`, `no_reply`) offered beside the catalogue, so they arrive as structured
calls. Text deltas → `TextDelta`; the end → `Done` with what the client measured; then each call it gathered: an
order → `Command`, any other → `ToolCall`. A failure is the provider's when it carries an HTTP status or is a transport error, ours when it
is one of Python's programming errors (`provider_failure.is_engine_fault`, criterion R1): `Failed(whose=…)`.

The client's own retry and relay act only BEFORE anything was emitted (a blip, or a stand-in for the same request),
so nothing said is said twice; once it gives up, the run says the failure and the proof counts it. A cut MID-BODY the
client does not re-send (its voice path may have spoken); here nothing leaves before the stream ends but text, so a
transport cut with no text yielded is re-sent whole, `RESENDS` times, and `Done` says it (`resent`).

The shadow reading stays outside the gateway and the replay record.
"""
from __future__ import annotations

import asyncio
import itertools
import json
import time
from typing import Any, AsyncIterator

from conversation.ports import (RELAY, UNCLAIMED, Command, Done, Failed, PromptParts, TextDelta, ToolCall, ToolResult,
                                ToolSpec)

from conversation.types import EffectClass
from conversation.manager.claims import OPS       # the package's own operations, never a second list
from nucleo.conversation_host.declared import declared
from nucleo.self import presentation as _presentation

#: the shapes of a claim (`declared.json`, data the code reads): a figure that IS in the evidence, and one computed
#: from it — its operation (the package's own, never a second list) and operands part of the claim, never optional
FACT = declared()["fact"]
DERIVED = {**declared()["derived"],
           "properties": {**declared()["derived"]["properties"], "op": {"type": "string", "enum": sorted(OPS)}}}
#: the manager's orders, as the model sees them
ORDERS = {
    "reply": {"type": "object", "required": ["lang", "text"], "properties": {
        "lang": {"type": "string", "description": "the language the entry you answer is WRITTEN in, as its code (en, es, "
                                                  "fr…) — read off his words, never off the widgets' names"},
        "text": {"type": "string", "description": "in `lang`"},
        "claims": {"type": "array", "items": {"anyOf": [FACT, DERIVED]}},
        "complete": {"type": "boolean"}, "later": {"type": "boolean"}, "offers": {"type": "boolean"},
        **({"told": {"type": "array", "maxItems": _presentation.cap(), "items": {
            "type": "object", "required": ["id", "said"], "properties": {
                "id": {"type": "string", "enum": _presentation.ids()},
                "said": {"type": "string", "description": "the exact words of THIS reply that carry the point"}}},
                     "description": "the presentation points (PRESENT) this reply tells"}}
           if _presentation.ids() else {})}},   # a genome with no points offers no empty enum
    "no_reply": {"type": "object", "required": ["reason"], "properties": {
        "reason": {"type": "string"}, "complete": {"type": "boolean"}, "not_his": {"type": "boolean"}}},
    **{name: {"type": "object", "properties": {}} for name in declared()["stops"]},   # each stop takes no argument at all
}


#: what the client measured that the run's `model_done` carries: which model and provider ANSWERED (after a relay,
#: the stand-in — `relayed_from` names the one that failed), so latency can be read by provider
DONE_KEYS = tuple(declared()["done_keys"])


def _measured(args: dict) -> dict:
    """A reply's figures that carry no claim, counted over OUR output (`figures.py`): a measure, never a gate in F1."""
    if not isinstance(args.get("text"), str):
        return args
    from nucleo.conversation_host.figures import figures
    values = [c.get("value") for c in args.get("claims") or () if isinstance(c, dict)]
    claimed = [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    loose = [f for f in figures(args["text"]) if not any(abs(f - v) <= 0.005 * max(1.0, abs(v)) for v in claimed)]
    return {**args, UNCLAIMED: len(loose)}


def _fn(name: str, schema: dict, about: str = "") -> dict:
    if name == "task_say":  # The cached tool prefix is identical for every question.
        schema = {**schema, "properties": {**schema.get("properties", {}), "reading": declared()["answer_reading"]},
                  "required": [*schema.get("required", ()), "reading"]}
    fn = {"name": name, "parameters": schema or {"type": "object", "properties": {}}}
    if about:
        fn["description"] = about
    return {"type": "function", "function": fn}


def _reply_with_opener(schema: dict, openers: list[str]) -> dict:
    """`reply` with its `opener` right after `lang` and before `text`: the model writes its first words (the opener of
    its language, the only value allowed) and `text` goes on from them, in one message — never a second greeting."""
    props = dict(schema["properties"])
    after = {"opener": {"type": "string", "enum": openers, "description": declared()["presentation"]["field"]}}
    ordered = {"lang": props.pop("lang"), **after, **props}
    return {**schema, "properties": ordered}


def tools_for(catalog: list[ToolSpec], alerted: bool = False) -> list[dict]:
    stops = declared()["stops"]                     # a stop says what it stops: the model chooses it from his words
    from nucleo.self import snapshot
    openers = _presentation.openers(snapshot.name()) if _presentation.window() else []
    orders = {**ORDERS, **({"reply": _reply_with_opener(ORDERS["reply"], openers)} if openers else {})}
    def checked(schema, key="input_complete"):
        if not alerted:
            return schema
        return {"type": "object", **schema, "properties": {**schema.get("properties", {}), key: declared()["input_complete"]},
                "required": [*schema.get("required", ()), key]}
    return [_fn(t.name, checked(t.schema) if t.effect_class is EffectClass.WRITE else t.schema, t.about)
            for t in catalog] + [_fn(n, checked(s, "input_complete" if n in stops else "complete"), stops.get(n, ""))
                                 for n, s in orders.items()]


def _result(res: ToolResult) -> str:
    return json.dumps({"status": res.status, "data": res.data, "evidence": [e.to_json() for e in res.evidence]},
                      ensure_ascii=False, default=str)


def messages(p: PromptParts) -> list[dict]:
    """The prompt's layers in their order (`PromptParts.layers`): a system message per text layer, today's turns as
    user and assistant messages with a line of what ended or was folded as a system one in its place, his batch as the
    user's."""
    roles = {"user": "user", "agent": "assistant", "system": "system"}
    out: list[dict] = []
    for layer in p.layers():
        if layer.role == "turns":
            out += [{"role": roles.get(t.role, "assistant"), "content": t.text} for t in layer.content]
        else:
            out.append({"role": layer.role, "content": layer.content})
    for call, res in p.steps:
        out.append({"role": "assistant", "content": "", "tool_calls": [{
            "id": call.call_id, "type": "function",
            "function": {"name": call.name, "arguments": json.dumps(call.args, ensure_ascii=False)}}]})
        out.append({"role": "tool", "tool_call_id": call.call_id, "content": _result(res)})
    return out


#: a provider cut mid-body with nothing yielded yet is re-sent this many times (the guard's deadline still bounds it)
RESENDS = 1
#: a disposable engine only (`sandbox.is_sandbox()`): the titular holds its stream and sends nothing, so the run's
#: deadline sends the step to the stand-in — the relay driven live
HANG_TITULAR = "ZAELAR_CONVERSATION_HANG_TITULAR"


def _hangs() -> bool:
    import os

    from nucleo.conversation_host import sandbox
    return (os.getenv(HANG_TITULAR) or "").strip() == "1" and sandbox.is_sandbox()


def max_tokens(channel: str) -> int | None:
    """A generous ceiling on what the model writes for this channel (genesis `conversation.max_tokens`): never a
    cutting one — an order carries its claims too. None: the client's own default."""
    import genome
    got = ((genome.genesis().get("conversation") or {}).get("max_tokens") or {}).get(channel)
    return max(int(got), ORDER_ROOM) if isinstance(got, int) and got > 0 else None


#: the least a call may write: an order carries its text AND its claims — a ceiling below this cuts the order itself
ORDER_ROOM = 512


def _question(ask_id):
    """The artefact is a proxy for the presentation. Never substitute the task the model selected."""
    from nucleo.circuit import asker
    from nucleo.cli.worker_api_asks import open_asks
    for row in open_asks():
        if row["ask_id"] == ask_id:
            art = asker.artefact(row["task_id"])
            if art.get("ask_id") == ask_id:
                held = art.get("retained") or {}
                act = art.get("event") or held.get("kind") or held.get("action")
                return art.get("question") or "", act if held and asker.kind_of(art) == asker.KIND_CONSENT else None
    return "", None


async def _veto(client, spec, question, words, act):
    start = time.monotonic()
    messages = [{"role": "system", "content": declared()["answer_veto"]},
                {"role": "user", "content": json.dumps(dict(question=question, words=words, act=act))}]
    try:
        answer = await asyncio.wait_for(client.complete(messages, spec=spec, max_tokens=8, no_thinking=True), 8)
        verdict = answer.strip() if answer.strip() in ("clear", "veto") else "unknown"
    except Exception:  # noqa: BLE001 — no verdict on timeout or provider failure
        verdict = "unknown"
    return verdict, round((time.monotonic() - start) * 1000)


_judges = set()


def _observe(state, bound, reading, judge):
    from nucleo.conversation_host.acts_tasks import trace_answer

    def receipt(status, rows, cut):
        def report(task=None):
            verdict, ms = "n/a", None
            if task:
                verdict, ms = ("unknown", None) if task.cancelled() or task.exception() else task.result()
            for actual, outcome in rows or [(None, status)]:
                trace_answer(state, "task_say", bound, actual, outcome, reading=reading, judge=verdict,
                             judge_ms=ms, cut=cut, presented="artefact", status=status)
        if judge:
            judge.add_done_callback(report)
        else:
            report()
    return receipt


class FastModel:
    """`client` is the engine's `FastClient` (or a double with its `stream`); `spec()` the routing table's voice
    model, read per call."""

    def __init__(self, client=None, spec=None) -> None:
        self._client, self._spec = client, spec
        self._ids = itertools.count(1)

    def _parts(self):
        client = self._client
        if client is None:
            from nucleo.llm.fast_client import FastClient
            client = self._client = FastClient()
        spec = self._spec() if callable(self._spec) else self._spec
        if spec is None:
            from nucleo.llm.model_spec import spec_from_config
            spec = spec_from_config()
        return client, spec

    async def stream(self, prompt: PromptParts, tools: list[ToolSpec], *, run_id: str,
                     model_id: str) -> AsyncIterator[Any]:
        from conversation.manager.before_model import observation
        from nucleo.conversation_host import routing
        state = observation.get()
        calls: list[tuple[str, dict]] = []
        metrics: dict = {}
        for attempt in range(1 + RESENDS):
            calls.clear()
            metrics.clear()
            said = False
            try:
                client, spec = self._parts()
                if model_id != RELAY and _hangs():
                    await asyncio.sleep(3600)       # cut by the run's own deadline, never by this
                if model_id == RELAY:               # the run's deadline passed on the titular: its stand-in, or none
                    from nucleo.llm.fast_client import relay_spec_for
                    spec = relay_spec_for(spec, "voice")
                    if spec is None:
                        yield Failed("no stand-in", "provider")
                        return
                # every answer is an ORDER (a read, `reply` or `no_reply`): the provider is told a tool call is required
                async for chunk in client.stream(messages(prompt), spec=spec, tools=tools_for(tools, prompt.alerted),
                                                 on_tool_call=lambda name, args: calls.append((name, args)),
                                                 metrics=metrics, role="voice", tool_choice="required",
                                                 max_tokens=max_tokens(prompt.channel)):
                    if chunk:
                        said = True
                        yield TextDelta(chunk)
                if attempt:
                    metrics["resent"] = attempt
                break
            except Exception as e:  # noqa: BLE001 — every failure becomes an event the run handles, whose it is said
                from nucleo.llm import fast_client, provider_failure
                if not said and attempt < RESENDS and fast_client._is_transient(e):
                    # nothing left this port yet — the gathered calls are yielded only once the stream is over — so
                    # the provider's cut mid-body is re-sent whole, as the client already does before the first chunk
                    continue
                yield Failed(f"{type(e).__name__}: {str(e)[:160]}", "ours" if provider_failure.is_engine_fault(e)
                             else "provider")
                return
        # the stream is over: what it measured is said BEFORE the calls it gathered — an order ends the run, and what
        # came after it would never be read
        dropped = [{"name": d.get("name"), "reason": d.get("reason"), "chars": d.get("chars")}
                   for d in metrics.get("dropped_tool_calls") or () if isinstance(d, dict)]   # never their words
        yield Done({**{k: metrics[k] for k in DONE_KEYS if k in metrics}, **({"dropped": dropped} if dropped else {})})
        if metrics.get("finish_reason") == "length":   # cut by the ceiling: a half order is never one to carry out
            yield Failed("length: the answer was cut by its token ceiling", "provider")
            return
        for name, args in calls:
            if name in ORDERS:
                if name == "reply" and isinstance(args, dict):   # the opener goes first by code; its points settle by what sounds
                    from nucleo.self import snapshot
                    args = _presentation.present(run_id, args, snapshot.name())
                yield Command(name, _measured(args if isinstance(args, dict) else {}))
            else:
                call_id = f"{run_id}:c{next(self._ids)}"
                args = dict(args) if isinstance(args, dict) else {}
                if name == "task_say":
                    value = args.pop("reading", None)   # gone before the gateway, tool, replay and idempotency key
                    if state and state["words"] and not args.get("again") and not args.get("mute_reminders"):
                        reading = value if value in declared()["answer_reading"]["enum"] else "not_an_answer"
                        bound, judge = routing.binding(state), None
                        try:
                            question, act = await asyncio.to_thread(_question, bound) if bound else ("", None)
                        except Exception:  # noqa: BLE001 — missing evidence cannot block the live route
                            question, act = "", None
                        if act and question:
                            judge = asyncio.create_task(_veto(client, spec, question, state["words"], act))
                            _judges.add(judge)
                            judge.add_done_callback(_judges.discard)
                        state["calls"][call_id] = _observe(state, bound, reading, judge)
                yield ToolCall(call_id, name, args)
