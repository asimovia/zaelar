"""Fast model port. Retry transport cuts only before streaming text and record every resend.
Keep each invocation's assessment out of tool arguments and replay."""
from __future__ import annotations

import asyncio
import itertools
import json
import logging
import os
import time
from decimal import Decimal
from typing import Any, AsyncIterator

from conversation.ports import (RELAY, UNCLAIMED, Command, Done, Failed, PromptParts, TextDelta, ToolCall, ToolResult,
                                ToolSpec)
from conversation.types import EffectClass
from conversation.manager.commands import WORK
from conversation.manager.claims import OPS       # the package's own operations, never a second list
from nucleo.conversation_host.declared import declared
from nucleo.self import presentation as _presentation

#: Computed claims require operands and an operation from the manager's own vocabulary.
FACT = declared()["fact"]
DERIVED = {**declared()["derived"],
           "properties": {**declared()["derived"]["properties"], "op": {"type": "string", "enum": sorted(OPS)}}}
#: the manager's orders, as the model sees them
ORDERS = {
    "reply": {"type": "object", "required": ["lang", "text", "work"], "properties": {
        "lang": {"type": "string", "description": "the language the entry you answer is WRITTEN in, as its code (en, es, "
                                                  "fr…) — read off his words, never off the widgets' names"},
        "text": {"type": "string", "description": "in `lang`"},
        "work": {"type": "string", "enum": list(WORK), "description": "action for work started, done or promised this turn. conversation for reads, questions, offers or history. mixed for both, including a view returning data. Put ONLY the factual answer or question in text. The system handles receipts."},
        "sole": {"type": "boolean", "description": "True only for a standalone request fully satisfied by ONE call. False for multiple goals, conditions or missing steps."},
        "claims": {"type": "array", "items": {"anyOf": [FACT, DERIVED]}},
        "complete": {"type": "boolean"}, "later": {"type": "boolean", "description": "True if any promised work lacks a call in this turn."}, "offers": {"type": "boolean"},
        "needs_input": {"type": "boolean", "description": "True only when asking for a missing prerequisite to act, not offering to do work."},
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


DONE_KEYS = tuple(declared()["done_keys"])


def _measured_decimal(value: str) -> Decimal:
    from i18n.quantities import canonical
    try:
        return Decimal(canonical(value))
    except ValueError:
        return Decimal("NaN")  # Invalid text accounts for no figure.


def _measured(args: dict) -> dict:
    """A reply's figures that carry no claim, counted over OUR output (`figures.py`): a measure, never a gate in F1."""
    if not isinstance(args.get("text"), str):
        return args
    from nucleo.conversation_host.figures import figures
    values = [c.get("value") for c in args.get("claims") or () if isinstance(c, dict)]
    claimed = [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    exact = {_measured_decimal(v) for v in values if isinstance(v, str)}
    loose = [f for f in figures(args["text"]) if Decimal(str(f)) not in exact
             and not any(abs(f - v) <= 0.005 * max(1.0, abs(v)) for v in claimed)]
    return {**args, UNCLAIMED: len(loose)}


def _fn(name: str, schema: dict, about: str = "") -> dict:
    if name == "task_say":  # The cached tool prefix is identical for every question.
        schema = {**schema, "properties": {**schema.get("properties", {}), "reading": declared()["answer_reading"],
                                           "certainty": declared()["answer_certainty"]},
                  "required": [*schema.get("required", ()), "reading", "certainty"]}
    fn = {"name": name, "parameters": schema or {"type": "object", "properties": {}}}
    if about:
        fn["description"] = about
    return {"type": "function", "function": fn}


def _reply_with_opener(schema: dict, openers: list[str]) -> dict:
    """Keep opener after lang and before text within the same greeting."""
    props = dict(schema["properties"])
    after = {"opener": {"type": "string", "enum": openers, "description": declared()["presentation"]["field"]}}
    return {**schema, "properties": {"lang": props.pop("lang"), **after, **props}}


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
    """Render prompt layers in order, preserving turn roles, then pair each tool call with its receipt."""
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


#: a provider cut mid-body with nothing yielded yet is re-sent this many times (a call that hangs ends at its transport timeout)
RESENDS = 1
#: Sandbox only. Hold the titular's stream: its transport timeout ends it as an error and the stand-in takes the step.
HANG_TITULAR = "ZAELAR_CONVERSATION_HANG_TITULAR"


def _hangs() -> bool:
    from nucleo.conversation_host import sandbox
    return (os.getenv(HANG_TITULAR) or "").strip() == "1" and sandbox.is_sandbox()


def max_tokens(channel: str) -> int | None:
    """Use the declared channel ceiling, otherwise the client default."""
    import genome
    got = ((genome.genesis().get("conversation") or {}).get("max_tokens") or {}).get(channel)
    return max(int(got), ORDER_ROOM) if isinstance(got, int) and got > 0 else None


#: the least a call may write: an order carries its text AND its claims — a ceiling below this cuts the order itself
ORDER_ROOM = 512


def _question(ask_id, gen=None):
    """The artefact is a proxy for the presentation. Never substitute the task the model selected."""
    from nucleo.circuit import asker
    from nucleo.cli.worker_api_asks import open_asks
    for row in open_asks(**({"ask_id": ask_id} if gen else {})):
        if row["ask_id"] == ask_id:
            art = asker.artefact(row["task_id"])
            if art.get("ask_id") == ask_id and (not gen or art.get("gen") == gen):
                held = art.get("retained") or {}
                act = art.get("event") or held.get("kind") or held.get("action") or art.get("decides")
                return art.get("question") or "", act if (held and asker.kind_of(art) == asker.KIND_CONSENT) or art.get("decides") else None
    return "", None


async def _veto(client, spec, question, words, act, revision=False):
    start = time.monotonic()
    from nucleo.workers.exit_review import instructions
    data = {"words": words} if revision else dict(question=question, words=words, act=act)
    if revision and (parts := list(instructions(words))) != [words]:
        data["evidence"] = parts
    messages = [{"role": "system", "content": declared()["revision_scope" if revision else "answer_veto"]},
                {"role": "user", "content": json.dumps(data, ensure_ascii=False)}]
    try:
        answer = await asyncio.wait_for(client.complete(messages, spec=spec, max_tokens=64 if revision else 8, no_thinking=True), 8)
        from nucleo.request.consent_ask import revision_scope
        verdict = revision_scope(words, answer.strip()) if revision else answer.strip() if answer.strip() in ("clear", "veto") else "unknown"
    except Exception as exc:  # noqa: BLE001 — a failed check grants nothing
        logging.getLogger(__name__).warning("Answer check unavailable: %s", type(exc).__name__)
        verdict = "unknown"
    return verdict, round((time.monotonic() - start) * 1000)


_judges = set()


class FastModel:

    def __init__(self, client=None, spec=None) -> None:
        self._client, self._spec = client, spec
        self._ids = itertools.count(1)

    def _parts(self):
        if self._client is None:
            from nucleo.llm.fast_client import FastClient
            self._client = FastClient()
        spec = self._spec() if callable(self._spec) else self._spec
        if spec is None:
            from nucleo.llm.model_spec import spec_from_config
            spec = spec_from_config()
        return self._client, spec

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
                    await asyncio.sleep(3600)       # ended by its transport timeout (`guard.model_timeout_ms`)
                if model_id == RELAY:               # the titular erred: its stand-in, or none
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
                amendment = name == "start_task" and args.get("amends")
                if name == "task_say" or amendment:
                    value = "changes" if amendment else args.pop("reading", None)   # gone before the gateway, tool, replay and idempotency key
                    sure = not amendment and args.pop("certainty", None) == "sure"   # absent or invalid: unsure
                    on = {k for k in ("again", "mute_reminders") if str(args.get(k)).lower() == "true"}   # sent as text too
                    if state and state["words"] and "again" not in on and not (on and not args.get("is")):   # a control
                        # alone carries no answer to read; one that travels with his answer never skips its reading
                        reading = value if value in declared()["answer_reading"]["enum"] else "not_an_answer"
                        from nucleo.circuit import asked_last
                        seen = asked_last.bound(origin=state.get("origin"), typed=state.get("typed"), questions=True) or {}
                        gen, bound, judge = seen.get("gen"), seen.get("ask_id") or routing.binding(state), None
                        if not amendment and reading == "changes" and args.get("is", "other") == "other":
                            args.setdefault("reads", reading)  # Only an edit can supply an omitted route.
                        scope = reading == "changes" or args.get("reads") == "neither"
                        if (not bound and scope) or (not scope and reading == "gives"):
                            from nucleo.workers.exit_review import instructions
                            import regex
                            key = str(amendment or args.get("task") or "").removeprefix("#")
                            refs = set() if scope else {n for part in instructions(state["words"])
                                                        for n in regex.findall(r"(?<!\w)#([0-9]+)(?!\w)", part)}
                            candidate = state.get("data_targets" if refs else "revisions", {}).get(key)
                            if refs and refs != {key}:
                                candidate = bound = gen = None
                            if candidate and not bound and candidate[1] in prompt.state.splitlines():
                                bound, gen = candidate[0]
                        try:
                            question, act = await asyncio.to_thread(_question, bound, *([gen] if gen else [])) if bound else ("", None)
                        except Exception:  # noqa: BLE001 — unverified answers and revisions require clarification
                            question, act = "", None
                        if question and (scope or (act and reading == "yes" and not sure)):   # it only helps an unsure reading
                            judge = asyncio.create_task(_veto(client, spec, question, state["words"], act, scope))
                            _judges.add(judge)
                            judge.add_done_callback(_judges.discard)
                        if gen and bound and state["run"] == run_id and args.get("input_complete", True) is True:
                            state.setdefault("assessments", {})[call_id] = (bound, gen, reading, judge, sure)
                        state["calls"][call_id] = routing.observe(state, bound, reading, judge, name, sure)
                yield ToolCall(call_id, name, args)
