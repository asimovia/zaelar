"""widgets/state_render.py — the ONE reader of an app's reported state, and its one clause in the prompt (V2-884 C4).

`read(app)` says, per live screen, what each declared field is NOW: its reported value, `?ordered` (an order moved
the key it follows and no report has acked that revision yet, for `PENDING_S`), or `?` (unknown: never reported, or
pending past `PENDING_S`). A screen counts only while it is open (`voice.screens.is_open`) and its document
(`screen_doc.canvas`) lists the app — read at READ time, never when storing, so a report that came before its document
counts once the document lands and a dead screen stops counting. A one-screen app is read where it lives.
`clause(app)` renders it with neutral identifiers, and `screen()` is the state of his screens and widgets every model reads (plan estado-UI N1):

    screen@computer (this turn): open youtube, timer · front youtube · out of view timer · panel config over it
    youtube@computer(front): playing (stop: pause), playing_id=abc, title="…", volume=80 · facts: audio_blocked
    timer@computer(min): phase=running (stop: pause), label="pasta" (ordered)
    musica(no-screen): playing (stop: pause), title="…" (ordered)

The state is the WIDGET's and a screen confirms it: what a screen reports is said as it is, a field an order moved and
no screen has acked yet is `?ordered`, and what no screen confirms is what was ORDERED (`ordered`: the order a field
follows, or what the app derives from several), marked `(ordered)` once. The head says how it is seen: front ·
visible · behind · min · hidden (its tab asleep) · no-screen. `at rest` only where a screen reported it; nothing
confirmed nor ordered is `?`. Never «unreported»: with no screen nothing vanishes and
nothing reads unmet. Bounded: one line per app ≤ `CLAUSE_MAX` (at most `MAX_SURFACES` screens, this turn's first;
fields cut before facts), the whole state ≤ `SCREEN_MAX`, in whole lines.
"""
from __future__ import annotations

import time

from loguru import logger

from widgets import state, state_decl as decl

PENDING_S = 5.0
CLAUSE_MAX = 160
MAX_SURFACES = 2
#: A text value is shortened to no less than this before a field is dropped; a second surface keeps at least `OTHER_MIN`.
TEXT_MIN = 12
OTHER_MIN = 56


def _open_on(app: str, dev: str) -> bool:
    from widgets import screen_doc
    c = screen_doc.canvas(dev)                 # an open screen whose document lists the app (unknown: it does not)
    return bool(c) and app in c.bases()


def _field(spec, held, moved: dict, now: float) -> tuple[str, object]:
    """`("known", value)`, `("pending", None)` or `("unknown", None)` — the mark is never a value (a title «?»)."""
    if held is None:
        return "unknown", None
    value, ack = held
    open_ = [ch for k in decl.follows_all(spec) if (ch := moved.get(k.lstrip("!")))
             and not (ack and ack[0] == ch[0] and ack[1] >= ch[1])]      # an order this report has not acked
    if open_:
        return ("pending", None) if any(now - ch[2] < PENDING_S for ch in open_) else ("unknown", None)
    return "known", value


def _derived(app: str, inst: str, st: dict, known: dict) -> dict:
    """What the app derives from what was ORDERED and the KNOWN report, by its `facts(order, known[, store])`: its
    declared facts and — generalised (plan estado-UI N1) — the value of a report field, from what is loaded (a facts
    that takes a third argument reads its store, as is, never to write). {} when it derives nothing (no function, no
    store: never one it would have to create)."""
    try:
        from widgets import hooks
        data = _stored(inst)
        if data is None:
            return {}
        got = hooks.call(app, "facts", _order(st, data), dict(known), data, wait=hooks.PASSING_S)   # a third arg if it takes one
        return {} if got is hooks.NONE else dict(got or {})                          # NONE: it derives nothing
    except Exception as e:  # noqa: BLE001 — what it cannot derive is not said
        logger.debug(f"state_render: {app} derives nothing ({e!r})")
        return {}


#: disk id → (its store's version, the store as read): a store is parsed again only when its file moved
_READ: dict = {}


def _stored(inst: str) -> dict | None:
    """The instance's store as it stands, read once per version of its file; None when it has none (never one created)."""
    from widgets import store
    disk = state.disk_id(inst)
    ver = store.version(disk) if store.has_state(disk) else None
    if ver is None:
        return None
    got = _READ.get(disk)
    if not got or got[0] != ver:
        _READ[disk] = got = (ver, store.load(disk, {}))
    return got[1]


def _order(st: dict, data: dict) -> dict:
    return {n: decl.order_value(data, p) for n, p in (st.get("order") or {}).items()}


def _facts(app: str, inst: str, st: dict, known: dict) -> list[str]:
    """The declared facts that hold, derived by the app from the ORDER and the KNOWN report only (a field unknown or
    pending is absent, never a value: the app's `facts` decides with what it has)."""
    names = decl.facts_declared(st)
    got = _derived(app, inst, st, known) if names else {}
    return [n for n in names if got.get(n) is True]


def ordered(app, instance=None, known=None, *, derived_only: bool = False) -> dict:
    """`{field: value}` the app's ORDER gives each declared report field (plan estado-UI N1: the state is the widget's,
    a screen confirms it): what the app derives for it (`facts`: it knows what is loaded), else the value of the one
    order it follows (`!` inverts a bool); only a value of the field's type — a counter never fits — and nothing else.
    `derived_only`: what the app derives alone, when its surface is not what acts (`_surface_acts`)."""
    app = decl.base(app)
    st = decl.of(app)
    spec, inst = decl.report_fields(st), str(instance or app)
    try:
        data = _stored(inst) if spec else None
        if data is None:
            return {}
        order = _order(st, data)
    except Exception as e:  # noqa: BLE001 — an unreadable store orders nothing
        logger.debug(f"state_render: the order of {inst} unreadable ({e!r})")
        return {}
    derived, out = _derived(app, inst, st, known or {}), {}
    for f, sp in spec.items():
        keys = decl.follows_all(sp)
        if f in derived:                         # what the app derives for it first: it knows what is loaded
            v = derived[f]
        elif len(keys) == 1 and not derived_only:
            v = order.get(keys[0].lstrip("!"))
            v = (not v if isinstance(v, bool) else None) if keys[0].startswith("!") else v
        else:
            continue
        ok, v = decl.coerce(sp, v)
        if ok:
            out[f] = v
    return out


def read(app, instance=None, dev=None) -> dict:
    """`{declared, surfaces: [{dev, instance, visible, fields, pending, unknown, facts}]}` — only the screens that count
    now; `fields` holds known values only, the marks are lists of names (plain JSON for a worker)."""
    from voice import screens
    app = decl.base(app)
    st = decl.of(app)
    spec = decl.report_fields(st)
    if not spec:
        return {"declared": False, "surfaces": []}
    lives, here = screens.playing_on(app), screens.current()
    now, out = time.time(), []
    for inst, d, snap in state.snapshots(app, instance):
        if (lives and d != lives) or (dev and d != dev) or not _open_on(app, d):
            continue
        moved = state.changed(inst)
        marks = {f: _field(s, snap["fields"].get(f), moved, now) for f, s in spec.items()}
        known = {f: v for f, (m, v) in marks.items() if m == "known"}
        away = any(m != "known" or not (isinstance(spec[f], dict) and spec[f].get("rest", object()) == v)
                   for f, (m, v) in marks.items())
        out.append({"dev": d, "instance": inst, "visible": snap["visible"], "fields": known, "at": snap["at"],
                    "pending": [f for f, (m, _v) in marks.items() if m == "pending"],
                    "unknown": [f for f, (m, _v) in marks.items() if m == "unknown"],
                    "facts": _facts(app, inst, st, known), "away": away})
    # this turn's screen first, then what is away from rest (a record open), then the most recent report
    out.sort(key=lambda s: (s["dev"] != here, not s["away"], -s["at"]))
    return {"declared": True, "surfaces": out}


def stops_now(app) -> list[tuple[str, str, str]]:
    """What his STOP ends on this app NOW: `(instance, act, "field=value")` for every surface of its state line
    (`_surfaces`) whose field that declares a stop (`state.report.<field>.stop = {act, when}`) is at its `when` — as a
    screen reports it, else as it was ORDERED (a countdown in a hidden tab, or with no screen, is still running). The
    reader of that declaration for his stop: FRONT names it, the host's stop runs it, a close does not hide it, and it
    is the live work that keeps an app's line in SCREEN. `in_use` reads the same declaration, reported values only."""
    app = decl.base(app)
    stops = {f: got for f, sp in decl.report_fields(decl.of(app)).items() if (got := decl.stop_of(sp))}
    out = []
    for s in _surfaces(app) if stops else []:
        for f, (act, when) in stops.items():
            v = s["fields"][f] if f in s["fields"] else s["ordered"].get(f)
            if v is not None and v == when:
                out.append((s["instance"], act, f"{f}={v}"))
    return out


def in_use(silent_s: float = 0.0) -> list[tuple[str, str, str]]:
    """`(app, instance, "field=value")` the idle stop holds on (V2-969: awake unless provably static): a declared stop
    field on an open screen — or one silent for under `silent_s` — unless that screen REPORTED it (acked or not) away
    from its `when`; never reported is a doubt (`field=?`) unless the app's ORDER is away or there is none."""
    from widgets import screen_doc, store
    rows = screen_doc.recent(silent_s)
    shown = {(r["dev"], decl.base(r["id"]), r["id"]) for r in rows if r["id"]}
    out = [("screen", r["dev"], "restoring=?") for r in rows if not r["id"]]   # unknown: a doubt, never still
    for app in sorted({a for _d, a, _i in shown}):
        stops = {f: got[1] for f, sp in decl.report_fields(decl.of(app)).items() if (got := decl.stop_of(sp))}
        if not stops or not _surface_acts(app):
            continue
        said = {(d, i): {f: h[0] for f, h in snap["fields"].items() if h is not None} for i, d, snap in state.snapshots(app)}
        for d, inst, known in ((d, i, said.get((d, i), {})) for d, a, i in sorted(shown) if a == app):
            asked = ordered(app, inst, known) if (left := stops.keys() - known.keys()) else {}
            never = bool(left) and not store.has_state(state.disk_id(inst))   # nothing ever asked of it: still
            out += [(app, inst, f"{f}={known[f]}" if f in known else f"{f}=?") for f, when in stops.items()
                    if (known[f] == when if f in known else not never and asked.get(f, when) == when)]
    return out


def sounding(app) -> bool | None:
    """Does his STOP have something to end on this app — a declared stop field at its `when` on a live screen (`True`),
    every live screen reporting it away from it (`False`), or nobody knows: no screen reports it, a field is pending, or
    something else plays it (`surface_acts`) — `None`? What sounds is the report's word wherever it is known; the store
    only holds what was ordered (`producers.producing` stops both)."""
    app = decl.base(app)
    stops = {f: got[1] for f, sp in decl.report_fields(decl.of(app)).items() if (got := decl.stop_of(sp))}
    if not stops or not _surface_acts(app):
        return None
    if stops_now(app):                       # the one reader of the stop declaration says it runs
        return True
    surfaces = read(app)["surfaces"]
    return False if surfaces and all(f in s["fields"] for s in surfaces for f in stops) else None


def facts_for(app, instance, dev) -> list[str]:
    got = read(app, instance, dev)["surfaces"]
    return got[0]["facts"] if got else []


def _quote(v) -> str:
    return '"' + decl.clean(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _bits(spec: dict, s: dict) -> list[list]:
    """`[name, rendered, text, ordered]` per field away from rest — `text` is the raw value of a text field (it can be
    shortened), None for anything else; `ordered` when no screen confirms it and its value is what was ORDERED. A field
    nobody confirms and nothing orders is absent: an unknown says nothing, and costs nothing."""
    bits = []
    for f, sp in spec.items():
        kind, mine = decl.type_of(sp)[0], f in s["fields"]
        if f in s["pending"]:
            bits.append([f, f"{f}=?ordered", None, False])
            continue
        if not mine and f not in s["ordered"]:
            continue                                # nobody confirms it and nothing orders it: it says nothing
        v = s["fields"][f] if mine else s["ordered"][f]
        if isinstance(sp, dict) and "rest" in sp and v == sp["rest"]:
            continue
        if kind == "bool":
            bits.append([f, f if v else f"!{f}", None, not mine])
        else:
            bits.append([f, f"{f}={_quote(v) if kind == 'text' else v}", decl.clean(v) if kind == "text" else None,
                         not mine])
        stop = decl.stop_of(sp)
        if stop and v == stop[1]:
            bits[-1][1] += f" (stop: {stop[0]})"          # what his «stop» ends here: its declared act
    return bits


def _body(bits: list[list], cut: bool, empty: str) -> str:
    said, ordered = [b[1] for b in bits if not b[3]], [b[1] for b in bits if b[3]]
    return ", ".join(said + ([", ".join(ordered) + " (ordered)"] if ordered else []) + ["…"] * cut) or empty


def _fit(head: str, bits: list[list], facts: list[str], room: int, empty: str = "at rest") -> str:
    """One surface in `room` characters: the longest text value shortened first (never below `TEXT_MIN`, marked «…»
    inside its quotes) — it is the field that says WHICH record, letter or page — then fields cut from the end, then
    facts, then the head itself. What was ordered comes after what a screen says, marked once."""
    cut = False
    while True:
        tail = f" · facts: {', '.join(facts)}" if facts else ""
        line = f"{head}: {_body(bits, cut, empty)}{tail}"
        if len(line) <= room:
            return line
        long = max((b for b in bits if b[2] and len(b[2]) > TEXT_MIN), key=lambda b: len(b[2]), default=None)
        if long:
            long[2] = long[2][:max(TEXT_MIN, len(long[2]) - (len(line) - room) - 1)]
            long[1] = f"{long[0]}={_quote(long[2] + '…')}"
        elif bits:
            bits, cut = bits[:-1], True
        elif facts:
            facts = facts[:-1]
        else:
            return line[:max(0, room - 1)] + "…"


def _surfaces(app: str, dev=None) -> list[dict]:
    """Every surface of the app's state line (plan estado-UI N1): each screen that reports it (`read`), each open screen
    whose document lists it with no report yet, and — when no screen shows it — ONE surface with no screen. Each says
    how it is seen (`vis`: front · visible · behind · min · hidden · no-screen) and what was ORDERED for the fields no
    screen confirms (`ordered`)."""
    from voice import screens
    from widgets import screen_doc
    spec, lives = decl.report_fields(decl.of(app)), screens.playing_on(app)    # a one-screen app: where it lives
    acts = _surface_acts(app)
    out = [{**s, "reported": True} for s in read(app, dev=dev)["surfaces"]] if acts else []
    seen = {(s["dev"], s["instance"]) for s in out}
    bare = {"visible": True, "fields": {}, "pending": [], "unknown": list(spec), "facts": [], "at": 0.0,
            "away": True, "reported": False}
    out += [{**bare, "dev": r["dev"], "instance": r["id"]} for r in screen_doc.elsewhere("")
            if decl.base(r["id"]) == app and (r["dev"], r["id"]) not in seen and (not dev or r["dev"] == dev)
            and (not lives or r["dev"] == lives)]
    if not out and not dev:
        out.append({**bare, "dev": "", "instance": app})
    for s in out:
        s["ordered"] = ordered(app, s["instance"], s["fields"], derived_only=not acts) if s["unknown"] else {}
        s["vis"] = ("no-screen" if not s["dev"] else "hidden" if not s["visible"]
                    else screen_doc.vis(s["instance"], s["dev"]) or "visible")
    return [s for s in out if s["reported"] or s["ordered"]] or out[:1]   # a bare surface only when it is the line


def _surface_acts(app: str) -> bool:
    """An app may declare `surface_acts(store)` when something else can be acting (music on a provider's own device):
    False = the screens' reports are not its state: its line is what the app derives (music: what Spotify was last
    read playing, X1), never a stale page report (V2-884 audit P1)."""
    try:
        from widgets import hooks, store
        disk = state.disk_id(app)
        got = hooks.call(app, "surface_acts", store.load(disk, {}) if store.has_state(disk) else {}, wait=hooks.PASSING_S)
        return got is hooks.NONE or bool(got)                    # NONE: the surface speaks, as for any app
    except Exception as e:  # noqa: BLE001 — unreadable: the surface speaks, as for any app
        logger.debug(f"state_render: {app} surface_acts unreadable ({e!r})")
        return True


def clause(app, dev=None) -> str:
    """The app's one state line for the prompt, "" when it declares no state. ≤ `CLAUSE_MAX` whatever it holds. Never
    «unreported»: what no screen confirms is what was ordered, marked so, and the head says how it is seen."""
    from voice import screens
    app = decl.base(app)
    if not decl.report_fields(decl.of(app)):
        return ""
    spec, groups, surfaces = decl.report_fields(decl.of(app)), [], _surfaces(app, dev)
    if not surfaces:
        return ""
    for s in surfaces:                       # screens that say the same are ONE clause (`app@phone+computer(front)`)
        key = (s["instance"], s["vis"], tuple(sorted(s["fields"].items())), tuple(s["pending"]), tuple(s["unknown"]),
               tuple(s["facts"]), tuple(sorted(s["ordered"].items())), s["reported"])
        next((g for g in groups if g[0] == key), None) or groups.append((key, []))
        next(g for g in groups if g[0] == key)[1].append(s)
    shown = [g[1] for g in groups[:MAX_SURFACES]]
    more = len(groups) - len(shown)
    extra = f"; +{more} more" if more else ""
    left, parts = CLAUSE_MAX - len(extra) - 2 * (len(shown) - 1), []
    word = lambda s: screens.surface(s["dev"]) or s["dev"]                 # noqa: E731
    devs = {s["dev"]: word(s) for s in surfaces if s["dev"]}
    here = lambda ms: any(list(devs.values()).count(word(m)) > 1 and m["dev"] == screens.current()   # noqa: E731 — two
                          for m in ms)
    for i, members in enumerate(shown):      # the first (this turn's screen) takes what it needs, the rest share
        s = members[0]                       # «computer»s: his is marked
        inst = s["instance"] if s["instance"] != app else app
        vis = s["vis"] + (", here" if here(members) else "")
        head = f"{inst}({vis})" if not s["dev"] else f"{inst}@{'+'.join(word(m) for m in members)}({vis})"
        others = len(shown) - 1 - i
        room = left - others * OTHER_MIN if i == 0 else (left // (others + 1))
        parts.append(_fit(head, _bits(spec, s), list(s["facts"]), room,
                          "at rest" if s["reported"] else "?"))   # «at rest» is a screen's word: unseen, unknown
        left -= len(parts[-1])
    return "; ".join(parts) + extra


#: SCREEN's whole budget: within the third of the state's budget a block may take (`memory_read._blocks`)
SCREEN_MAX = 1100
#: how many apps a screen's line names
OPEN_SHOWN = 12


def _canvas_line(c, here: bool) -> str:
    """One screen in a line: what it has open (top layer first), the one in front (a phone on its home: `home`), the
    one at full screen and the ones out of view on a desk, and the native panel over it."""
    from voice import screens
    bits = [f"open {', '.join(c.open[:OPEN_SHOWN]) or 'nothing'}" + (" …" if len(c.open) > OPEN_SHOWN else "")]
    bits += [f"front {c.front}"] if c.front else ["home"] if c.layout == "deck" else []
    if c.layout != "deck":
        bits += ([f"full screen {c.full}"] if c.full else []) + ([f"out of view {', '.join(c.minimized)}"]
                                                                if c.minimized else [])
    bits += [f"panel {c.panel} over it"] if c.panel else []
    return f"screen@{screens.surface(c.dev) or c.dev}{' (this turn)' if here else ''}: " + " · ".join(bits)


def screen(max_chars: int = SCREEN_MAX) -> str:
    """THE state of his screens and widgets, as every model reads it (plan estado-UI N1): a line per open screen (this
    turn's first; unknown is said, never an empty screen), then one state line per app open on any screen — this
    turn's in layer order, its front first — and per app with live work (`stops_now`: a countdown, a sound ordered),
    seen or not. Whole lines within `max_chars`; what does not fit is counted (`+N more`)."""
    from widgets import runtime, screen_doc
    turn = screen_doc.canvas()
    others = [c for d in screen_doc.devs() if (c := screen_doc.canvas(d)) and not (turn and c.dev == turn.dev)]
    lines = [_canvas_line(turn, True) if turn else "screen (this turn): ? — it has not said what it shows"]
    apps = [*(turn.bases() if turn else [])]
    for c in others:
        lines.append(_canvas_line(c, False))
        apps += [b for b in c.bases() if b not in apps]
    apps += [a for w in runtime.catalog() if (a := str(w.get("id") or "")) and a not in apps and stops_now(a)]
    lines += [x for a in apps if (x := clause(a))]
    if turn and (top := turn.bases([turn.full or turn.front])) and len(lines) > len(others) + 1:
        first = next((k for k, x in enumerate(lines) if x.startswith((f"{top[0]}@", f"{top[0]}("))), None)
        if first is not None:                # the app in front rides right after its screen, before the others
            lines.insert(1, lines.pop(first))
    out, used = [], 0
    for k, x in enumerate(lines):
        more = len(lines) - k - 1
        if used + len(x) + 1 + (len(f"+{more} more") + 1 if more else 0) > max_chars:
            return "\n".join(out + [f"+{len(lines) - k} more"])
        out.append(x)
        used += len(x) + 1
    return "\n".join(out)
