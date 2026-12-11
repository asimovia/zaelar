"""`Tools` whose answers are a recorded session's own receipts (the design bench, `conversation.replay`).

A call the replayed model makes is answered by the recorded call it MATCHES — same tool, same argument names (a
payload's too), and the same value wherever the recording holds an identifier (an action's name, a widget id, a
#number); free text and anonymised values are compared by presence only — within `window_ms` of the replay's clock,
each recorded call used once. A matching act gets its recorded receipt (status, result, `done`); a matching read gets
`unrecorded` (the recording keeps no read's result). Anything else is `diverged`: nothing is invented for it.
"""
from __future__ import annotations

import ast
import json
from dataclasses import dataclass, field
from typing import Callable

from conversation.ports import ToolResult, ToolSpec

DIVERGED, UNRECORDED = "diverged", "unrecorded"
CUT = "_cut_at"             # where a recorded object stopped being whole JSON (the recorder's length cap)
_IDENT = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_#.:-")   # an identifier: short, lower-case, no space


def head(raw: str) -> dict:
    """The leading whole pairs of a JSON object the recording cut at its length cap (`{"error": …, "field": …, "deta`)."""
    dec, out, i = json.JSONDecoder(), {}, raw.find("{") + 1
    try:
        while 0 < i < len(raw):
            while raw[i] in " ,\n":
                i += 1
            key, i = dec.raw_decode(raw, i)
            i = raw.index(":", i) + 1
            while raw[i] == " ":
                i += 1
            out[key], i = dec.raw_decode(raw, i)
    except (ValueError, IndexError):
        out[CUT] = i                            # said, never silent: the fields after it were cut
    return out


def _args(raw) -> dict:
    """A recorded argument set: a dict, or the text of one (a payload is recorded as its repr)."""
    if isinstance(raw, dict):
        return {k: _args(v) if isinstance(v, (dict, str)) and str(v).startswith("{") else v for k, v in raw.items()}
    for parse in (json.loads, ast.literal_eval):
        try:
            got = parse(raw)
        except (ValueError, SyntaxError, TypeError) as why:
            got = why                           # not this notation: the next one is tried
        if not isinstance(got, Exception):
            return _args(got) if isinstance(got, dict) else raw
    return head(raw) or raw if isinstance(raw, str) and raw.lstrip().startswith("{") else raw


def same(asked: dict, recorded: dict) -> bool:
    """The structural match: the same names at every level, and equal values where the recording holds an identifier."""
    asked, recorded = _args(asked), _args(recorded)
    if not isinstance(asked, dict) or not isinstance(recorded, dict) or set(asked) != set(recorded):
        return False
    for k, rv in recorded.items():
        av = asked[k]
        if isinstance(rv, dict) or isinstance(av, dict):
            if not same(av if isinstance(av, dict) else {}, rv if isinstance(rv, dict) else {}):
                return False
        elif isinstance(rv, str) and 0 < len(rv) <= 64 and set(rv) <= _IDENT and str(av).strip().lower() != rv:
            return False
    return True


@dataclass
class RecordedTools:
    specs: list[ToolSpec]
    #: the recorded calls in time order: {"t_ms", "tool", "args", "act": bool, "status", "result", "done"}
    record: list[dict]
    now_ms: Callable[[], int]
    window_ms: int = 120_000
    used: set = field(default_factory=set)
    outcomes: list = field(default_factory=list)     # (tool, "answered" | UNRECORDED | DIVERGED, effect id)
    _done: dict = field(default_factory=dict)

    def catalog(self) -> list[ToolSpec]:
        return list(self.specs)

    def _find(self, name: str, args: dict) -> int | None:
        now = self.now_ms()
        near = sorted((abs(r["t_ms"] - now), i) for i, r in enumerate(self.record)
                      if i not in self.used and r["tool"] == name and abs(r["t_ms"] - now) <= self.window_ms)
        return next((i for _d, i in near if same(args, self.record[i]["args"])), None)

    async def call(self, name, args, *, effect_id, idempotency_key, deadline_mono_ms) -> ToolResult:
        i = self._find(name, args)
        if i is None:
            self.outcomes.append((name, DIVERGED, effect_id))
            return ToolResult("failed", data={"error": DIVERGED})
        self.used.add(i)
        rec = self.record[i]
        if not rec.get("act"):
            self.outcomes.append((name, UNRECORDED, effect_id))
            return ToolResult("failed", data={"error": UNRECORDED})
        self.outcomes.append((name, "answered", effect_id))
        if effect_id:
            self._done[effect_id] = rec.get("done")
        status = "ok" if rec.get("status") == "ok" else str(rec.get("status") or "failed")
        return ToolResult(status, data=_args(rec.get("result")) if rec.get("result") else {},
                          receipt={"delivered": True} if status == "ok" and effect_id else None)

    def attest(self, effect_id: str) -> str | None:
        return self._done.get(effect_id)
