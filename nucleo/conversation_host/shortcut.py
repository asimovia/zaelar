"""The Route's first stage, FlashBrain.Shortcut (INI-078): a WHOLE finalized utterance he says verbatim yields the SAME
declared tool call the model would make — never an act of its own.

The phrases are per-language data (`i18n/genesis/<code>/shortcut.json`): each row is one declared act (`declared.json`
`acts`) with its arguments, and the phrases that mean it. The lookup is exact on the normalized utterance (accents,
punctuation and a leading wake word aside) — never a split, never an intent read. A hit is offered only when:

  · its act is one the manager declares, its arguments its schema allows, and — a widget's act — one its manifest
    declares FAST (no `confirm`, no `external.send`) with its declared `fills` present (`problem`, also at load);
  · the screen is the one it is for: the widget it acts on is open (`ready`) — the same words over another screen are
    the model's — and his rule does not hold it (`action_mode_now`, the call's own friction).

The call is then run by the manager through the SAME gateway and doors as a model's (`before_model.taken` →
`act._tool`): reserved on his entries, idempotent by its operation, held while he speaks. Anything else — no hit, a
check that fails, a door that does not answer `ok` — goes to the model unchanged: when in doubt, the model.

Two feeds, ONE table (`index`): the shipped rows, and the rows each account LEARNED from verdicts the model already
made and a door already met (`shortcut_learn.py`, which only writes rows here). A shipped row wins. The learned rows
live per account and language behind the memory's KV door (`store_key`).

For openings, ready() yields to the model when the target also names a view of the front card.
"""
from __future__ import annotations

import re
import time
import unicodedata

from conversation.ports import ToolCall

#: the acts a shortcut may name: the canvas, the side panel, a widget's own declared action, the agent's own controls
DOORS = frozenset({"canvas", "panel", "widget", "self"})
#: the event a hit leaves (its piece in the canonical map: `c_shortcut`)
KIND = "shortcut"

_PUNCT = re.compile(r"[.,;:!?¡¿…\"'«»()\[\]]+")
_WS = re.compile(r"\s+")
_cache: dict[str, dict] = {}
#: where a row comes from; `operator` is reserved (his own rows, no door yet)
SHIPPED, LEARNED = "shipped", "learned"
#: only an `active` learned row is in the table (the feed's states: `shortcut_learn.py`)
ACTIVE = "active"
_learned: dict[str, dict] = {}       # store key → its rows, as read once and written through


def normalize(text: str) -> str:
    """Mechanics only: lowercase, accents and punctuation off, whitespace collapsed."""
    t = unicodedata.normalize("NFD", str(text or "").strip().lower())
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    return _WS.sub(" ", _PUNCT.sub(" ", t)).strip()


def pack(code: str) -> dict:
    from i18n import packs
    path = packs.preset_path(code, "shortcut")
    return packs.read_json(path) if path.exists() else {}   # a language without the pack: the model


def _fill(v, value: str):
    if v == "$":
        return value
    if isinstance(v, dict):
        return {k: _fill(x, value) for k, x in v.items()}
    return v


def rows(tree: dict) -> dict[str, dict]:
    """phrase → `{"tool", "args"}`: the grids expanded, an explicit row winning over a grid's; a phrase holding a
    negator, or made only of the conversation's stop words, is left out (`refused`)."""
    from widgets import runtime
    out: dict[str, dict] = {}
    for g in tree.get("grids") or ():
        for verb in g.get("verbs") or ():
            for obj, value in (g.get("objects") or {}).items():
                if isinstance(value, str) and runtime.workers_only(runtime.get(value)):
                    continue                    # a widget only workers drive is never his shortcut's
                out[normalize(f"{verb} {obj}")] = {"tool": g["tool"], "args": _fill(g.get("args") or {}, value)}
    for c in tree.get("calls") or ():
        for say in c.get("says") or ():
            out[normalize(say)] = {"tool": c["tool"], "args": dict(c.get("args") or {})}
    return {p: r for p, r in out.items() if p and not refused(p, tree)}


def refused(phrase: str, tree: dict) -> str:
    """Why a phrase can never be a shortcut, '' when it can: a negator in it, or nothing but the pack's stop orders
    (`bare_stops`, whole phrases: «para», «para para», «shut up»). The load test also holds every row against the
    voice pack's `stop_keyterms`."""
    padded = f" {phrase} "
    if any(f" {normalize(n)} " in padded for n in tree.get("negators") or ()):
        return "negated"
    stops = {tuple(normalize(s).split()) for s in tree.get("bare_stops") or ()}
    words = phrase.split()
    covered = [True] + [False] * len(words)        # words[:i] is a run of stop orders
    for i in range(len(words)):
        if covered[i]:
            for st in stops:
                if st and tuple(words[i:i + len(st)]) == st:
                    covered[i + len(st)] = True
    return "bare_stop" if covered[-1] else ""


def index(code: str | None = None, account: str = "") -> dict[str, dict]:
    """The ONE table: the account's active learned rows under the shipped ones (a shipped row wins), each with its
    `source`."""
    from i18n import langs
    code = code or langs.current_code()
    if code not in _cache:
        _cache[code] = {p: {**r, "source": SHIPPED} for p, r in rows(pack(code)).items()}
    if not account:
        return _cache[code]
    mine = {p: {"tool": r["tool"], "args": r["args"], "source": LEARNED} for p, r in learned(account, code).items()
            if r.get("state") == ACTIVE and r.get("sole") is True}                   # refused phrases never become rows (`shortcut_learn.learn`)
    return {**mine, **_cache[code]}


def store_key(account: str, code: str) -> str:
    return f"shortcut:{account}:{code}"


def learned(account: str, code: str) -> dict[str, dict]:
    key = store_key(account, code)
    if key not in _learned:
        from memory import api
        got = api.kv_get(key, {})
        _learned[key] = got if isinstance(got, dict) else {}
    return _learned[key]


def forget() -> None:
    """Drop what this process holds (the store keeps the rows)."""
    from nucleo.conversation_host import shortcut_learn
    for d in (_cache, _learned, shortcut_learn._runs, shortcut_learn._hit, shortcut_learn._offered):
        d.clear()


def keep(account: str, code: str, phrase: str, row: dict) -> None:
    """Write one learned row, through the store door: a new dict, so a lookup on another thread reads it whole."""
    from memory import api
    key = store_key(account, code)
    _learned[key] = {**learned(account, code), phrase: row}
    api.kv_set(key, _learned[key])


def problem(tool: str, args: dict) -> str:
    """Why this call can never be a shortcut, '' when it can (pure of the screen: checked at load too)."""
    from nucleo.conversation_host.acts import ACTS
    from widgets import actions, runtime
    spec = ACTS.get(tool)
    if spec is None or spec["door"] not in DOORS:
        return f"{tool}: not a declared canvas, panel, widget or self act"
    schema = spec.get("schema") or {}
    props = schema.get("properties") or {}
    for k, v in args.items():
        if k not in props:
            return f"{tool}: {k} is not an argument"
        if props[k].get("enum") and v not in props[k]["enum"]:
            return f"{tool}: {k}={v!r} not in {props[k]['enum']}"
    if missing := [k for k in schema.get("required") or () if k not in args]:
        return f"{tool}: {missing} missing"
    if tool == "agent_controls":
        from nucleo.acts import self_controls
        return "" if self_controls.canon(args.get("act")) else f"agent_controls: no act {args.get('act')!r}"
    w = str(args.get("widget") or "")
    if w and w != "all" and runtime.get(w) is None:
        return f"{tool}: no widget {w!r}"
    if tool != "widget_action":
        return ""
    from nucleo.conversation_host.acts_widget import _offered
    name = str(args.get("action") or "")
    offered = _offered(w)
    a = offered.get(name)
    if a is None:
        return f"widget_action: {w} declares no {name!r}"
    if not actions.direct(a, name, offered) or actions.friction(a, name) != actions.FAST:
        return f"widget_action: {w}.{name} is not direct with no friction"
    missing = [f for f in a.get("fills") or () if f not in (args.get("payload") or {})]
    return f"widget_action: {w}.{name} fills {missing}" if missing else ""


def _front_view(widget: str) -> bool:
    """An opening that also names a screen of the front card needs the model to resolve the target."""
    from nucleo.conversation_host.memory_read import front_card
    from widgets import runtime, state_decl, validator_protocol

    front = front_card().split("::", 1)[0]
    if not front or front == widget:
        return False
    manifest = runtime.get(front) or {}
    field = validator_protocol.screen_field(manifest)
    report = state_decl.report_fields(manifest.get("state"))
    return bool(field) and widget in state_decl.type_of(report[field])[1]


def ready(tool: str, args: dict, open_ids: list[str]) -> bool:
    """The screen it is for: the widget it acts on is open (opening one, the panel, the agent's controls and the canvas
    as a whole need none); a widget's act, by its friction NOW (his rule may hold it)."""
    w = str(args.get("widget") or "")
    if tool == "show_widget":
        return not _front_view(w)
    if tool == "agent_controls":   # one the widget in front takes as its own is the model's, FRONT names it
        from nucleo.conversation_host import memory_read
        front = memory_read.front_card()
        return str(args.get("act") or "") not in memory_read.taken_controls(front, memory_read.reported_screen(front))
    if tool in ("show_panel", "arrange_canvas") or w == "all":
        return True
    if not w:
        return bool(open_ids)                    # «put it in full screen»: the card in front, so one is open
    if w not in {i.split("::", 1)[0] for i in open_ids}:
        return False
    if tool == "widget_action":
        from nucleo.acts import frontend
        from nucleo.conversation_host.acts_widget import _offered
        from widgets import actions
        name, offered = str(args.get("action") or ""), _offered(w)
        return actions.direct(offered.get(name), name, offered) and \
            frontend.action_mode_now(w, name, args.get("payload") or {}) == actions.FAST
    return True


def match(text: str, account: str = "") -> dict | None:
    """The row his whole utterance is, verbatim — retried once with a leading wake word off."""
    idx = index(None, account)
    got = idx.get(normalize(text))
    if got is None:
        from voice import attention
        rest = attention.strip_leading_wakeword(text)
        got = idx.get(normalize(rest)) if rest else None
    return got


def call(text: str, account: str = "") -> ToolCall | None:
    """The tool call his words are, when they are one verbatim and it may run now; None: the model's."""
    t0 = time.perf_counter()
    hit = match(text, account)
    if hit is None or problem(hit["tool"], hit["args"]):
        return None
    from nucleo.conversation_host.acts import _open
    if not ready(hit["tool"], hit["args"], _open()):
        return None
    from voice.observer import emit
    emit(KIND, f"⚡ shortcut: {hit['tool']}", text=str(text)[:160], role="user",
         extra={"tool": hit["tool"], "args": hit["args"], "match_ms": round((time.perf_counter() - t0) * 1000, 2),
                "origin": KIND, "src": KIND, "source": hit["source"]})
    return ToolCall(f"{KIND}-{time.time_ns()}", hit["tool"], dict(hit["args"]))
